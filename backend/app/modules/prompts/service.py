from datetime import datetime, timezone
import re
from uuid import UUID

from fastapi import HTTPException, Request, status
from sqlalchemy.orm import Session

from app.modules.audit.service import record_event
from app.modules.auth.dependencies import require_workspace_access
from app.modules.auth.models import User
from app.modules.chat import repository as chat_repo
from app.modules.llm.base import ChatMessage, LLMProviderError
from app.modules.llm.registry import registry
from app.modules.llm.service import generate_completion
from app.modules.organizations.models import MemberRole
from app.modules.prompts import repository
from app.modules.prompts.models import PromptTemplate, PromptTestRun, PromptVersion
from app.modules.prompts.schemas import (
    PromptCompareRequest,
    PromptCompareResponse,
    PromptCreateRequest,
    PromptTemplateDetailResponse,
    PromptTemplateResponse,
    PromptTestRequest,
    PromptTestRunResponse,
    PromptVersionCreateRequest,
    PromptVersionResponse,
    ScoreTestRunRequest,
)

_VAR_PATTERN = re.compile(r"\{\{\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*\}\}")


def extract_variables(text: str) -> list[str]:
    seen: list[str] = []
    for match in _VAR_PATTERN.findall(text):
        if match not in seen:
            seen.append(match)
    return seen


def render_template(text: str, variables: dict[str, str]) -> str:
    def _replace(match: re.Match[str]) -> str:
        key = match.group(1)
        return str(variables.get(key, match.group(0)))

    return _VAR_PATTERN.sub(_replace, text)


def _validate_provider(provider_id: str) -> None:
    try:
        registry.get(provider_id)
    except LLMProviderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


def create_template(
    db: Session,
    user: User,
    payload: PromptCreateRequest,
    request: Request,
) -> PromptTemplateDetailResponse:
    ws, _ = require_workspace_access(db, payload.workspace_id, user, min_role=MemberRole.ANALYST)
    _validate_provider(payload.provider)

    variables = extract_variables(f"{payload.system_prompt}\n{payload.user_template}")
    template = PromptTemplate(
        organization_id=ws.organization_id,
        workspace_id=ws.id,
        created_by=user.id,
        name=payload.name.strip(),
        description=payload.description,
        category=payload.category.strip(),
        latest_version=1,
    )
    db.add(template)
    db.flush()

    version = PromptVersion(
        template_id=template.id,
        version_number=1,
        system_prompt=payload.system_prompt,
        user_template=payload.user_template,
        variables=variables,
        provider=payload.provider,
        model=payload.model,
        temperature=payload.temperature,
        max_tokens=payload.max_tokens,
        changelog=payload.changelog or "Initial version",
        created_by=user.id,
    )
    db.add(version)
    record_event(
        db,
        action="prompt.created",
        resource_type="prompt_template",
        resource_id=str(template.id),
        actor_user_id=user.id,
        organization_id=ws.organization_id,
        workspace_id=ws.id,
        details={"name": template.name, "variables": variables},
        request=request,
    )
    db.commit()
    detail = repository.get_template_detail(db, template.id)
    return PromptTemplateDetailResponse.model_validate(detail)


def list_templates(db: Session, user: User, workspace_id: UUID) -> list[PromptTemplateResponse]:
    require_workspace_access(db, workspace_id, user, min_role=MemberRole.VIEWER)
    return [
        PromptTemplateResponse.model_validate(t)
        for t in repository.list_workspace_templates(db, workspace_id)
    ]


def get_template(db: Session, user: User, template_id: UUID) -> PromptTemplateDetailResponse:
    template = repository.get_template_detail(db, template_id)
    if not template:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prompt template not found.")
    require_workspace_access(db, template.workspace_id, user, min_role=MemberRole.VIEWER)
    return PromptTemplateDetailResponse.model_validate(template)


def delete_template(db: Session, user: User, template_id: UUID, request: Request) -> None:
    template = db.get(PromptTemplate, template_id)
    if not template:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prompt template not found.")
    require_workspace_access(db, template.workspace_id, user, min_role=MemberRole.ANALYST)
    org_id, ws_id, name = template.organization_id, template.workspace_id, template.name
    db.delete(template)
    record_event(
        db,
        action="prompt.deleted",
        resource_type="prompt_template",
        resource_id=str(template_id),
        actor_user_id=user.id,
        organization_id=org_id,
        workspace_id=ws_id,
        details={"name": name},
        request=request,
    )
    db.commit()


def create_version(
    db: Session,
    user: User,
    template_id: UUID,
    payload: PromptVersionCreateRequest,
    request: Request,
) -> PromptVersionResponse:
    template = db.get(PromptTemplate, template_id)
    if not template:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prompt template not found.")
    require_workspace_access(db, template.workspace_id, user, min_role=MemberRole.ANALYST)
    _validate_provider(payload.provider)

    next_num = template.latest_version + 1
    variables = extract_variables(f"{payload.system_prompt}\n{payload.user_template}")
    version = PromptVersion(
        template_id=template.id,
        version_number=next_num,
        system_prompt=payload.system_prompt,
        user_template=payload.user_template,
        variables=variables,
        provider=payload.provider,
        model=payload.model,
        temperature=payload.temperature,
        max_tokens=payload.max_tokens,
        changelog=payload.changelog,
        created_by=user.id,
    )
    template.latest_version = next_num
    template.updated_at = datetime.now(timezone.utc)
    db.add(version)
    record_event(
        db,
        action="prompt.version_created",
        resource_type="prompt_version",
        resource_id=str(template.id),
        actor_user_id=user.id,
        organization_id=template.organization_id,
        workspace_id=template.workspace_id,
        details={"version": next_num, "variables": variables},
        request=request,
    )
    db.commit()
    db.refresh(version)
    return PromptVersionResponse.model_validate(version)


async def _execute_version_run(
    db: Session,
    user: User,
    template: PromptTemplate,
    version: PromptVersion,
    variables: dict[str, str],
    override_provider: str | None = None,
    override_model: str | None = None,
) -> PromptTestRun:
    provider = override_provider or version.provider
    model = override_model or version.model
    _validate_provider(provider)

    rendered_system = render_template(version.system_prompt, variables)
    rendered_user = render_template(version.user_template, variables)
    messages: list[ChatMessage] = []
    if rendered_system.strip():
        messages.append(ChatMessage(role="system", content=rendered_system))
    messages.append(ChatMessage(role="user", content=rendered_user))

    try:
        res = await generate_completion(
            provider,
            model,
            messages,
            temperature=version.temperature,
            max_tokens=version.max_tokens,
        )
        run = PromptTestRun(
            organization_id=template.organization_id,
            workspace_id=template.workspace_id,
            template_id=template.id,
            version_id=version.id,
            executed_by=user.id,
            variables_input=variables,
            rendered_prompt=rendered_user,
            output_text=res.content,
            provider=res.provider,
            model=res.model,
            prompt_tokens=res.prompt_tokens,
            completion_tokens=res.completion_tokens,
            latency_ms=res.latency_ms,
            status="success",
        )
        chat_repo.record_usage(
            db,
            organization_id=template.organization_id,
            workspace_id=template.workspace_id,
            user_id=user.id,
            conversation_id=None,
            provider=res.provider,
            model=res.model,
            prompt_tokens=res.prompt_tokens,
            completion_tokens=res.completion_tokens,
            latency_ms=res.latency_ms,
            status="success",
        )
    except LLMProviderError as exc:
        run = PromptTestRun(
            organization_id=template.organization_id,
            workspace_id=template.workspace_id,
            template_id=template.id,
            version_id=version.id,
            executed_by=user.id,
            variables_input=variables,
            rendered_prompt=rendered_user,
            output_text="",
            provider=provider,
            model=model,
            status="error",
            error_message=str(exc),
        )
        chat_repo.record_usage(
            db,
            organization_id=template.organization_id,
            workspace_id=template.workspace_id,
            user_id=user.id,
            conversation_id=None,
            provider=provider,
            model=model,
            prompt_tokens=0,
            completion_tokens=0,
            latency_ms=0,
            status="error",
            error_message=str(exc),
        )

    db.add(run)
    db.flush()
    return run


async def run_test(
    db: Session,
    user: User,
    template_id: UUID,
    payload: PromptTestRequest,
) -> PromptTestRunResponse:
    template = db.get(PromptTemplate, template_id)
    if not template:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prompt template not found.")
    require_workspace_access(db, template.workspace_id, user, min_role=MemberRole.VIEWER)

    version = (
        repository.get_version_by_id(db, payload.version_id)
        if payload.version_id
        else repository.get_latest_version(db, template.id)
    )
    if not version or version.template_id != template.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prompt version not found.")

    run = await _execute_version_run(
        db,
        user,
        template,
        version,
        payload.variables,
        override_provider=payload.provider,
        override_model=payload.model,
    )
    db.commit()
    db.refresh(run)
    return PromptTestRunResponse.model_validate(run)


async def compare_versions(
    db: Session,
    user: User,
    template_id: UUID,
    payload: PromptCompareRequest,
) -> PromptCompareResponse:
    template = db.get(PromptTemplate, template_id)
    if not template:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prompt template not found.")
    require_workspace_access(db, template.workspace_id, user, min_role=MemberRole.VIEWER)

    ver_a = repository.get_version_by_id(db, payload.version_a_id)
    ver_b = repository.get_version_by_id(db, payload.version_b_id)
    if not ver_a or ver_a.template_id != template.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Version A not found.")
    if not ver_b or ver_b.template_id != template.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Version B not found.")

    run_a = await _execute_version_run(db, user, template, ver_a, payload.variables)
    run_b = await _execute_version_run(db, user, template, ver_b, payload.variables)
    db.commit()
    db.refresh(run_a)
    db.refresh(run_b)
    return PromptCompareResponse(
        template_id=template.id,
        variables=payload.variables,
        run_a=PromptTestRunResponse.model_validate(run_a),
        run_b=PromptTestRunResponse.model_validate(run_b),
    )


def score_test_run(
    db: Session,
    user: User,
    run_id: UUID,
    payload: ScoreTestRunRequest,
) -> PromptTestRunResponse:
    run = repository.get_test_run(db, run_id)
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Test run not found.")
    require_workspace_access(db, run.workspace_id, user, min_role=MemberRole.VIEWER)
    run.eval_score = payload.eval_score
    run.eval_notes = payload.eval_notes
    db.commit()
    db.refresh(run)
    return PromptTestRunResponse.model_validate(run)
