from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import User
from app.modules.datasets import service
from app.modules.datasets.schemas import (
    AskDatasetRequest,
    AskDatasetResponse,
    CleanDatasetRequest,
    DatasetDetailResponse,
    DatasetResponse,
)

router = APIRouter(prefix="/datasets", tags=["Dataset Intelligence"])


@router.post("", response_model=DatasetDetailResponse, status_code=status.HTTP_201_CREATED)
async def upload_dataset(
    request: Request,
    workspace_id: UUID = Form(...),
    name: str | None = Form(default=None),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DatasetDetailResponse:
    return await service.upload_dataset(db, current_user, workspace_id, file, name, request)


@router.get("", response_model=list[DatasetResponse])
def list_datasets(
    workspace_id: UUID = Query(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DatasetResponse]:
    return service.list_datasets(db, current_user, workspace_id)


@router.get("/{dataset_id}", response_model=DatasetDetailResponse)
def get_dataset(
    dataset_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DatasetDetailResponse:
    return service.get_dataset(db, current_user, dataset_id)


@router.post("/{dataset_id}/clean", response_model=DatasetDetailResponse)
def clean_dataset(
    dataset_id: UUID,
    payload: CleanDatasetRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DatasetDetailResponse:
    return service.clean_dataset(db, current_user, dataset_id, payload)


@router.get("/{dataset_id}/export")
def export_dataset(
    dataset_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    return service.export_dataset(db, current_user, dataset_id)


@router.post("/{dataset_id}/ask", response_model=AskDatasetResponse)
async def ask_dataset(
    dataset_id: UUID,
    payload: AskDatasetRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AskDatasetResponse:
    return await service.ask_dataset(db, current_user, dataset_id, payload)


@router.delete("/{dataset_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_dataset(
    dataset_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    service.delete_dataset(db, current_user, dataset_id)
