"""Unified 5-layer OmniMind AI Harness pipeline orchestrator."""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.hallucination.cove_engine import CoVeResult, run_cove
from app.hallucination.detector import VerificationReport, verify_response_grounding
from app.harness.guardrails import GuardrailReport, validate_input, validate_output
from app.harness.model_router import RoutingDecision, route_model
from app.harness.prompt_manager import build_prompt
from app.harness.retry_engine import run_with_retry
from app.harness.structured_output import validate_against_schema
from app.harness.task_classifier import TaskClassification, classify_task
from app.modules.knowledge import repository as kb_repo
from app.modules.llm.base import ChatMessage
from app.modules.llm.registry import registry
from app.modules.llm.service import generate_completion
from app.modules.rag.embeddings import embed_texts
from app.optimization.cache_manager import build_runtime_tuning
from app.optimization.inference_monitor import compute_tokens_per_sec
from app.optimization.semantic_cache import lookup as cache_lookup, store as cache_store
from app.rsi.experience_collector import record_experience


@dataclass(slots=True)
class HarnessRequest:
    workspace_id: str
    prompt: str
    organization_id: str | None = None
    provider: str | None = None
    model: str | None = None
    use_rag: bool = False
    rag_top_k: int = 3
    use_semantic_cache: bool = True
    cache_threshold: float = 0.92
    enable_cove: bool = False
    redact_pii: bool = False
    json_schema: dict[str, Any] | None = None
    max_retries: int = 2
    temperature: float | None = None
    max_tokens: int | None = None
    extra_system: str | None = None


@dataclass(slots=True)
class HarnessResponse:
    allowed: bool
    blocked_reason: str | None
    response_text: str
    experience_id: str
    classification: dict[str, Any]
    routing: dict[str, Any]
    runtime_tuning: dict[str, Any]
    input_guardrails: dict[str, Any]
    output_guardrails: dict[str, Any]
    prompt_version: str
    sources: list[dict[str, Any]] = field(default_factory=list)
    cache_hit: bool = False
    cache_similarity: float = 0.0
    attempts: int = 0
    retry_errors: list[str] = field(default_factory=list)
    structured_data: dict[str, Any] | None = None
    structured_valid: bool | None = None
    verification: dict[str, Any] | None = None
    cove: dict[str, Any] | None = None
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_ms: int = 0
    tokens_per_sec: float = 0.0


def _retrieve_workspace_sources(
    db: Session | None,
    *,
    organization_id: str | None,
    workspace_id: str,
    query: str,
    top_k: int,
) -> list[dict[str, Any]]:
    if db is None or not organization_id:
        return []
    try:
        vecs, _, _ = embed_texts([query])
        hits = kb_repo.search_workspace_chunks(
            db,
            organization_id=UUID(organization_id),
            workspace_id=UUID(workspace_id),
            query_embedding=vecs[0],
            candidate_limit=max(1, min(top_k, 8)),
        )
        return [
            {
                "citation_index": idx + 1,
                "chunk_id": str(ch.id),
                "filename": doc.filename,
                "title": doc.title,
                "score": round(float(score), 3),
                "content": ch.content[:700],
            }
            for idx, (ch, doc, score) in enumerate(hits)
        ]
    except Exception:
        return []


def _verification_to_dict(ver: VerificationReport) -> dict[str, Any]:
    return {
        "risk_level": ver.risk_level,
        "total_claims": ver.total_claims,
        "supported_claims": ver.supported_claims,
        "unsupported_claims": ver.unsupported_claims,
        "unsupported_ratio": ver.unsupported_ratio,
        "notes": ver.notes,
        "citations": asdict(ver.citation_report),
        "claim_checks": [asdict(c) for c in ver.claim_checks],
    }


def _cove_to_dict(cove: CoVeResult) -> dict[str, Any]:
    return asdict(cove)


async def execute_harness(
    req: HarnessRequest,
    *,
    db: Session | None = None,
    db_path: Path | None = None,
) -> HarnessResponse:
    """Run a prompt through the complete 5-layer OmniMind architecture."""
    overall_start = time.perf_counter()

    # 1. Input guardrails
    in_guard: GuardrailReport = validate_input(req.prompt, redact_pii=req.redact_pii)
    if not in_guard.allowed:
        exp_id = record_experience(
            workspace_id=req.workspace_id,
            prompt=req.prompt,
            response_text="",
            task_type="blocked",
            provider="guardrails",
            model="policy",
            prompt_version="none",
            latency_ms=max(1, int((time.perf_counter() - overall_start) * 1000)),
            tokens_per_sec=0.0,
            verification_risk="high",
            error_type="guardrail_blocked",
            db_path=db_path,
        )
        return HarnessResponse(
            allowed=False,
            blocked_reason=in_guard.reason,
            response_text="",
            experience_id=exp_id,
            classification={"task_type": "blocked", "complexity": "low", "confidence": 1.0, "signals": in_guard.flags, "use_structured_cot": False},
            routing={"provider": "none", "model": "none", "temperature": 0.0, "max_tokens": 0, "reason": "Blocked by input guardrails.", "fallback_used": False},
            runtime_tuning={},
            input_guardrails=asdict(in_guard),
            output_guardrails={},
            prompt_version="none",
        )

    clean_prompt = in_guard.sanitized_text

    # 2. Optional RAG retrieval (strictly workspace-isolated)
    sources = (
        _retrieve_workspace_sources(
            db,
            organization_id=req.organization_id,
            workspace_id=req.workspace_id,
            query=clean_prompt,
            top_k=req.rag_top_k,
        )
        if req.use_rag
        else []
    )

    # 3. Task classification, routing, KV runtime tuning
    classification: TaskClassification = classify_task(
        clean_prompt,
        has_rag_context=bool(sources),
        require_structured_output=req.json_schema is not None,
    )
    routing: RoutingDecision = await route_model(
        classification,
        requested_provider=req.provider,
        requested_model=req.model,
        temperature_override=req.temperature,
        max_tokens_override=req.max_tokens,
    )
    tuning = build_runtime_tuning(classification.task_type)

    # 4. Versioned prompt construction
    built = build_prompt(
        clean_prompt,
        classification,
        sources=sources,
        json_schema=req.json_schema,
        extra_system=req.extra_system,
        db_path=db_path,
    )

    # 5. Semantic cache lookup (skip cache when requesting strict RAG w/ changing docs? scoped by workspace+task)
    cache_enabled = req.use_semantic_cache and not req.json_schema
    if cache_enabled:
        hit = cache_lookup(
            req.workspace_id,
            clean_prompt,
            classification.task_type,
            threshold=req.cache_threshold,
            db_path=db_path,
        )
        if hit.hit and hit.response_text:
            latency_ms = max(1, int((time.perf_counter() - overall_start) * 1000))
            ver = verify_response_grounding(hit.response_text, sources)
            exp_id = record_experience(
                workspace_id=req.workspace_id,
                prompt=clean_prompt,
                response_text=hit.response_text,
                task_type=classification.task_type,
                provider=hit.provider or routing.provider,
                model=hit.model or routing.model,
                prompt_version=built.version_id,
                latency_ms=latency_ms,
                tokens_per_sec=0.0,
                cache_hit=True,
                verification_risk=ver.risk_level,
                unsupported_ratio=ver.unsupported_ratio,
                invalid_citations=len(ver.citation_report.invalid_ids),
                db_path=db_path,
            )
            return HarnessResponse(
                allowed=True,
                blocked_reason=None,
                response_text=hit.response_text,
                experience_id=exp_id,
                classification=asdict(classification),
                routing=asdict(routing),
                runtime_tuning=asdict(tuning),
                input_guardrails=asdict(in_guard),
                output_guardrails={"allowed": True, "sanitized_text": hit.response_text, "flags": [], "redactions": [], "reason": None},
                prompt_version=built.version_id,
                sources=sources,
                cache_hit=True,
                cache_similarity=hit.similarity,
                attempts=0,
                verification=_verification_to_dict(ver),
                latency_ms=latency_ms,
                tokens_per_sec=0.0,
            )

    # 6. Controlled retry loop + optional structured JSON validation
    async def _attempt(_attempt_num: int, feedback: str | None):
        user_msg = built.user_prompt
        if feedback:
            user_msg += f"\n\nPrevious attempt failed validation: {feedback}\nPlease fix and respond correctly."
        msgs = [
            ChatMessage(role="system", content=built.system_prompt),
            ChatMessage(role="user", content=user_msg),
        ]
        # Use Ollama's native structured JSON Schema format when available.
        if req.json_schema and routing.provider == "ollama":
            prov = registry.get("ollama")
            return await prov.generate(
                msgs,
                routing.model,
                temperature=routing.temperature,
                max_tokens=routing.max_tokens,
                json_schema=req.json_schema,
            )
        return await generate_completion(
            routing.provider,
            routing.model,
            msgs,
            temperature=routing.temperature,
            max_tokens=routing.max_tokens,
        )

    def _validate_structured(res) -> str | None:
        if not req.json_schema:
            return None
        _, err = validate_against_schema(res.content, req.json_schema)
        return err

    outcome = await run_with_retry(
        _attempt,
        max_attempts=req.max_retries if req.json_schema else max(1, min(req.max_retries, 2)),
        validator=_validate_structured if req.json_schema else None,
    )

    if outcome.value is None:
        latency_ms = max(1, int((time.perf_counter() - overall_start) * 1000))
        err_detail = "; ".join(outcome.errors) or "LLM execution failed."
        exp_id = record_experience(
            workspace_id=req.workspace_id,
            prompt=clean_prompt,
            response_text="",
            task_type=classification.task_type,
            provider=routing.provider,
            model=routing.model,
            prompt_version=built.version_id,
            latency_ms=latency_ms,
            tokens_per_sec=0.0,
            verification_risk="high",
            error_type="provider_failure",
            metadata={"errors": outcome.errors},
            db_path=db_path,
        )
        return HarnessResponse(
            allowed=True,
            blocked_reason=None,
            response_text=f"Error: {err_detail}",
            experience_id=exp_id,
            classification=asdict(classification),
            routing=asdict(routing),
            runtime_tuning=asdict(tuning),
            input_guardrails=asdict(in_guard),
            output_guardrails={"allowed": False, "sanitized_text": "", "flags": ["provider_error"], "redactions": [], "reason": err_detail},
            prompt_version=built.version_id,
            sources=sources,
            attempts=outcome.attempts,
            retry_errors=outcome.errors,
            structured_valid=False if req.json_schema else None,
            latency_ms=latency_ms,
        )

    llm_res = outcome.value
    out_guard = validate_output(llm_res.content)
    final_text = out_guard.sanitized_text if out_guard.allowed else llm_res.content

    structured_data: dict[str, Any] | None = None
    structured_valid: bool | None = None
    if req.json_schema:
        structured_data, schema_err = validate_against_schema(final_text, req.json_schema)
        structured_valid = schema_err is None

    # 7. Hallucination detection & optional CoVe verification
    ver = verify_response_grounding(final_text, sources)
    cove_dict: dict[str, Any] | None = None
    if req.enable_cove:
        evidence_text = "\n".join(f"[{s['citation_index']}] {s['content']}" for s in sources)
        cove_res = await run_cove(
            original_prompt=clean_prompt,
            draft_response=final_text,
            evidence_text=evidence_text,
            provider=routing.provider,
            model=routing.model,
            generator_model=routing.model,
        )
        cove_dict = _cove_to_dict(cove_res)

    latency_ms = max(1, int((time.perf_counter() - overall_start) * 1000))
    tps = compute_tokens_per_sec(llm_res.completion_tokens, llm_res.latency_ms or latency_ms)

    # 8. Store in semantic cache if healthy & non-error
    if cache_enabled and out_guard.allowed and ver.risk_level != "high":
        cache_store(
            req.workspace_id,
            clean_prompt,
            classification.task_type,
            llm_res.provider,
            llm_res.model,
            final_text,
            metadata={"prompt_version": built.version_id, "risk_level": ver.risk_level},
            db_path=db_path,
        )

    # 9. Record experience for RSI loop
    exp_id = record_experience(
        workspace_id=req.workspace_id,
        prompt=clean_prompt,
        response_text=final_text,
        task_type=classification.task_type,
        provider=llm_res.provider,
        model=llm_res.model,
        prompt_version=built.version_id,
        latency_ms=latency_ms,
        tokens_per_sec=tps,
        cache_hit=False,
        verification_risk=ver.risk_level,
        unsupported_ratio=ver.unsupported_ratio,
        invalid_citations=len(ver.citation_report.invalid_ids),
        structured_valid=structured_valid,
        db_path=db_path,
    )

    return HarnessResponse(
        allowed=True,
        blocked_reason=None,
        response_text=final_text,
        experience_id=exp_id,
        classification=asdict(classification),
        routing=asdict(routing),
        runtime_tuning=asdict(tuning),
        input_guardrails=asdict(in_guard),
        output_guardrails=asdict(out_guard),
        prompt_version=built.version_id,
        sources=sources,
        cache_hit=False,
        cache_similarity=0.0,
        attempts=outcome.attempts,
        retry_errors=outcome.errors,
        structured_data=structured_data,
        structured_valid=structured_valid,
        verification=_verification_to_dict(ver),
        cove=cove_dict,
        prompt_tokens=llm_res.prompt_tokens,
        completion_tokens=llm_res.completion_tokens,
        latency_ms=latency_ms,
        tokens_per_sec=tps,
    )
