"""Atomic factual claim extractor for grounding and Chain-of-Verification."""

from __future__ import annotations

import re

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n+")
_CITATION_STRIP_RE = re.compile(r"\[(?:S)?\d+\]")
_NON_CLAIM_PREFIX_RE = re.compile(
    r"^(here\s+(is|are)|sure|certainly|of course|let me|note:|warning:|sources?:|references?:)",
    re.I,
)


def extract_claims(text: str, *, max_claims: int = 12) -> list[str]:
    """Extract concise declarative sentences likely to contain verifiable claims."""
    if not text:
        return []

    claims: list[str] = []
    seen: set[str] = set()
    for raw in _SENTENCE_SPLIT_RE.split(text):
        cleaned = re.sub(r"^[-*•\d.)\s]+", "", raw).strip()
        cleaned = cleaned.replace("**", "").strip()
        bare = _CITATION_STRIP_RE.sub("", cleaned).strip()
        if len(bare) < 18:
            continue
        if bare.endswith("?"):
            continue
        if _NON_CLAIM_PREFIX_RE.match(bare):
            continue
        key = bare.lower()
        if key in seen:
            continue
        seen.add(key)
        claims.append(cleaned)
        if len(claims) >= max_claims:
            break
    return claims
