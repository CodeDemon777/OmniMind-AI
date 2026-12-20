"""RSI experience collector storing measured runs in SQLite."""

from __future__ import annotations

import json
import time
import uuid
from pathlib import Path

from app.core.engine_store import get_engine_conn


def record_experience(
    *,
    workspace_id: str,
    prompt: str,
    response_text: str,
    task_type: str,
    provider: str,
    model: str,
    prompt_version: str,
    latency_ms: int,
    tokens_per_sec: float,
    cache_hit: bool = False,
    verification_risk: str = "unverified",
    unsupported_ratio: float = 0.0,
    invalid_citations: int = 0,
    structured_valid: bool | None = None,
    error_type: str | None = None,
    metadata: dict[str, object] | None = None,
    db_path: Path | None = None,
) -> str:
    exp_id = str(uuid.uuid4())
    conn = get_engine_conn(db_path)
    try:
        conn.execute(
            """
            INSERT INTO rsi_experiences
              (id, workspace_id, prompt, response_text, task_type, provider, model,
               prompt_version, latency_ms, tokens_per_sec, cache_hit, verification_risk,
               unsupported_ratio, invalid_citations, structured_valid, error_type,
               feedback_score, metadata_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?)
            """,
            (
                exp_id,
                workspace_id,
                prompt[:4000],
                response_text[:8000],
                task_type,
                provider,
                model,
                prompt_version,
                int(latency_ms),
                float(tokens_per_sec),
                1 if cache_hit else 0,
                verification_risk,
                float(unsupported_ratio),
                int(invalid_citations),
                None if structured_valid is None else (1 if structured_valid else 0),
                error_type,
                json.dumps(metadata or {}),
                time.time(),
            ),
        )
        conn.commit()
        return exp_id
    finally:
        conn.close()


def record_feedback(experience_id: str, score: int, db_path: Path | None = None) -> bool:
    bounded = max(1, min(5, int(score)))
    conn = get_engine_conn(db_path)
    try:
        cur = conn.execute(
            "UPDATE rsi_experiences SET feedback_score = ? WHERE id = ?",
            (bounded, experience_id),
        )
        conn.commit()
        return (cur.rowcount or 0) > 0
    finally:
        conn.close()


def list_experiences(
    workspace_id: str | None = None,
    limit: int = 50,
    db_path: Path | None = None,
) -> list[dict[str, object]]:
    conn = get_engine_conn(db_path)
    try:
        if workspace_id:
            rows = conn.execute(
                """
                SELECT * FROM rsi_experiences
                WHERE workspace_id = ?
                ORDER BY created_at DESC LIMIT ?
                """,
                (workspace_id, max(1, min(limit, 200))),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM rsi_experiences ORDER BY created_at DESC LIMIT ?",
                (max(1, min(limit, 200)),),
            ).fetchall()
        return [
            {
                "id": str(r["id"]),
                "workspace_id": str(r["workspace_id"]),
                "prompt": str(r["prompt"]),
                "task_type": str(r["task_type"]),
                "provider": str(r["provider"]),
                "model": str(r["model"]),
                "prompt_version": str(r["prompt_version"]),
                "latency_ms": int(r["latency_ms"]),
                "tokens_per_sec": float(r["tokens_per_sec"]),
                "cache_hit": bool(r["cache_hit"]),
                "verification_risk": str(r["verification_risk"]),
                "unsupported_ratio": float(r["unsupported_ratio"]),
                "invalid_citations": int(r["invalid_citations"]),
                "structured_valid": None if r["structured_valid"] is None else bool(r["structured_valid"]),
                "error_type": r["error_type"],
                "feedback_score": r["feedback_score"],
                "created_at": float(r["created_at"]),
            }
            for r in rows
        ]
    finally:
        conn.close()
