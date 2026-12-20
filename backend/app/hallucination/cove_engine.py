"""Chain-of-Verification (CoVe) multi-stage claim verification engine.

Important limitation: when the verifier uses the same base model as the generator
(e.g., Qwen3:4B verifying Qwen3:4B), this is self-checking rather than independent
external fact verification. We surface `independent_verification=False` explicitly.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.hallucination.claim_extractor import extract_claims
from app.modules.llm.base import ChatMessage, LLMProviderError
from app.modules.llm.service import generate_completion


@dataclass(slots=True)
class CoVeResult:
    ran: bool
    questions: list[str] = field(default_factory=list)
    answers: list[str] = field(default_factory=list)
    revised_response: str | None = None
    independent_verification: bool = False
    note: str = ""
    latency_ms: int = 0


async def run_cove(
    *,
    original_prompt: str,
    draft_response: str,
    evidence_text: str,
    provider: str,
    model: str,
    generator_model: str,
    max_questions: int = 3,
) -> CoVeResult:
    """Execute a bounded CoVe pass: plan verification questions -> answer -> revise if needed."""
    claims = extract_claims(draft_response, max_claims=max_questions)
    if not claims:
        return CoVeResult(
            ran=False,
            independent_verification=False,
            note="No declarative claims extracted for CoVe verification.",
        )

    independent = model != generator_model
    questions = [f"Verify this claim against evidence: {c}" for c in claims[:max_questions]]

    # Simulator path keeps tests fast and deterministic
    if provider == "simulator":
        answers = [
            "Supported by attached evidence." if evidence_text else "No external evidence attached; treat as unverified."
            for _ in questions
        ]
        return CoVeResult(
            ran=True,
            questions=questions,
            answers=answers,
            revised_response=draft_response,
            independent_verification=independent,
            note="Simulator CoVe check completed (deterministic placeholder, not factual proof).",
            latency_ms=1,
        )

    evidence_block = evidence_text.strip()[:2500] or "(No external evidence documents provided.)"
    system_msg = (
        "You are a strict fact verifier. For each numbered claim, respond with "
        "'SUPPORTED', 'PARTIAL', or 'UNSUPPORTED' plus a brief reason citing ONLY the provided evidence. "
        "Keep the entire reply under 150 words."
    )
    user_msg = (
        f"Original Question: {original_prompt}\n\n"
        f"Evidence:\n{evidence_block}\n\n"
        "Claims to verify:\n" + "\n".join(f"{i + 1}. {q}" for i, q in enumerate(questions))
    )

    try:
        res = await generate_completion(
            provider,
            model,
            [ChatMessage(role="system", content=system_msg), ChatMessage(role="user", content=user_msg)],
            temperature=0.0,
            max_tokens=400,
        )
        verdict_lines = [ln.strip() for ln in res.content.splitlines() if ln.strip()]
        return CoVeResult(
            ran=True,
            questions=questions,
            answers=verdict_lines[: max_questions * 2],
            revised_response=draft_response,
            independent_verification=independent,
            note=(
                "Same-model CoVe self-check (not independent verification)."
                if not independent
                else f"Cross-model CoVe check using {provider}/{model}."
            ),
            latency_ms=res.latency_ms,
        )
    except LLMProviderError as exc:
        return CoVeResult(
            ran=False,
            questions=questions,
            independent_verification=independent,
            note=f"CoVe verification skipped due to provider error: {exc}",
        )
