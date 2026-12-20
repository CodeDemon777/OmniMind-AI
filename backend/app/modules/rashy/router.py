"""FastAPI routes exposing safe dry-run Rashy desktop agent controls."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.modules.auth.dependencies import get_current_user, require_workspace_access
from app.modules.auth.models import User
from app.modules.organizations.models import MemberRole
from app.modules.rashy import service

router = APIRouter(prefix="/rashy", tags=["Desktop Agent (Rashy)"])


class RashyDryRunRequest(BaseModel):
    workspace_id: UUID
    task_text: str = Field(..., min_length=1, max_length=500)
    provider: str = Field(default="fake:demo", max_length=120)
    max_turns: int = Field(default=2, ge=1, le=4)


class RashyNoteRequest(BaseModel):
    workspace_id: UUID
    app_name: str = Field(..., min_length=1, max_length=64)
    note: str = Field(..., min_length=1, max_length=200)


@router.get("/status")
def rashy_status(user: User = Depends(get_current_user)) -> dict[str, Any]:
    _ = user
    return service.get_status()


@router.get("/doctor")
def rashy_doctor(user: User = Depends(get_current_user)) -> dict[str, Any]:
    _ = user
    return service.run_doctor()


@router.post("/dry-run")
def rashy_dry_run(
    payload: RashyDryRunRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    ws, _ = require_workspace_access(db, payload.workspace_id, user, min_role=MemberRole.ANALYST)
    return service.run_dry_run(
        workspace_id=str(ws.id),
        task_text=payload.task_text,
        provider=payload.provider,
        max_turns=payload.max_turns,
    )


@router.get("/notes")
def rashy_list_notes(user: User = Depends(get_current_user)) -> dict[str, Any]:
    _ = user
    return service.list_notes()


@router.post("/notes")
def rashy_add_note(
    payload: RashyNoteRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    require_workspace_access(db, payload.workspace_id, user, min_role=MemberRole.ANALYST)
    return service.add_note(payload.app_name, payload.note)


@router.delete("/notes/{app_name}")
def rashy_remove_notes(
    app_name: str,
    workspace_id: UUID = Query(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    require_workspace_access(db, workspace_id, user, min_role=MemberRole.ANALYST)
    return service.remove_notes(app_name)
