"""Unified API endpoints for AI Harness, Hallucination Verification, Optimization, and RSI."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.harness.orchestrator import HarnessRequest, execute_harness
from app.modules.auth.dependencies import get_current_user, require_workspace_access
from app.modules.auth.models import User
from app.modules.organizations.models import MemberRole
from app.optimization.cache_manager import build_runtime_tuning
from app.optimization.inference_monitor import get_memory_snapshot
from app.optimization.quantization import get_quantization_profile
from app.optimization.semantic_cache import clear_cache, get_stats as get_cache_stats
from app.rsi.benchmark_engine import run_benchmark
from app.rsi.controller import (
    get_rsi_overview,
    promote_version,
    propose_prompt_evolution,
    rollback_version,
)
from app.rsi.experience_collector import record_feedback

router = APIRouter(prefix="/engine", tags=["AI Engine (Harness / Verify / Optimize / RSI)"])


class HarnessRunPayload(BaseModel):
    workspace_id: UUID
    prompt: str = Field(..., min_length=1, max_length=12_000)
    provider: str | None = None
    model: str | None = None
    use_rag: bool = False
    rag_top_k: int = Field(default=3, ge=1, le=8)
    use_semantic_cache: bool = True
    cache_threshold: float = Field(default=0.92, ge=0.5, le=1.0)
    enable_cove: bool = False
    redact_pii: bool = False
    json_schema: dict[str, Any] | None = None
    max_retries: int = Field(default=2, ge=1, le=4)
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    max_tokens: int | None = Field(default=None, ge=32, le=4096)
    extra_system: str | None = None


class FeedbackPayload(BaseModel):
    score: int = Field(..., ge=1, le=5)


class EvolvePromptPayload(BaseModel):
    workspace_id: UUID
    task_type: str = Field(default="factual_qa", min_length=2, max_length=40)


class BenchmarkRunPayload(BaseModel):
    workspace_id: UUID
    suite_name: str = Field(default="factual", pattern="^(factual|coding|reasoning)$")
    configuration: str = Field(default="harness", pattern="^(raw|harness|harness_verified)$")
    provider: str = Field(default="simulator")
    model: str = Field(default="omnimind-sim-v1")
    max_questions: int = Field(default=5, ge=1, le=10)


@router.post("/harness/run")
async def run_harness_pipeline(
    payload: HarnessRunPayload,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    ws, _ = require_workspace_access(db, payload.workspace_id, user, min_role=MemberRole.VIEWER)
    result = await execute_harness(
        HarnessRequest(
            workspace_id=str(ws.id),
            organization_id=str(ws.organization_id),
            prompt=payload.prompt,
            provider=payload.provider,
            model=payload.model,
            use_rag=payload.use_rag,
            rag_top_k=payload.rag_top_k,
            use_semantic_cache=payload.use_semantic_cache,
            cache_threshold=payload.cache_threshold,
            enable_cove=payload.enable_cove,
            redact_pii=payload.redact_pii,
            json_schema=payload.json_schema,
            max_retries=payload.max_retries,
            temperature=payload.temperature,
            max_tokens=payload.max_tokens,
            extra_system=payload.extra_system,
        ),
        db=db,
    )
    return asdict(result)


@router.get("/optimization/overview")
def optimization_overview(
    workspace_id: UUID | None = Query(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    ws_str: str | None = None
    if workspace_id is not None:
        ws, _ = require_workspace_access(db, workspace_id, user, min_role=MemberRole.VIEWER)
        ws_str = str(ws.id)
    quant = get_quantization_profile()
    mem = get_memory_snapshot()
    return {
        "quantization": asdict(quant),
        "memory": asdict(mem),
        "semantic_cache": get_cache_stats(ws_str),
        "runtime_profiles": [
            asdict(build_runtime_tuning(t))
            for t in ("factual_qa", "rag_grounded", "structured_json", "coding", "reasoning", "summarization", "data_analysis")
        ],
    }


@router.delete("/optimization/cache")
def purge_semantic_cache(
    workspace_id: UUID = Query(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    ws, _ = require_workspace_access(db, workspace_id, user, min_role=MemberRole.ANALYST)
    removed = clear_cache(str(ws.id))
    return {"cleared": removed}


@router.get("/rsi/overview")
def rsi_overview(
    workspace_id: UUID | None = Query(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    ws_str: str | None = None
    if workspace_id is not None:
        ws, _ = require_workspace_access(db, workspace_id, user, min_role=MemberRole.VIEWER)
        ws_str = str(ws.id)
    return get_rsi_overview(ws_str)


@router.post("/rsi/experiences/{experience_id}/feedback")
def submit_experience_feedback(
    experience_id: str,
    payload: FeedbackPayload,
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _ = user
    ok = record_feedback(experience_id, payload.score)
    if not ok:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Experience record not found.")
    return {"ok": True, "experience_id": experience_id, "score": payload.score}


@router.post("/rsi/prompts/evolve")
def evolve_prompt(
    payload: EvolvePromptPayload,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    ws, _ = require_workspace_access(db, payload.workspace_id, user, min_role=MemberRole.ANALYST)
    candidate, report = propose_prompt_evolution(payload.task_type, workspace_id=str(ws.id), activate=False)
    return {
        "candidate": asdict(candidate),
        "analysis": report,
    }


@router.post("/rsi/prompts/{version_id}/promote")
def promote_prompt(
    version_id: str,
    workspace_id: UUID = Query(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    require_workspace_access(db, workspace_id, user, min_role=MemberRole.ANALYST)
    try:
        promoted = promote_version(version_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return asdict(promoted)


@router.post("/rsi/prompts/{task_type}/rollback")
def rollback_prompt(
    task_type: str,
    workspace_id: UUID = Query(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    require_workspace_access(db, workspace_id, user, min_role=MemberRole.ANALYST)
    try:
        rolled = rollback_version(task_type)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return asdict(rolled)


@router.post("/rsi/benchmarks/run")
async def trigger_benchmark(
    payload: BenchmarkRunPayload,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    require_workspace_access(db, payload.workspace_id, user, min_role=MemberRole.ANALYST)
    try:
        return await run_benchmark(
            payload.suite_name,
            configuration=payload.configuration,
            provider=payload.provider,
            model=payload.model,
            max_questions=payload.max_questions,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
