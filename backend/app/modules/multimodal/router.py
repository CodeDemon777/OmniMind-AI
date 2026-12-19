from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.modules.auth.dependencies import require_workspace_access, get_current_user
from app.modules.auth.models import User
from app.modules.multimodal.adapters import detect_capabilities, inspect_image_bytes, try_ocr_bytes
from app.modules.multimodal.models import MultimodalJob
from app.modules.multimodal.schemas import CapabilityItem, MultimodalJobResponse, TTSRequest
from app.modules.organizations.models import MemberRole

router = APIRouter(prefix="/multimodal", tags=["Multimodal AI"])

ALLOWED_IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp"}
ALLOWED_AUDIO_EXT = {".wav", ".mp3", ".m4a", ".ogg", ".flac"}


@router.get("/capabilities", response_model=list[CapabilityItem])
def get_capabilities(_: User = Depends(get_current_user)) -> list[CapabilityItem]:
    return [CapabilityItem(**c) for c in detect_capabilities()]


@router.get("/jobs", response_model=list[MultimodalJobResponse])
def list_jobs(
    workspace_id: UUID = Query(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[MultimodalJobResponse]:
    require_workspace_access(db, workspace_id, current_user, min_role=MemberRole.VIEWER)
    stmt = (
        select(MultimodalJob)
        .where(MultimodalJob.workspace_id == workspace_id)
        .order_by(desc(MultimodalJob.created_at))
        .limit(50)
    )
    return [MultimodalJobResponse.model_validate(j) for j in db.scalars(stmt).all()]


@router.post("/image/inspect", response_model=MultimodalJobResponse, status_code=status.HTTP_201_CREATED)
async def inspect_image(
    workspace_id: UUID = Form(...),
    run_ocr: bool = Form(default=True),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MultimodalJobResponse:
    ws, _ = require_workspace_access(db, workspace_id, current_user, min_role=MemberRole.ANALYST)
    safe_name = Path(file.filename or "image.png").name
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_IMAGE_EXT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported image extension '{ext}'. Allowed: PNG, JPG, JPEG, GIF, WEBP.",
        )
    raw = await file.read()
    if not raw or len(raw) > 15 * 1024 * 1024:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid image size.")

    meta = inspect_image_bytes(raw, safe_name)
    ocr_text = None
    ocr_note = "OCR skipped."
    engine = "stdlib-struct"
    if run_ocr:
        ok, ocr_text, ocr_note = try_ocr_bytes(raw)
        if ok:
            engine = "stdlib-struct+tesseract"
    meta["ocr_note"] = ocr_note

    job = MultimodalJob(
        organization_id=ws.organization_id,
        workspace_id=ws.id,
        created_by=current_user.id,
        modality="ocr" if run_ocr else "image",
        engine=engine,
        filename=safe_name,
        status="completed",
        result_json=meta,
        output_text=ocr_text,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return MultimodalJobResponse.model_validate(job)


@router.post("/audio/transcribe", response_model=MultimodalJobResponse, status_code=status.HTTP_201_CREATED)
async def transcribe_audio(
    workspace_id: UUID = Form(...),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MultimodalJobResponse:
    ws, _ = require_workspace_access(db, workspace_id, current_user, min_role=MemberRole.ANALYST)
    safe_name = Path(file.filename or "audio.wav").name
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_AUDIO_EXT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported audio extension '{ext}'. Allowed: WAV, MP3, M4A, OGG, FLAC.",
        )
    raw = await file.read()
    caps = {c["id"]: c for c in detect_capabilities()}
    whisper_ready = caps["stt_whisper"]["available"]
    job = MultimodalJob(
        organization_id=ws.organization_id,
        workspace_id=ws.id,
        created_by=current_user.id,
        modality="stt",
        engine="whisper",
        filename=safe_name,
        status="engine_unavailable" if not whisper_ready else "completed",
        result_json={"size_bytes": len(raw), "detail": caps["stt_whisper"]["detail"]},
        output_text=None if not whisper_ready else "Whisper engine detected (ready for model run).",
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return MultimodalJobResponse.model_validate(job)


@router.post("/tts", response_model=MultimodalJobResponse, status_code=status.HTTP_201_CREATED)
def text_to_speech(
    payload: TTSRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MultimodalJobResponse:
    ws, _ = require_workspace_access(
        db, payload.workspace_id, current_user, min_role=MemberRole.ANALYST
    )
    caps = {c["id"]: c for c in detect_capabilities()}
    piper_ready = caps["tts_piper"]["available"]
    job = MultimodalJob(
        organization_id=ws.organization_id,
        workspace_id=ws.id,
        created_by=current_user.id,
        modality="tts",
        engine="piper",
        filename=None,
        status="engine_unavailable" if not piper_ready else "completed",
        result_json={"text_length": len(payload.text), "detail": caps["tts_piper"]["detail"]},
        output_text=payload.text if piper_ready else None,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return MultimodalJobResponse.model_validate(job)
