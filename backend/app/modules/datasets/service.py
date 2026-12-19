from pathlib import Path
from uuid import UUID, uuid4

from fastapi import HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.modules.audit.service import record_event
from app.modules.auth.dependencies import require_workspace_access
from app.modules.auth.models import User
from app.modules.datasets.models import Dataset
from app.modules.datasets.profiler import clean_dataset_to_csv, profile_dataset
from app.modules.datasets.schemas import (
    AskDatasetRequest,
    AskDatasetResponse,
    CleanDatasetRequest,
    DatasetDetailResponse,
    DatasetResponse,
)
from app.modules.llm.base import ChatMessage, LLMProviderError
from app.modules.llm.service import generate_completion
from app.modules.organizations.models import MemberRole

settings = get_settings()
ALLOWED_EXT = {".csv", ".xlsx"}


def _dataset_root() -> Path:
    root = Path(settings.upload_dir).parent / "datasets"
    if not root.is_absolute():
        root = Path.cwd() / root
    root.mkdir(parents=True, exist_ok=True)
    return root


def _to_resp(ds: Dataset) -> DatasetResponse:
    return DatasetResponse(
        id=ds.id,
        organization_id=ds.organization_id,
        workspace_id=ds.workspace_id,
        name=ds.name,
        filename=ds.filename,
        file_type=ds.file_type,
        file_size_bytes=ds.file_size_bytes,
        row_count=ds.row_count,
        column_count=ds.column_count,
        duplicate_row_count=ds.duplicate_row_count,
        has_cleaned_version=bool(ds.cleaned_storage_path),
        status=ds.status,
        created_at=ds.created_at,
        updated_at=ds.updated_at,
    )


async def upload_dataset(
    db: Session,
    user: User,
    workspace_id: UUID,
    file: UploadFile,
    name: str | None,
    request: Request,
) -> DatasetDetailResponse:
    ws, _ = require_workspace_access(db, workspace_id, user, min_role=MemberRole.ANALYST)
    safe_name = Path(file.filename or "dataset.csv").name
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported dataset format. Upload .csv or .xlsx files.",
        )

    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="File is empty.")
    if len(raw) > settings.max_upload_size_mb * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds {settings.max_upload_size_mb} MB limit.",
        )

    ds_id = uuid4()
    storage_dir = _dataset_root() / str(ws.organization_id) / str(ws.id)
    storage_dir.mkdir(parents=True, exist_ok=True)
    stored_path = storage_dir / f"{ds_id}{ext}"
    stored_path.write_bytes(raw)

    try:
        profile = profile_dataset(stored_path, ext)
    except Exception as exc:
        if stored_path.exists():
            stored_path.unlink()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Could not parse dataset: {exc}",
        ) from exc

    ds = Dataset(
        id=ds_id,
        organization_id=ws.organization_id,
        workspace_id=ws.id,
        uploaded_by=user.id,
        name=(name or Path(safe_name).stem).strip()[:160],
        filename=safe_name,
        file_type=ext,
        file_size_bytes=len(raw),
        storage_path=str(stored_path),
        row_count=profile["row_count"],
        column_count=profile["column_count"],
        duplicate_row_count=profile["duplicate_row_count"],
        profile_json=profile,
        status="ready",
    )
    db.add(ds)
    record_event(
        db,
        action="dataset.uploaded",
        resource_type="dataset",
        resource_id=str(ds.id),
        actor_user_id=user.id,
        organization_id=ws.organization_id,
        workspace_id=ws.id,
        details={"filename": safe_name, "rows": ds.row_count, "columns": ds.column_count},
        request=request,
    )
    db.commit()
    db.refresh(ds)
    return DatasetDetailResponse(**_to_resp(ds).model_dump(), profile_json=ds.profile_json)


def list_datasets(db: Session, user: User, workspace_id: UUID) -> list[DatasetResponse]:
    require_workspace_access(db, workspace_id, user, min_role=MemberRole.VIEWER)
    stmt = (
        select(Dataset)
        .where(Dataset.workspace_id == workspace_id)
        .order_by(desc(Dataset.created_at))
    )
    return [_to_resp(d) for d in db.scalars(stmt).all()]


def get_dataset(db: Session, user: User, dataset_id: UUID) -> DatasetDetailResponse:
    ds = db.get(Dataset, dataset_id)
    if not ds:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found.")
    require_workspace_access(db, ds.workspace_id, user, min_role=MemberRole.VIEWER)
    return DatasetDetailResponse(**_to_resp(ds).model_dump(), profile_json=ds.profile_json)


def clean_dataset(
    db: Session, user: User, dataset_id: UUID, payload: CleanDatasetRequest
) -> DatasetDetailResponse:
    ds = db.get(Dataset, dataset_id)
    if not ds:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found.")
    require_workspace_access(db, ds.workspace_id, user, min_role=MemberRole.ANALYST)

    dst_path = Path(ds.storage_path).with_name(f"{ds.id}_cleaned.csv")
    result = clean_dataset_to_csv(
        Path(ds.storage_path),
        ds.file_type,
        dst_path,
        drop_duplicates=payload.drop_duplicates,
        fill_missing=payload.fill_missing,
    )
    new_profile = result["new_profile"]
    ds.cleaned_storage_path = str(dst_path)
    ds.row_count = new_profile["row_count"]
    ds.duplicate_row_count = new_profile["duplicate_row_count"]
    ds.profile_json = new_profile
    db.commit()
    db.refresh(ds)
    return DatasetDetailResponse(**_to_resp(ds).model_dump(), profile_json=ds.profile_json)


def export_dataset(db: Session, user: User, dataset_id: UUID) -> FileResponse:
    ds = db.get(Dataset, dataset_id)
    if not ds:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found.")
    require_workspace_access(db, ds.workspace_id, user, min_role=MemberRole.VIEWER)
    target = Path(ds.cleaned_storage_path or ds.storage_path)
    if not target.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset file missing on disk.")
    download_name = f"{Path(ds.filename).stem}_cleaned.csv" if ds.cleaned_storage_path else ds.filename
    return FileResponse(path=str(target), filename=download_name)


def delete_dataset(db: Session, user: User, dataset_id: UUID) -> None:
    ds = db.get(Dataset, dataset_id)
    if not ds:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found.")
    require_workspace_access(db, ds.workspace_id, user, min_role=MemberRole.ANALYST)
    paths = [Path(ds.storage_path)]
    if ds.cleaned_storage_path:
        paths.append(Path(ds.cleaned_storage_path))
    db.delete(ds)
    db.commit()
    for p in paths:
        try:
            if p.exists():
                p.unlink()
        except OSError:
            pass


async def ask_dataset(
    db: Session, user: User, dataset_id: UUID, payload: AskDatasetRequest
) -> AskDatasetResponse:
    ds = db.get(Dataset, dataset_id)
    if not ds:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found.")
    require_workspace_access(db, ds.workspace_id, user, min_role=MemberRole.VIEWER)

    prof = ds.profile_json or {}
    cols_summary = []
    for c in prof.get("columns", [])[:15]:
        line = f"- {c['name']} ({c['dtype']}): {c['missing_count']} missing, {c['unique_count']} unique"
        if "stats" in c:
            st = c["stats"]
            line += f", sum={st['sum']}, mean={st['mean']}, min={st['min']}, max={st['max']}, outliers={st['outliers']}"
        elif c.get("top_values"):
            tops = ", ".join(f"{tv['value']}({tv['count']})" for tv in c["top_values"][:3])
            line += f", top=[{tops}]"
        cols_summary.append(line)

    context = (
        f"Dataset: {ds.name} ({ds.row_count} rows, {ds.column_count} columns, "
        f"{ds.duplicate_row_count} duplicates, {prof.get('outlier_count', 0)} outliers)\n"
        + "\n".join(cols_summary)
    )

    provider = payload.provider or settings.default_llm_provider
    model = payload.model or settings.default_llm_model
    try:
        res = await generate_completion(
            provider,
            model,
            [
                ChatMessage(
                    role="system",
                    content="You are an enterprise data analyst. Answer strictly from the verified dataset profile provided.",
                ),
                ChatMessage(role="user", content=f"{context}\n\nQuestion: {payload.question}"),
            ],
            temperature=0.2,
        )
    except LLMProviderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    answer = res.content
    if res.provider == "simulator":
        answer = (
            f"**Dataset Insights for {ds.name}** (Local Dev Simulator):\n\n"
            f"{context}\n\n"
            f"*Switch to Ollama or Hugging Face to generate full natural-language SQL/narrative insights.*"
        )

    return AskDatasetResponse(
        dataset_id=ds.id,
        question=payload.question,
        answer=answer,
        provider=res.provider,
        model=res.model,
        latency_ms=res.latency_ms,
    )
