from datetime import datetime
import time
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.modules.auth.dependencies import get_current_user, require_workspace_access
from app.modules.auth.models import User
from app.modules.evaluations.models import EvaluationRun
from app.modules.knowledge import repository as kb_repo
from app.modules.llm.base import ChatMessage, LLMProviderError
from app.modules.llm.service import generate_completion
from app.modules.organizations.models import MemberRole
from app.modules.rag.embeddings import embed_texts, tokenize

router = APIRouter(prefix="/evaluations", tags=["Evaluations & LLMOps"])


class EvalCaseInput(BaseModel):
    question: str = Field(..., min_length=1, max_length=1000)
    expected_answer: str = Field(default="", max_length=2000)


class EvaluationRunCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    workspace_id: UUID
    name: str = Field(..., min_length=2, max_length=160)
    eval_type: str = Field(default="rag", pattern="^(rag|prompt|model_compare)$")
    provider: str = Field(default="simulator", max_length=64)
    model: str = Field(default="omnimind-sim-v1", max_length=160)
    test_cases: list[EvalCaseInput] = Field(..., min_length=1, max_length=20)


class EvaluationRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    workspace_id: UUID
    name: str
    eval_type: str
    provider: str
    model: str
    test_cases: list[dict[str, Any]]
    results_json: list[dict[str, Any]]
    avg_relevance: float
    avg_faithfulness: float
    avg_retrieval_precision: float
    avg_latency_ms: float
    error_rate: float
    status: str
    created_at: datetime


def _token_overlap(a: str, b: str) -> float:
    ta = set(tokenize(a))
    tb = set(tokenize(b))
    if not ta or not tb:
        return 0.0
    return round(len(ta & tb) / len(ta), 4)


@router.post("", response_model=EvaluationRunResponse, status_code=status.HTTP_201_CREATED)
async def create_evaluation_run(
    payload: EvaluationRunCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EvaluationRunResponse:
    ws, _ = require_workspace_access(db, payload.workspace_id, current_user, min_role=MemberRole.ANALYST)

    results: list[dict[str, Any]] = []
    rel_scores: list[float] = []
    faith_scores: list[float] = []
    ret_scores: list[float] = []
    latencies: list[int] = []
    errors = 0

    for case in payload.test_cases:
        vecs, _, _ = embed_texts([case.question])
        hits = kb_repo.search_workspace_chunks(
            db,
            organization_id=ws.organization_id,
            workspace_id=ws.id,
            query_embedding=vecs[0],
            candidate_limit=3,
        )
        context = "\n".join(ch.content for ch, _, _ in hits)
        retrieval_prec = (
            _token_overlap(case.expected_answer or case.question, context)
            if context
            else 0.0
        )

        start = time.perf_counter()
        try:
            llm_res = await generate_completion(
                payload.provider,
                payload.model,
                [
                    ChatMessage(role="system", content="Answer using only the provided context."),
                    ChatMessage(role="user", content=f"Context:\n{context}\n\nQuestion: {case.question}"),
                ],
                temperature=0.0,
            )
            answer = context[:320] if llm_res.provider == "simulator" and context else llm_res.content
            latency_ms = max(1, int((time.perf_counter() - start) * 1000))
            relevance = _token_overlap(case.expected_answer or case.question, answer)
            faithfulness = _token_overlap(answer, context) if context else 0.0
            status_val = "ok"
            err_msg = None
        except LLMProviderError as exc:
            errors += 1
            answer = ""
            latency_ms = max(1, int((time.perf_counter() - start) * 1000))
            relevance = 0.0
            faithfulness = 0.0
            status_val = "error"
            err_msg = str(exc)

        rel_scores.append(relevance)
        faith_scores.append(faithfulness)
        ret_scores.append(retrieval_prec)
        latencies.append(latency_ms)
        results.append(
            {
                "question": case.question,
                "expected_answer": case.expected_answer,
                "actual_answer": answer[:400],
                "sources_count": len(hits),
                "relevance": relevance,
                "faithfulness": faithfulness,
                "retrieval_precision": retrieval_prec,
                "latency_ms": latency_ms,
                "status": status_val,
                "error": err_msg,
            }
        )

    n = len(payload.test_cases)
    eval_run = EvaluationRun(
        organization_id=ws.organization_id,
        workspace_id=ws.id,
        created_by=current_user.id,
        name=payload.name.strip(),
        eval_type=payload.eval_type,
        provider=payload.provider,
        model=payload.model,
        test_cases=[c.model_dump() for c in payload.test_cases],
        results_json=results,
        avg_relevance=round(sum(rel_scores) / n, 4),
        avg_faithfulness=round(sum(faith_scores) / n, 4),
        avg_retrieval_precision=round(sum(ret_scores) / n, 4),
        avg_latency_ms=round(sum(latencies) / n, 1),
        error_rate=round(errors / n, 4),
        status="completed",
    )
    db.add(eval_run)
    db.commit()
    db.refresh(eval_run)
    return EvaluationRunResponse.model_validate(eval_run)


@router.get("", response_model=list[EvaluationRunResponse])
def list_evaluations(
    workspace_id: UUID = Query(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[EvaluationRunResponse]:
    require_workspace_access(db, workspace_id, current_user, min_role=MemberRole.VIEWER)
    stmt = (
        select(EvaluationRun)
        .where(EvaluationRun.workspace_id == workspace_id)
        .order_by(desc(EvaluationRun.created_at))
    )
    return [EvaluationRunResponse.model_validate(r) for r in db.scalars(stmt).all()]


@router.delete("/{eval_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_evaluation(
    eval_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    run = db.get(EvaluationRun, eval_id)
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evaluation run not found.")
    require_workspace_access(db, run.workspace_id, current_user, min_role=MemberRole.ANALYST)
    db.delete(run)
    db.commit()
