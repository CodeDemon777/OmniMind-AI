"""Prompt evolver generating candidate prompt revisions from real failure patterns."""

from __future__ import annotations

from pathlib import Path

from app.rsi.failure_analyzer import analyze_failures
from app.rsi.version_manager import PromptVersionRecord, create_version, ensure_default_version


def propose_prompt_evolution(
    task_type: str,
    *,
    workspace_id: str | None = None,
    activate: bool = False,
    db_path: Path | None = None,
) -> tuple[PromptVersionRecord, dict[str, object]]:
    """Create a candidate prompt revision informed by recorded failures (does not auto-promote by default)."""
    current = ensure_default_version(task_type, db_path)
    report = analyze_failures(workspace_id=workspace_id, db_path=db_path)
    failures: dict[str, int] = report.get("failure_counts", {})  # type: ignore[assignment]

    additions: list[str] = []
    reasons: list[str] = []
    if failures.get("invalid_citations", 0) > 0 or task_type == "rag_grounded":
        rule = "Only emit citation markers like [1] for exact source IDs present in the provided context."
        if rule not in current.system_prompt:
            additions.append(rule)
            reasons.append("addressed invalid_citations")
    if failures.get("high_hallucination_risk", 0) > 0:
        rule = "If the evidence does not directly verify a claim, say 'Not supported by provided sources' instead of guessing."
        if rule not in current.system_prompt:
            additions.append(rule)
            reasons.append("addressed high_hallucination_risk")
    if failures.get("structured_output_invalid", 0) > 0 or task_type == "structured_json":
        rule = "Output raw valid JSON only—never wrap prose before or after the JSON object."
        if rule not in current.system_prompt:
            additions.append(rule)
            reasons.append("addressed structured_output_invalid")
    if not additions:
        additions.append("Double-check arithmetic, constraints, and clarity before producing the final concise response.")
        reasons.append("general precision hardening from baseline")

    evolved_prompt = f"{current.system_prompt}\n" + "\n".join(f"- {a}" for a in additions)
    candidate = create_version(
        task_type=task_type,
        label=f"candidate ({', '.join(reasons)[:40]})",
        system_prompt=evolved_prompt,
        parent_version_id=current.version_id,
        rationale="; ".join(reasons),
        activate=activate,
        db_path=db_path,
    )
    return candidate, report
