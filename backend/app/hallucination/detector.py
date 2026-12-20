"""Evidence-overlap hallucination risk detector."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.hallucination.citation_validator import CitationReport, validate_citations
from app.hallucination.claim_extractor import extract_claims

_WORD_RE = re.compile(r"[a-z0-9]{3,}")
_NUMBER_RE = re.compile(r"\b\d+(?:\.\d+)?%?\b")
_STOPWORDS = {
    "the", "and", "for", "that", "with", "this", "from", "are", "was", "were",
    "have", "has", "had", "not", "but", "can", "will", "into", "about", "more",
    "than", "then", "also", "only", "your", "their", "they", "them", "been",
    "would", "could", "should", "which", "when", "where", "while", "such",
}


def _content_tokens(text: str) -> set[str]:
    return {w for w in _WORD_RE.findall(text.lower()) if w not in _STOPWORDS}


@dataclass(slots=True)
class ClaimCheck:
    claim: str
    supported: bool
    overlap_score: float
    numeric_mismatch: bool = False
    supporting_source_ids: list[int] = field(default_factory=list)


@dataclass(slots=True)
class VerificationReport:
    risk_level: str  # "low" | "medium" | "high" | "unverified"
    total_claims: int
    supported_claims: int
    unsupported_claims: int
    unsupported_ratio: float
    citation_report: CitationReport
    claim_checks: list[ClaimCheck] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def verify_response_grounding(
    response_text: str,
    sources: list[dict[str, object]],
    *,
    support_threshold: float = 0.30,
) -> VerificationReport:
    """Assess factual grounding of an LLM response against retrieved source chunks.

    Each source dict should contain `citation_index` (int, 1-based) and `content` (str).
    Note: lexical/numeric overlap catches unsupported facts and fabricated numbers/citations
    fast at zero model cost, but does NOT guarantee full semantic entailment.
    """
    source_ids = [
        int(s.get("citation_index", idx + 1)) for idx, s in enumerate(sources)
    ]
    source_tokens_list = [
        (int(s.get("citation_index", idx + 1)), _content_tokens(str(s.get("content", ""))), set(_NUMBER_RE.findall(str(s.get("content", "")))))
        for idx, s in enumerate(sources)
    ]
    combined_numbers: set[str] = set()
    for _, _, nums in source_tokens_list:
        combined_numbers.update(nums)

    citation_report = validate_citations(response_text, source_ids)
    claims = extract_claims(response_text)
    notes: list[str] = []

    if not sources:
        if citation_report.invalid_ids:
            notes.append(f"Fabricated citation ID(s) without sources: {citation_report.invalid_ids}")
            risk = "high"
        else:
            notes.append("No external evidence sources provided; lexical grounding skipped.")
            risk = "unverified"
        return VerificationReport(
            risk_level=risk,
            total_claims=len(claims),
            supported_claims=0,
            unsupported_claims=0,
            unsupported_ratio=0.0,
            citation_report=citation_report,
            claim_checks=[],
            notes=notes,
        )

    checks: list[ClaimCheck] = []
    supported_count = 0
    for claim in claims:
        claim_toks = _content_tokens(claim)
        claim_nums = set(_NUMBER_RE.findall(claim))
        if not claim_toks:
            continue

        matching_ids: list[int] = []
        best_overlap = 0.0
        for sid, s_toks, _ in source_tokens_list:
            if not s_toks:
                continue
            ov = len(claim_toks & s_toks) / max(1, len(claim_toks))
            if ov > best_overlap:
                best_overlap = ov
            if ov >= support_threshold:
                matching_ids.append(sid)

        # Numbers appearing in the claim must appear somewhere in the sources (ignore bare 1..9 citation-like ints)
        unmatched_nums = {
            n for n in claim_nums if n not in combined_numbers and not (n.isdigit() and int(n) in source_ids)
        }
        numeric_mismatch = len(unmatched_nums) > 0
        is_supported = (best_overlap >= support_threshold) and not numeric_mismatch
        if is_supported:
            supported_count += 1
        checks.append(
            ClaimCheck(
                claim=claim,
                supported=is_supported,
                overlap_score=round(best_overlap, 3),
                numeric_mismatch=numeric_mismatch,
                supporting_source_ids=matching_ids,
            )
        )

    total = len(checks)
    unsupported = total - supported_count
    ratio = round(unsupported / total, 3) if total else 0.0

    if not citation_report.is_valid:
        notes.append(f"Invalid citation ID(s) detected: {citation_report.invalid_ids}")
    if any(c.numeric_mismatch for c in checks):
        notes.append("One or more numeric values in claims were not found in retrieved sources.")

    if not citation_report.is_valid or ratio > 0.5:
        risk = "high"
    elif ratio > 0.2 or any(c.numeric_mismatch for c in checks):
        risk = "medium"
    else:
        risk = "low"

    return VerificationReport(
        risk_level=risk,
        total_claims=total,
        supported_claims=supported_count,
        unsupported_claims=unsupported,
        unsupported_ratio=ratio,
        citation_report=citation_report,
        claim_checks=checks,
        notes=notes,
    )
