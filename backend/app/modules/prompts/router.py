from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import User
from app.modules.prompts import service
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

router = APIRouter(prefix="/prompts", tags=["Prompt Studio"])


@router.post("", response_model=PromptTemplateDetailResponse, status_code=status.HTTP_201_CREATED)
def create_prompt(
    payload: PromptCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PromptTemplateDetailResponse:
    return service.create_template(db, current_user, payload, request)


@router.get("", response_model=list[PromptTemplateResponse])
def list_prompts(
    workspace_id: UUID = Query(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[PromptTemplateResponse]:
    return service.list_templates(db, current_user, workspace_id)


@router.get("/{template_id}", response_model=PromptTemplateDetailResponse)
def get_prompt(
    template_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PromptTemplateDetailResponse:
    return service.get_template(db, current_user, template_id)


@router.delete("/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_prompt(
    template_id: UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    service.delete_template(db, current_user, template_id, request)


@router.post(
    "/{template_id}/versions",
    response_model=PromptVersionResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_prompt_version(
    template_id: UUID,
    payload: PromptVersionCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PromptVersionResponse:
    return service.create_version(db, current_user, template_id, payload, request)


@router.post("/{template_id}/test", response_model=PromptTestRunResponse)
async def test_prompt(
    template_id: UUID,
    payload: PromptTestRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PromptTestRunResponse:
    return await service.run_test(db, current_user, template_id, payload)


@router.post("/{template_id}/compare", response_model=PromptCompareResponse)
async def compare_prompt_versions(
    template_id: UUID,
    payload: PromptCompareRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PromptCompareResponse:
    return await service.compare_versions(db, current_user, template_id, payload)


@router.patch("/runs/{run_id}/score", response_model=PromptTestRunResponse)
def score_run(
    run_id: UUID,
    payload: ScoreTestRunRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PromptTestRunResponse:
    return service.score_test_run(db, current_user, run_id, payload)
