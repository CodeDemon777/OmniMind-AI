from uuid import UUID

from sqlalchemy import case, desc, func, select
from sqlalchemy.orm import Session, selectinload

from app.modules.chat.models import Conversation, LLMUsageLog, Message


def create_conversation(
    db: Session,
    *,
    organization_id: UUID,
    workspace_id: UUID,
    user_id: UUID,
    title: str,
    provider: str,
    model: str,
    system_prompt: str | None,
) -> Conversation:
    conv = Conversation(
        organization_id=organization_id,
        workspace_id=workspace_id,
        user_id=user_id,
        title=title.strip(),
        provider=provider,
        model=model,
        system_prompt=system_prompt,
    )
    db.add(conv)
    db.flush()
    return conv


def list_conversations(
    db: Session, *, workspace_id: UUID, user_id: UUID
) -> list[Conversation]:
    stmt = (
        select(Conversation)
        .where(
            Conversation.workspace_id == workspace_id,
            Conversation.user_id == user_id,
        )
        .order_by(desc(Conversation.updated_at))
    )
    return list(db.scalars(stmt).all())


def get_conversation_with_messages(
    db: Session, conversation_id: UUID
) -> Conversation | None:
    stmt = (
        select(Conversation)
        .options(selectinload(Conversation.messages))
        .where(Conversation.id == conversation_id)
    )
    return db.scalar(stmt)


def add_message(
    db: Session,
    *,
    conversation_id: UUID,
    role: str,
    content: str,
    provider: str | None = None,
    model: str | None = None,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
    latency_ms: int | None = None,
    error: str | None = None,
) -> Message:
    msg = Message(
        conversation_id=conversation_id,
        role=role,
        content=content,
        provider=provider,
        model=model,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        latency_ms=latency_ms,
        error=error,
    )
    db.add(msg)
    db.flush()
    return msg


def record_usage(
    db: Session,
    *,
    organization_id: UUID,
    workspace_id: UUID,
    user_id: UUID | None,
    conversation_id: UUID | None,
    provider: str,
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
    latency_ms: int,
    status: str = "success",
    error_message: str | None = None,
) -> LLMUsageLog:
    log = LLMUsageLog(
        organization_id=organization_id,
        workspace_id=workspace_id,
        user_id=user_id,
        conversation_id=conversation_id,
        provider=provider,
        model=model,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=prompt_tokens + completion_tokens,
        latency_ms=latency_ms,
        status=status,
        error_message=error_message,
    )
    db.add(log)
    db.flush()
    return log


def get_workspace_usage_summary(db: Session, workspace_id: UUID) -> dict:
    stmt = select(
        func.count(LLMUsageLog.id).label("total_requests"),
        func.coalesce(
            func.sum(case((LLMUsageLog.status == "success", 1), else_=0)), 0
        ).label("successful_requests"),
        func.coalesce(
            func.sum(case((LLMUsageLog.status != "success", 1), else_=0)), 0
        ).label("error_requests"),
        func.coalesce(func.sum(LLMUsageLog.prompt_tokens), 0).label("prompt_tokens"),
        func.coalesce(func.sum(LLMUsageLog.completion_tokens), 0).label("completion_tokens"),
        func.coalesce(func.sum(LLMUsageLog.total_tokens), 0).label("total_tokens"),
        func.coalesce(func.avg(LLMUsageLog.latency_ms), 0.0).label("avg_latency_ms"),
    ).where(LLMUsageLog.workspace_id == workspace_id)
    row = db.execute(stmt).one()
    return {
        "workspace_id": workspace_id,
        "total_requests": int(row.total_requests or 0),
        "successful_requests": int(row.successful_requests or 0),
        "error_requests": int(row.error_requests or 0),
        "prompt_tokens": int(row.prompt_tokens or 0),
        "completion_tokens": int(row.completion_tokens or 0),
        "total_tokens": int(row.total_tokens or 0),
        "avg_latency_ms": round(float(row.avg_latency_ms or 0.0), 1),
    }
