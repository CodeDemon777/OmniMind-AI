"""Benchmark suite runner measuring accuracy, latency, speed, and unsupported claim ratio."""

from __future__ import annotations

import json
import time
import uuid
from pathlib import Path

from app.core.engine_store import get_engine_conn
from app.hallucination.detector import verify_response_grounding
from app.modules.llm.base import ChatMessage
from app.modules.llm.service import generate_completion
from app.optimization.inference_monitor import compute_tokens_per_sec
from app.rsi.version_manager import ensure_default_version

_REPO_ROOT = Path(__file__).resolve().parents[3]
_BENCHMARK_DIR = _REPO_ROOT / "benchmarks"
_RESULTS_DIR = _BENCHMARK_DIR / "evaluation_results"


def list_suites() -> list[dict[str, object]]:
    suites: list[dict[str, object]] = []
    if not _BENCHMARK_DIR.exists():
        return suites
    for path in sorted(_BENCHMARK_DIR.glob("*_questions.json")):
        try:
            items = json.loads(path.read_text(encoding="utf-8"))
            suites.append(
                {
                    "suite": path.stem.replace("_questions", ""),
                    "filename": path.name,
                    "question_count": len(items) if isinstance(items, list) else 0,
                }
            )
        except Exception:
            continue
    return suites


def load_suite(suite_name: str) -> list[dict[str, object]]:
    target = _BENCHMARK_DIR / f"{suite_name}_questions.json"
    if not target.exists():
        raise FileNotFoundError(f"Benchmark suite '{suite_name}' not found at {target}.")
    data = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError(f"Invalid benchmark format in {target.name}.")
    return data


def _score_keywords(answer: str, expected_keywords: list[str]) -> float:
    if not expected_keywords:
        return 1.0
    lower = (answer or "").lower()
    hits = sum(1 for kw in expected_keywords if str(kw).lower() in lower)
    return round(hits / len(expected_keywords), 3)


async def run_benchmark(
    suite_name: str,
    *,
    configuration: str = "harness",
    provider: str = "simulator",
    model: str = "omnimind-sim-v1",
    max_questions: int = 5,
    db_path: Path | None = None,
) -> dict[str, object]:
    """Run a benchmark suite and persist measured results in SQLite and JSON."""
    questions = load_suite(suite_name)[: max(1, min(max_questions, 20))]
    task_map = {
        "factual": "factual_qa",
        "coding": "coding",
        "reasoning": "reasoning",
    }
    task_type = task_map.get(suite_name, "factual_qa")
    prompt_ver = ensure_default_version(task_type, db_path)

    rows: list[dict[str, object]] = []
    acc_scores: list[float] = []
    latencies: list[int] = []
    tps_vals: list[float] = []
    unsup_vals: list[float] = []

    for item in questions:
        q_text = str(item.get("question", ""))
        expected = list(item.get("expected_keywords") or [])
        evidence = str(item.get("reference_context") or "")

        messages: list[ChatMessage] = []
        if configuration in ("harness", "harness_verified"):
            messages.append(ChatMessage(role="system", content=prompt_ver.system_prompt))
        user_content = f"Context:\n{evidence}\n\nQuestion: {q_text}" if (evidence and configuration == "harness_verified") else q_text
        messages.append(ChatMessage(role="user", content=user_content))

        res = await generate_completion(
            provider,
            model,
            messages,
            temperature=0.0 if configuration != "raw" else 0.5,
            max_tokens=384,
        )
        score = _score_keywords(res.content, expected)
        tps = compute_tokens_per_sec(res.completion_tokens, res.latency_ms)

        sources = [{"citation_index": 1, "content": evidence}] if evidence else []
        ver = verify_response_grounding(res.content, sources)

        acc_scores.append(score)
        latencies.append(res.latency_ms)
        tps_vals.append(tps)
        unsup_vals.append(ver.unsupported_ratio)
        rows.append(
            {
                "id": item.get("id"),
                "question": q_text,
                "expected_keywords": expected,
                "answer_preview": res.content[:240],
                "keyword_score": score,
                "latency_ms": res.latency_ms,
                "tokens_per_sec": tps,
                "verification_risk": ver.risk_level,
                "unsupported_ratio": ver.unsupported_ratio,
            }
        )

    n = max(1, len(rows))
    summary: dict[str, object] = {
        "id": str(uuid.uuid4()),
        "suite_name": suite_name,
        "configuration": configuration,
        "provider": provider,
        "model": model,
        "prompt_version": prompt_ver.version_id if configuration != "raw" else "none",
        "total_questions": len(rows),
        "accuracy": round(sum(acc_scores) / n, 3),
        "avg_latency_ms": round(sum(latencies) / n, 1),
        "avg_tokens_per_sec": round(sum(tps_vals) / n, 2),
        "avg_unsupported_ratio": round(sum(unsup_vals) / n, 3),
        "results": rows,
        "created_at": time.time(),
    }

    conn = get_engine_conn(db_path)
    try:
        conn.execute(
            """
            INSERT INTO rsi_benchmark_runs
              (id, suite_name, configuration, provider, model, total_questions,
               accuracy, avg_latency_ms, avg_tokens_per_sec, avg_unsupported_ratio,
               results_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                summary["id"],
                suite_name,
                configuration,
                provider,
                model,
                summary["total_questions"],
                summary["accuracy"],
                summary["avg_latency_ms"],
                summary["avg_tokens_per_sec"],
                summary["avg_unsupported_ratio"],
                json.dumps(rows),
                summary["created_at"],
            ),
        )
        conn.commit()
    finally:
        conn.close()

    try:
        _RESULTS_DIR.mkdir(parents=True, exist_ok=True)
        out_file = _RESULTS_DIR / f"{suite_name}_{configuration}_{summary['id'][:8]}.json"
        out_file.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    except Exception:
        pass

    return summary


def list_benchmark_runs(limit: int = 30, db_path: Path | None = None) -> list[dict[str, object]]:
    conn = get_engine_conn(db_path)
    try:
        rows = conn.execute(
            "SELECT * FROM rsi_benchmark_runs ORDER BY created_at DESC LIMIT ?",
            (max(1, min(limit, 100)),),
        ).fetchall()
        return [
            {
                "id": str(r["id"]),
                "suite_name": str(r["suite_name"]),
                "configuration": str(r["configuration"]),
                "provider": str(r["provider"]),
                "model": str(r["model"]),
                "total_questions": int(r["total_questions"]),
                "accuracy": float(r["accuracy"]),
                "avg_latency_ms": float(r["avg_latency_ms"]),
                "avg_tokens_per_sec": float(r["avg_tokens_per_sec"]),
                "avg_unsupported_ratio": float(r["avg_unsupported_ratio"]),
                "created_at": float(r["created_at"]),
            }
            for r in rows
        ]
    finally:
        conn.close()
