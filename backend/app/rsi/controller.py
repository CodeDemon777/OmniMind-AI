"""RSI controller tying experience collection, failure analysis, evolution, and versioning."""

from __future__ import annotations

from pathlib import Path

from app.rsi.benchmark_engine import list_benchmark_runs, list_suites
from app.rsi.experience_collector import list_experiences
from app.rsi.failure_analyzer import analyze_failures
from app.rsi.prompt_evolver import propose_prompt_evolution
from app.rsi.version_manager import list_versions, promote_version, rollback_version


def get_rsi_overview(workspace_id: str | None = None, db_path: Path | None = None) -> dict[str, object]:
    return {
        "analysis": analyze_failures(workspace_id=workspace_id, db_path=db_path),
        "recent_experiences": list_experiences(workspace_id=workspace_id, limit=15, db_path=db_path),
        "prompt_versions": [
            {
                "version_id": v.version_id,
                "task_type": v.task_type,
                "label": v.label,
                "system_prompt": v.system_prompt,
                "parent_version_id": v.parent_version_id,
                "rationale": v.rationale,
                "is_active": v.is_active,
                "benchmark_score": v.benchmark_score,
                "created_at": v.created_at,
            }
            for v in list_versions(db_path=db_path)
        ],
        "benchmark_suites": list_suites(),
        "recent_benchmarks": list_benchmark_runs(limit=15, db_path=db_path),
    }


__all__ = [
    "get_rsi_overview",
    "propose_prompt_evolution",
    "promote_version",
    "rollback_version",
]
