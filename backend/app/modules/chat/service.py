from collections.abc import AsyncIterator
from datetime import datetime, timezone
import json
import time
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.harness.guardrails import validate_input, validate_output
from app.harness.task_classifier import classify_task
from app.modules.auth.dependencies import require_workspace_access
from app.modules.auth.models import User
from app.modules.chat import repository
from app.modules.chat.models import Conversation
from app.modules.chat.schemas import (
    ConversationCreateRequest,
    ConversationUpdateRequest,
    MessageResponse,
    SendMessageRequest,
    SendMessageResponse,
)
from app.modules.llm.base import ChatMessage, LLMProviderError, estimate_tokens
from app.modules.llm.registry import registry
from app.modules.llm.service import generate_completion, stream_completion
from app.modules.organizations.models import MemberRole
from app.optimization.inference_monitor import compute_tokens_per_sec
from app.rsi.experience_collector import record_experience

settings = get_settings()


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def _authorize_conversation(
    db: Session, conversation_id: UUID, user: User
) -> Conversation:
    conv = repository.get_conversation_with_messages(db, conversation_id)
    if not conv:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        )
    _, ws_role = require_workspace_access(
        db, conv.workspace_id, user, min_role=MemberRole.VIEWER
    )
    if conv.user_id != user.id and ws_role not in ("org_admin", "super_admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this conversation.",
        )
    return conv


def _build_prompt_messages(conv: Conversation) -> list[ChatMessage]:
    prompt_messages: list[ChatMessage] = []
    if conv.system_prompt and conv.system_prompt.strip():
        prompt_messages.append(
            ChatMessage(role="system", content=conv.system_prompt.strip())
        )
    for msg in conv.messages:
        if msg.role in ("user", "assistant", "system") and not msg.error:
            prompt_messages.append(ChatMessage(role=msg.role, content=msg.content))
    return prompt_messages


def _validate_provider(provider_id: str) -> None:
    try:
        registry.get(provider_id)
    except LLMProviderError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=str(exc),
        ) from exc


def create_conversation(
    db: Session, user: User, payload: ConversationCreateRequest
) -> Conversation:
    ws, _ = require_workspace_access(
        db, payload.workspace_id, user, min_role=MemberRole.VIEWER
    )
    provider = payload.provider or settings.default_llm_provider
    model = payload.model or settings.default_llm_model
    _validate_provider(provider)

    conv = repository.create_conversation(
        db,
        organization_id=ws.organization_id,
        workspace_id=ws.id,
        user_id=user.id,
        title=payload.title,
        provider=provider,
        model=model,
        system_prompt=payload.system_prompt,
    )
    db.commit()
    db.refresh(conv)
    return conv


def list_conversations(
    db: Session, user: User, workspace_id: UUID
) -> list[Conversation]:
    require_workspace_access(db, workspace_id, user, min_role=MemberRole.VIEWER)
    return repository.list_conversations(
        db, workspace_id=workspace_id, user_id=user.id
    )


def get_conversation(
    db: Session, user: User, conversation_id: UUID
) -> Conversation:
    return _authorize_conversation(db, conversation_id, user)


def update_conversation(
    db: Session,
    user: User,
    conversation_id: UUID,
    payload: ConversationUpdateRequest,
) -> Conversation:
    conv = _authorize_conversation(db, conversation_id, user)
    if payload.title is not None:
        conv.title = payload.title.strip()
    if payload.provider is not None:
        _validate_provider(payload.provider)
        conv.provider = payload.provider
    if payload.model is not None:
        conv.model = payload.model
    if payload.system_prompt is not None:
        conv.system_prompt = payload.system_prompt
    conv.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(conv)
    return conv


def delete_conversation(
    db: Session, user: User, conversation_id: UUID
) -> None:
    conv = _authorize_conversation(db, conversation_id, user)
    db.delete(conv)
    db.commit()


def _maybe_autotitle(conv: Conversation, user_content: str) -> None:
    if conv.title == "New Conversation" and len(conv.messages) <= 1:
        cleaned = " ".join(user_content.strip().split())
        if cleaned:
            conv.title = (cleaned[:56] + "…") if len(cleaned) > 56 else cleaned


def _apply_input_guardrails(payload: SendMessageRequest) -> tuple[str, list[str]]:
    if not payload.use_guardrails and not payload.redact_pii:
        return payload.content, []
    report = validate_input(
        payload.content,
        redact_pii=payload.redact_pii,
        block_injections=payload.use_guardrails,
    )
    if not report.allowed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=report.reason or "Prompt blocked by input guardrails.",
        )
    return report.sanitized_text, report.redactions


def _log_chat_experience(
    *,
    workspace_id: UUID,
    prompt: str,
    response_text: str,
    provider: str,
    model: str,
    completion_tokens: int,
    latency_ms: int,
    error_type: str | None = None,
) -> None:
    try:
        cls = classify_task(prompt)
        record_experience(
            workspace_id=str(workspace_id),
            prompt=prompt,
            response_text=response_text,
            task_type=cls.task_type,
            provider=provider,
            model=model,
            prompt_version="chat-default",
            latency_ms=latency_ms,
            tokens_per_sec=compute_tokens_per_sec(completion_tokens, latency_ms),
            verification_risk="unverified",
            error_type=error_type,
        )
    except Exception:
        pass


async def send_message(
    db: Session,
    user: User,
    conversation_id: UUID,
    payload: SendMessageRequest,
) -> SendMessageResponse:
    conv = _authorize_conversation(db, conversation_id, user)
    provider = payload.provider or conv.provider
    model = payload.model or conv.model
    _validate_provider(provider)

    clean_content, _ = _apply_input_guardrails(payload)

    user_msg = repository.add_message(
        db,
        conversation_id=conv.id,
        role="user",
        content=clean_content,
        prompt_tokens=estimate_tokens(clean_content),
    )
    conv.provider = provider
    conv.model = model
    conv.updated_at = datetime.now(timezone.utc)
    _maybe_autotitle(conv, clean_content)
    db.commit()
    db.refresh(conv)
    db.refresh(user_msg)

    prompt_messages = _build_prompt_messages(
        repository.get_conversation_with_messages(db, conv.id)
    )
    start = time.perf_counter()
    try:
        result = await generate_completion(
            provider,
            model,
            prompt_messages,
            temperature=payload.temperature,
            max_tokens=payload.max_tokens,
        )
        out_guard = validate_output(result.content)
        final_text = out_guard.sanitized_text if out_guard.allowed else result.content
        assistant_msg = repository.add_message(
            db,
            conversation_id=conv.id,
            role="assistant",
            content=final_text,
            provider=result.provider,
            model=result.model,
            prompt_tokens=result.prompt_tokens,
            completion_tokens=result.completion_tokens,
            latency_ms=result.latency_ms,
        )
        repository.record_usage(
            db,
            organization_id=conv.organization_id,
            workspace_id=conv.workspace_id,
            user_id=user.id,
            conversation_id=conv.id,
            provider=result.provider,
            model=result.model,
            prompt_tokens=result.prompt_tokens,
            completion_tokens=result.completion_tokens,
            latency_ms=result.latency_ms,
            status="success",
        )
        conv.updated_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(assistant_msg)
        _log_chat_experience(
            workspace_id=conv.workspace_id,
            prompt=clean_content,
            response_text=final_text,
            provider=result.provider,
            model=result.model,
            completion_tokens=result.completion_tokens,
            latency_ms=result.latency_ms,
        )
        return SendMessageResponse(
            user_message=MessageResponse.model_validate(user_msg),
            assistant_message=MessageResponse.model_validate(assistant_msg),
        )
    except LLMProviderError as exc:
        latency_ms = max(1, int((time.perf_counter() - start) * 1000))
        repository.add_message(
            db,
            conversation_id=conv.id,
            role="assistant",
            content="",
            provider=provider,
            model=model,
            latency_ms=latency_ms,
            error=str(exc),
        )
        repository.record_usage(
            db,
            organization_id=conv.organization_id,
            workspace_id=conv.workspace_id,
            user_id=user.id,
            conversation_id=conv.id,
            provider=provider,
            model=model,
            prompt_tokens=0,
            completion_tokens=0,
            latency_ms=latency_ms,
            status="error",
            error_message=str(exc),
        )
        db.commit()
        _log_chat_experience(
            workspace_id=conv.workspace_id,
            prompt=clean_content,
            response_text="",
            provider=provider,
            model=model,
            completion_tokens=0,
            latency_ms=latency_ms,
            error_type="provider_error",
        )
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


def prepare_and_stream_message(
    db: Session,
    user: User,
    conversation_id: UUID,
    payload: SendMessageRequest,
) -> AsyncIterator[str]:
    conv = _authorize_conversation(db, conversation_id, user)
    provider = payload.provider or conv.provider
    model = payload.model or conv.model
    _validate_provider(provider)

    clean_content, redactions = _apply_input_guardrails(payload)

    user_msg = repository.add_message(
        db,
        conversation_id=conv.id,
        role="user",
        content=clean_content,
        prompt_tokens=estimate_tokens(clean_content),
    )
    conv.provider = provider
    conv.model = model
    conv.updated_at = datetime.now(timezone.utc)
    _maybe_autotitle(conv, clean_content)
    db.commit()
    db.refresh(user_msg)

    conv_snapshot = repository.get_conversation_with_messages(db, conv.id)
    prompt_messages = _build_prompt_messages(conv_snapshot)
    org_id = conv.organization_id
    ws_id = conv.workspace_id
    conv_id = conv.id
    user_id = user.id
    conv_title = conv.title
    user_msg_dict = MessageResponse.model_validate(user_msg).model_dump(mode="json")

    async def event_generator() -> AsyncIterator[str]:
        start = time.perf_counter()
        chunks: list[str] = []
        prompt_tokens = sum(estimate_tokens(m.content) for m in prompt_messages)
        completion_tokens = 0

        yield _sse(
            "meta",
            {
                "conversation_id": str(conv_id),
                "title": conv_title,
                "provider": provider,
                "model": model,
                "redactions": redactions,
                "user_message": user_msg_dict,
            },
        )

        try:
            async for chunk in stream_completion(
                provider,
                model,
                prompt_messages,
                temperature=payload.temperature,
                max_tokens=payload.max_tokens,
            ):
                if chunk.delta:
                    chunks.append(chunk.delta)
                    yield _sse("delta", {"content": chunk.delta})
                if chunk.done:
                    if chunk.prompt_tokens is not None:
                        prompt_tokens = chunk.prompt_tokens
                    if chunk.completion_tokens is not None:
                        completion_tokens = chunk.completion_tokens

            raw_text = "".join(chunks)
            out_guard = validate_output(raw_text)
            full_text = out_guard.sanitized_text if out_guard.allowed else raw_text
            if completion_tokens == 0:
                completion_tokens = estimate_tokens(full_text)
            latency_ms = max(1, int((time.perf_counter() - start) * 1000))

            with SessionLocal() as stream_db:
                assistant_msg = repository.add_message(
                    stream_db,
                    conversation_id=conv_id,
                    role="assistant",
                    content=full_text,
                    provider=provider,
                    model=model,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    latency_ms=latency_ms,
                )
                repository.record_usage(
                    stream_db,
                    organization_id=org_id,
                    workspace_id=ws_id,
                    user_id=user_id,
                    conversation_id=conv_id,
                    provider=provider,
                    model=model,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    latency_ms=latency_ms,
                    status="success",
                )
                parent = stream_db.get(Conversation, conv_id)
                if parent:
                    parent.updated_at = datetime.now(timezone.utc)
                stream_db.commit()
                stream_db.refresh(assistant_msg)
                assistant_dict = MessageResponse.model_validate(assistant_msg).model_dump(
                    mode="json"
                )

            _log_chat_experience(
                workspace_id=ws_id,
                prompt=clean_content,
                response_text=full_text,
                provider=provider,
                model=model,
                completion_tokens=completion_tokens,
                latency_ms=latency_ms,
            )
            yield _sse("done", {"assistant_message": assistant_dict})
        except LLMProviderError as exc:
            latency_ms = max(1, int((time.perf_counter() - start) * 1000))
            with SessionLocal() as err_db:
                repository.add_message(
                    err_db,
                    conversation_id=conv_id,
                    role="assistant",
                    content="",
                    provider=provider,
                    model=model,
                    latency_ms=latency_ms,
                    error=str(exc),
                )
                repository.record_usage(
                    err_db,
                    organization_id=org_id,
                    workspace_id=ws_id,
                    user_id=user_id,
                    conversation_id=conv_id,
                    provider=provider,
                    model=model,
                    prompt_tokens=0,
                    completion_tokens=0,
                    latency_ms=latency_ms,
                    status="error",
                    error_message=str(exc),
                )
                err_db.commit()
            _log_chat_experience(
                workspace_id=ws_id,
                prompt=clean_content,
                response_text="",
                provider=provider,
                model=model,
                completion_tokens=0,
                latency_ms=latency_ms,
                error_type="provider_error",
            )
            yield _sse("error", {"detail": str(exc), "provider": provider})

    return event_generator()
