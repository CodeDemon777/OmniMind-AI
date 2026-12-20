"""Failure pattern analyzer aggregating real recorded RSI experiences."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from app.core.engine_store import get_engine_conn


def analyze_failures(workspace_id: str | None = None, db_path: Path | None = None) -> dict[str, object]:
    """Summarize measured failure categories, latency, cache hit rate, and risk distribution."""
    conn = get_engine_conn(db_path)
    try:
        if workspace_id:
            rows = conn.execute(
                "SELECT * FROM rsi_experiences WHERE workspace_id = ? ORDER BY created_at DESC LIMIT 500",
                (workspace_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM rsi_experiences ORDER BY created_at DESC LIMIT 500"
            ).fetchall()
    finally:
        conn.close()

    total = len(rows)
    if total == 0:
        return {
            "total_experiences": 0,
            "failure_counts": {},
            "risk_counts": {},
            "cache_hit_rate": 0.0,
            "avg_latency_ms": 0.0,
            "avg_tokens_per_sec": 0.0,
            "avg_feedback": None,
            "top_issue_task_type": None,
            "recommendations": ["Run harness requests to collect baseline experiences before evolving prompts."],
        }

    failure_counts: Counter[str] = Counter()
    risk_counts: Counter[str] = Counter()
    task_issues: Counter[str] = Counter()
    cache_hits = 0
    latencies: list[int] = []
    tps_vals: list[float] = []
    feedbacks: list[int] = []

    for r in rows:
        risk = str(r["verification_risk"])
        risk_counts[risk] += 1
        if r["cache_hit"]:
            cache_hits += 1
        latencies.append(int(r["latency_ms"]))
        if float(r["tokens_per_sec"]) > 0:
            tps_vals.append(float(r["tokens_per_sec"]))
        if r["feedback_score"] is not None:
            feedbacks.append(int(r["feedback_score"]))

        task_type = str(r["task_type"])
        if r["error_type"]:
            failure_counts[f"runtime:{r['error_type']}"] += 1
            task_issues[task_type] += 1
        if int(r["invalid_citations"] or 0) > 0:
            failure_counts["invalid_citations"] += 1
            task_issues[task_type] += 1
        if risk == "high":
            failure_counts["high_hallucination_risk"] += 1
            task_issues[task_type] += 1
        if r["structured_valid"] == 0:
            failure_counts["structured_output_invalid"] += 1
            task_issues[task_type] += 1
        if r["feedback_score"] is not None and int(r["feedback_score"]) <= 2:
            failure_counts["low_user_feedback"] += 1
            task_issues[task_type] += 1

    recs: list[str] = []
    if failure_counts["invalid_citations"] > 0:
        recs.append("Tighten citation instructions to reference ONLY provided [n] source IDs.")
    if failure_counts["high_hallucination_risk"] > 0:
        recs.append("Require explicit abstention when evidence chunks do not directly support a claim.")
    if failure_counts["structured_output_invalid"] > 0:
        recs.append("Force temperature=0.0 and attach explicit JSON schema examples with retry feedback.")
    if not recs:
        recs.append("No systematic failures detected yet; expand benchmark coverage or collect user feedback.")

    top_task = task_issues.most_common(1)[0][0] if task_issues else None
    return {
        "total_experiences": total,
        "failure_counts": dict(failure_counts),
        "risk_counts": dict(risk_counts),
        "cache_hit_rate": round(cache_hits / total, 3),
        "avg_latency_ms": round(sum(latencies) / total, 1),
        "avg_tokens_per_sec": round(sum(tps_vals) / len(tps_vals), 2) if tps_vals else 0.0,
        "avg_feedback": round(sum(feedbacks) / len(feedbacks), 2) if feedbacks else None,
        "top_issue_task_type": top_task,
        "recommendations": recs,
    }
