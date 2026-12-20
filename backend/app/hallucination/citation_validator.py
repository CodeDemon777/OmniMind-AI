"""Citation ID validator ensuring inline citations map to real retrieved sources."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_CITATION_RE = re.compile(r"\[(?:S)?(\d+)\]")


@dataclass(slots=True)
class CitationReport:
    found_ids: list[int] = field(default_factory=list)
    valid_ids: list[int] = field(default_factory=list)
    invalid_ids: list[int] = field(default_factory=list)
    uncited_sources: list[int] = field(default_factory=list)
    is_valid: bool = True
    coverage: float = 0.0


def validate_citations(text: str, available_source_ids: list[int]) -> CitationReport:
    """Verify that every `[n]` / `[Sn]` citation in `text` exists in retrieved sources."""
    allowed = set(available_source_ids)
    found_ordered: list[int] = []
    for match in _CITATION_RE.finditer(text or ""):
        cid = int(match.group(1))
        if cid not in found_ordered:
            found_ordered.append(cid)

    valid = [cid for cid in found_ordered if cid in allowed]
    invalid = [cid for cid in found_ordered if cid not in allowed]
    uncited = sorted(allowed - set(valid))

    if not allowed:
        coverage = 1.0 if not invalid else 0.0
    else:
        coverage = round(len(valid) / len(allowed), 3)

    return CitationReport(
        found_ids=found_ordered,
        valid_ids=valid,
        invalid_ids=invalid,
        uncited_sources=uncited,
        is_valid=len(invalid) == 0,
        coverage=coverage,
    )
