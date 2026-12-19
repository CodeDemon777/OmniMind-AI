from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.modules.agents import service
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
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import User

router = APIRouter(prefix="/agents", tags=["Agent Studio"])


@router.get("/tools", response_model=list[ToolInfoResponse])
def list_tools(_: User = Depends(get_current_user)) -> list[ToolInfoResponse]:
    return service.list_tools()


@router.post("", response_model=AgentResponse, status_code=status.HTTP_201_CREATED)
def create_agent(
    payload: AgentCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AgentResponse:
    return service.create_agent(db, current_user, payload, request)


@router.get("", response_model=list[AgentResponse])
def list_agents(
    workspace_id: UUID = Query(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AgentResponse]:
    return service.list_agents(db, current_user, workspace_id)


@router.get("/runs/{run_id}", response_model=AgentRunResponse)
def get_run(
    run_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AgentRunResponse:
    return service.get_run(db, current_user, run_id)


@router.post("/runs/{run_id}/approve", response_model=AgentRunResponse)
async def approve_run(
    run_id: UUID,
    payload: AgentApprovalRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AgentRunResponse:
    return await service.decide_approval(db, current_user, run_id, payload, request)


@router.get("/{agent_id}", response_model=AgentDetailResponse)
def get_agent(
    agent_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AgentDetailResponse:
    return service.get_agent(db, current_user, agent_id)


@router.patch("/{agent_id}", response_model=AgentResponse)
def update_agent(
    agent_id: UUID,
    payload: AgentUpdateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AgentResponse:
    return service.update_agent(db, current_user, agent_id, payload, request)


@router.delete("/{agent_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_agent(
    agent_id: UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    service.delete_agent(db, current_user, agent_id, request)


@router.post("/{agent_id}/runs", response_model=AgentRunResponse, status_code=status.HTTP_201_CREATED)
async def start_run(
    agent_id: UUID,
    payload: AgentRunCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AgentRunResponse:
    return await service.start_run(db, current_user, agent_id, payload, request)
