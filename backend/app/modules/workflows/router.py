from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import User
from app.modules.workflows import service
from app.modules.workflows.schemas import (
    ApprovalDecisionRequest,
    ApprovalRequestResponse,
    StartWorkflowRunRequest,
    WorkflowCreateRequest,
    WorkflowDetailResponse,
    WorkflowFromTemplateRequest,
    WorkflowResponse,
    WorkflowRunResponse,
    WorkflowTemplateInfo,
)

router = APIRouter(prefix="/workflows", tags=["Workflows"])


@router.get("/templates", response_model=list[WorkflowTemplateInfo])
def list_templates(_: User = Depends(get_current_user)) -> list[WorkflowTemplateInfo]:
    return service.list_templates()


@router.get("/approvals", response_model=list[ApprovalRequestResponse])
def list_approvals(
    workspace_id: UUID = Query(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ApprovalRequestResponse]:
    return service.list_approvals(db, current_user, workspace_id)


@router.post("/approvals/{approval_id}/decide", response_model=ApprovalRequestResponse)
async def decide_approval(
    approval_id: UUID,
    payload: ApprovalDecisionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApprovalRequestResponse:
    return await service.decide_approval(db, current_user, approval_id, payload)


@router.get("/runs/{run_id}", response_model=WorkflowRunResponse)
def get_run(
    run_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WorkflowRunResponse:
    return service.get_run(db, current_user, run_id)


@router.post("", response_model=WorkflowDetailResponse, status_code=status.HTTP_201_CREATED)
def create_workflow(
    payload: WorkflowCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WorkflowDetailResponse:
    return service.create_workflow(db, current_user, payload, request)


@router.post(
    "/from-template",
    response_model=WorkflowDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_from_template(
    payload: WorkflowFromTemplateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WorkflowDetailResponse:
    return service.create_from_template(db, current_user, payload, request)


@router.get("", response_model=list[WorkflowResponse])
def list_workflows(
    workspace_id: UUID = Query(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[WorkflowResponse]:
    return service.list_workflows(db, current_user, workspace_id)


@router.get("/{workflow_id}", response_model=WorkflowDetailResponse)
def get_workflow(
    workflow_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WorkflowDetailResponse:
    return service.get_workflow(db, current_user, workflow_id)


@router.delete("/{workflow_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_workflow(
    workflow_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    service.delete_workflow(db, current_user, workflow_id)


@router.post(
    "/{workflow_id}/runs",
    response_model=WorkflowRunResponse,
    status_code=status.HTTP_201_CREATED,
)
async def start_run(
    workflow_id: UUID,
    payload: StartWorkflowRunRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WorkflowRunResponse:
    return await service.start_run(db, current_user, workflow_id, payload)
