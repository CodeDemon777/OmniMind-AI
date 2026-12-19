from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.modules.auth.dependencies import get_current_user, require_workspace_access
from app.modules.auth.models import User
from app.modules.organizations.models import MemberRole
from app.modules.training.models import RegisteredModel, TrainingJob
from app.modules.training.schemas import (
    RegisteredModelCreateRequest,
    RegisteredModelResponse,
    TrainingJobCreateRequest,
    TrainingJobResponse,
    TrainingJobUpdateRequest,
)

router = APIRouter(prefix="/training", tags=["Model Lab"])


@router.get("/notebooks")
def list_notebooks(_: User = Depends(get_current_user)) -> list[dict[str, str]]:
    return [
        {
            "id": "sentiment-baseline",
            "title": "Classical ML Sentiment Baseline",
            "environment": "local",
            "path": "ai/training/sentiment_baseline.py",
            "description": "TF-IDF + LogisticRegression baseline printing reproducible held-out JSON metrics.",
        },
        {
            "id": "distilbert-classification",
            "title": "DistilBERT Text Classification",
            "environment": "colab",
            "path": "ai/notebooks/colab/01_distilbert_text_classification.ipynb",
            "description": "Fine-tune DistilBERT on a small open dataset with checkpointing and held-out F1 evaluation.",
        },
        {
            "id": "lora-instruction-finetuning",
            "title": "LoRA / QLoRA Instruction Fine-Tuning",
            "environment": "kaggle",
            "path": "ai/notebooks/kaggle/02_lora_instruction_finetuning.ipynb",
            "description": "Parameter-efficient 4-bit QLoRA adaptation using PEFT and bitsandbytes.",
        },
    ]


@router.post("/jobs", response_model=TrainingJobResponse, status_code=status.HTTP_201_CREATED)
def create_job(
    payload: TrainingJobCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TrainingJobResponse:
    ws, _ = require_workspace_access(db, payload.workspace_id, current_user, min_role=MemberRole.ANALYST)
    job = TrainingJob(
        organization_id=ws.organization_id,
        workspace_id=ws.id,
        created_by=current_user.id,
        name=payload.name.strip(),
        task_type=payload.task_type,
        base_model=payload.base_model,
        dataset_name=payload.dataset_name,
        environment=payload.environment,
        hyperparameters=payload.hyperparameters,
        notes=payload.notes,
        status="planned",
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return TrainingJobResponse.model_validate(job)


@router.get("/jobs", response_model=list[TrainingJobResponse])
def list_jobs(
    workspace_id: UUID = Query(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TrainingJobResponse]:
    require_workspace_access(db, workspace_id, current_user, min_role=MemberRole.VIEWER)
    stmt = (
        select(TrainingJob)
        .where(TrainingJob.workspace_id == workspace_id)
        .order_by(desc(TrainingJob.created_at))
    )
    return [TrainingJobResponse.model_validate(j) for j in db.scalars(stmt).all()]


@router.patch("/jobs/{job_id}", response_model=TrainingJobResponse)
def update_job(
    job_id: UUID,
    payload: TrainingJobUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TrainingJobResponse:
    job = db.get(TrainingJob, job_id)
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Training job not found.")
    require_workspace_access(db, job.workspace_id, current_user, min_role=MemberRole.ANALYST)
    if payload.status is not None:
        job.status = payload.status
    if payload.metrics_json is not None:
        job.metrics_json = payload.metrics_json
    if payload.artifact_path is not None:
        job.artifact_path = payload.artifact_path
    if payload.notes is not None:
        job.notes = payload.notes
    db.commit()
    db.refresh(job)
    return TrainingJobResponse.model_validate(job)


@router.delete("/jobs/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_job(
    job_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    job = db.get(TrainingJob, job_id)
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Training job not found.")
    require_workspace_access(db, job.workspace_id, current_user, min_role=MemberRole.ANALYST)
    db.delete(job)
    db.commit()


@router.post("/models", response_model=RegisteredModelResponse, status_code=status.HTTP_201_CREATED)
def register_model(
    payload: RegisteredModelCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RegisteredModelResponse:
    ws, _ = require_workspace_access(db, payload.workspace_id, current_user, min_role=MemberRole.ANALYST)
    model = RegisteredModel(
        organization_id=ws.organization_id,
        workspace_id=ws.id,
        training_job_id=payload.training_job_id,
        name=payload.name.strip(),
        version=payload.version.strip(),
        base_model=payload.base_model,
        task_type=payload.task_type,
        provider_hint=payload.provider_hint,
        artifact_uri=payload.artifact_uri,
        license_name=payload.license_name,
        metrics_json=payload.metrics_json,
        model_card_md=payload.model_card_md,
    )
    db.add(model)
    db.commit()
    db.refresh(model)
    return RegisteredModelResponse.model_validate(model)


@router.get("/models", response_model=list[RegisteredModelResponse])
def list_models(
    workspace_id: UUID = Query(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[RegisteredModelResponse]:
    require_workspace_access(db, workspace_id, current_user, min_role=MemberRole.VIEWER)
    stmt = (
        select(RegisteredModel)
        .where(RegisteredModel.workspace_id == workspace_id)
        .order_by(desc(RegisteredModel.created_at))
    )
    return [RegisteredModelResponse.model_validate(m) for m in db.scalars(stmt).all()]


@router.delete("/models/{model_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_model(
    model_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    model = db.get(RegisteredModel, model_id)
    if not model:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Model not found.")
    require_workspace_access(db, model.workspace_id, current_user, min_role=MemberRole.ANALYST)
    db.delete(model)
    db.commit()
