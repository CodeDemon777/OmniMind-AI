from datetime import datetime, timezone
from uuid import UUID

from fastapi import HTTPException, Request, status
from sqlalchemy.orm import Session

from app.modules.agents import repository
from app.modules.agents.models import Agent, AgentRun
from app.modules.agents.orchestrator import run_agent_graph
from app.modules.agents.schemas import (
    AgentApprovalRequest,
    AgentCreateRequest,
    AgentDetailResponse,
    AgentResponse,
    AgentRunCreateRequest,
    AgentRunResponse,
    AgentUpdateRequest,
    ToolInfoResponse,
)
from app.modules.agents.tools import TOOL_REGISTRY
from app.modules.audit.service import record_event
from app.modules.auth.dependencies import require_workspace_access
from app.modules.auth.models import User
from app.modules.llm.base import LLMProviderError
from app.modules.llm.registry import registry
from app.modules.organizations.models import MemberRole


def list_tools() -> list[ToolInfoResponse]:
    return [
        ToolInfoResponse(
            id=t.id, name=t.name, description=t.description, sensitive=t.sensitive
        )
        for t in TOOL_REGISTRY.values()
    ]


def _validate_tools(tool_ids: list[str]) -> list[str]:
    cleaned: list[str] = []
    for tid in tool_ids:
        if tid not in TOOL_REGISTRY:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unknown or disallowed tool '{tid}'.",
            )
        if tid not in cleaned:
            cleaned.append(tid)
    return cleaned


def _validate_provider(provider_id: str) -> None:
    try:
        registry.get(provider_id)
    except LLMProviderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


def create_agent(
    db: Session, user: User, payload: AgentCreateRequest, request: Request
) -> AgentResponse:
    ws, _ = require_workspace_access(db, payload.workspace_id, user, min_role=MemberRole.ANALYST)
    _validate_provider(payload.provider)
    tools = _validate_tools(payload.allowed_tools)

    agent = Agent(
        organization_id=ws.organization_id,
        workspace_id=ws.id,
        created_by=user.id,
        name=payload.name.strip(),
        role_type=payload.role_type.strip(),
        description=payload.description,
        system_instructions=payload.system_instructions,
        provider=payload.provider,
        model=payload.model,
        allowed_tools=tools,
        max_steps=payload.max_steps,
        require_approval=payload.require_approval,
    )
    db.add(agent)
    db.flush()
    record_event(
        db,
        action="agent.created",
        resource_type="agent",
        resource_id=str(agent.id),
        actor_user_id=user.id,
        organization_id=ws.organization_id,
        workspace_id=ws.id,
        details={"name": agent.name, "tools": tools},
        request=request,
    )
    db.commit()
    db.refresh(agent)
    return AgentResponse.model_validate(agent)


def list_agents(db: Session, user: User, workspace_id: UUID) -> list[AgentResponse]:
    require_workspace_access(db, workspace_id, user, min_role=MemberRole.VIEWER)
    return [AgentResponse.model_validate(a) for a in repository.list_workspace_agents(db, workspace_id)]


def get_agent(db: Session, user: User, agent_id: UUID) -> AgentDetailResponse:
    agent = repository.get_agent_detail(db, agent_id)
    if not agent:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent not found.")
    require_workspace_access(db, agent.workspace_id, user, min_role=MemberRole.VIEWER)
    return AgentDetailResponse.model_validate(agent)


def update_agent(
    db: Session, user: User, agent_id: UUID, payload: AgentUpdateRequest, request: Request
) -> AgentResponse:
    agent = db.get(Agent, agent_id)
    if not agent:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent not found.")
    require_workspace_access(db, agent.workspace_id, user, min_role=MemberRole.ANALYST)
    if payload.name is not None:
        agent.name = payload.name.strip()
    if payload.description is not None:
        agent.description = payload.description
    if payload.system_instructions is not None:
        agent.system_instructions = payload.system_instructions
    if payload.provider is not None:
        _validate_provider(payload.provider)
        agent.provider = payload.provider
    if payload.model is not None:
        agent.model = payload.model
    if payload.allowed_tools is not None:
        agent.allowed_tools = _validate_tools(payload.allowed_tools)
    if payload.max_steps is not None:
        agent.max_steps = payload.max_steps
    if payload.require_approval is not None:
        agent.require_approval = payload.require_approval
    if payload.is_active is not None:
        agent.is_active = payload.is_active
    record_event(
        db,
        action="agent.updated",
        resource_type="agent",
        resource_id=str(agent.id),
        actor_user_id=user.id,
        organization_id=agent.organization_id,
        workspace_id=agent.workspace_id,
        request=request,
    )
    db.commit()
    db.refresh(agent)
    return AgentResponse.model_validate(agent)


def delete_agent(db: Session, user: User, agent_id: UUID, request: Request) -> None:
    agent = db.get(Agent, agent_id)
    if not agent:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent not found.")
    require_workspace_access(db, agent.workspace_id, user, min_role=MemberRole.ANALYST)
    org_id, ws_id, name = agent.organization_id, agent.workspace_id, agent.name
    db.delete(agent)
    record_event(
        db,
        action="agent.deleted",
        resource_type="agent",
        resource_id=str(agent_id),
        actor_user_id=user.id,
        organization_id=org_id,
        workspace_id=ws_id,
        details={"name": name},
        request=request,
    )
    db.commit()


async def start_run(
    db: Session,
    user: User,
    agent_id: UUID,
    payload: AgentRunCreateRequest,
    request: Request,
) -> AgentRunResponse:
    agent = db.get(Agent, agent_id)
    if not agent:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent not found.")
    require_workspace_access(db, agent.workspace_id, user, min_role=MemberRole.ANALYST)
    if not agent.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Agent is disabled.")

    run = AgentRun(
        agent_id=agent.id,
        organization_id=agent.organization_id,
        workspace_id=agent.workspace_id,
        triggered_by=user.id,
        task_input=payload.task_input,
        status="running",
    )
    db.add(run)
    db.flush()

    outcome = await run_agent_graph(
        db=db,
        organization_id=agent.organization_id,
        workspace_id=agent.workspace_id,
        agent_name=agent.name,
        system_instructions=agent.system_instructions,
        provider=agent.provider,
        model=agent.model,
        allowed_tools=list(agent.allowed_tools),
        max_steps=agent.max_steps,
        require_approval=agent.require_approval,
        task_input=payload.task_input,
    )
    run.status = outcome["status"]
    run.steps_executed = outcome["steps_executed"]
    run.execution_logs = outcome["execution_logs"]
    run.pending_action = outcome["pending_action"]
    run.final_output = outcome["final_output"]
    run.error_message = outcome["error_message"]
    run.latency_ms = outcome["latency_ms"]
    if run.status in ("completed", "failed"):
        run.completed_at = datetime.now(timezone.utc)

    record_event(
        db,
        action="agent.run_started",
        resource_type="agent_run",
        resource_id=str(run.id),
        actor_user_id=user.id,
        organization_id=agent.organization_id,
        workspace_id=agent.workspace_id,
        details={"agent": agent.name, "status": run.status},
        request=request,
    )
    db.commit()
    db.refresh(run)
    return AgentRunResponse.model_validate(run)


def get_run(db: Session, user: User, run_id: UUID) -> AgentRunResponse:
    run = repository.get_run(db, run_id)
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent run not found.")
    require_workspace_access(db, run.workspace_id, user, min_role=MemberRole.VIEWER)
    return AgentRunResponse.model_validate(run)


async def decide_approval(
    db: Session,
    user: User,
    run_id: UUID,
    payload: AgentApprovalRequest,
    request: Request,
) -> AgentRunResponse:
    run = repository.get_run(db, run_id)
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent run not found.")
    require_workspace_access(db, run.workspace_id, user, min_role=MemberRole.ANALYST)
    if run.status != "awaiting_approval" or not run.pending_action:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Run is not awaiting approval.",
        )

    run.approved_by = user.id
    run.approval_note = payload.note

    if not payload.approved:
        run.status = "rejected"
        logs = list(run.execution_logs)
        logs.append(
            {
                "node": "approval_gate",
                "status": "rejected",
                "detail": payload.note or "Rejected by human reviewer.",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        )
        run.execution_logs = logs
        run.pending_action = None
        run.completed_at = datetime.now(timezone.utc)
    else:
        agent = db.get(Agent, run.agent_id)
        outcome = await run_agent_graph(
            db=db,
            organization_id=run.organization_id,
            workspace_id=run.workspace_id,
            agent_name=agent.name,
            system_instructions=agent.system_instructions,
            provider=agent.provider,
            model=agent.model,
            allowed_tools=list(agent.allowed_tools),
            max_steps=agent.max_steps,
            require_approval=agent.require_approval,
            task_input=run.task_input,
            resume_from_logs=list(run.execution_logs),
            approved_action=dict(run.pending_action),
        )
        run.status = outcome["status"]
        run.steps_executed = outcome["steps_executed"]
        run.execution_logs = outcome["execution_logs"]
        run.pending_action = None
        run.final_output = outcome["final_output"]
        run.error_message = outcome["error_message"]
        run.latency_ms += outcome["latency_ms"]
        run.completed_at = datetime.now(timezone.utc)

    record_event(
        db,
        action="agent.run_approval_decided",
        resource_type="agent_run",
        resource_id=str(run.id),
        actor_user_id=user.id,
        organization_id=run.organization_id,
        workspace_id=run.workspace_id,
        details={"approved": payload.approved, "status": run.status},
        request=request,
    )
    db.commit()
    db.refresh(run)
    return AgentRunResponse.model_validate(run)
