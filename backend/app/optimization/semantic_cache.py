"""SQLite-backed cosine-similarity semantic cache reusing OmniMind embeddings."""

from __future__ import annotations

import json
import math
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

from app.core.engine_store import get_engine_conn
from app.modules.rag.embeddings import embed_texts


def _cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


@dataclass(slots=True)
class CacheLookupResult:
    hit: bool
    similarity: float = 0.0
    entry_id: str | None = None
    response_text: str | None = None
    provider: str | None = None
    model: str | None = None
    metadata: dict[str, object] | None = None


def lookup(
    workspace_id: str,
    prompt: str,
    task_type: str,
    *,
    threshold: float = 0.92,
    db_path: Path | None = None,
) -> CacheLookupResult:
    """Look up a semantically similar non-expired response inside the same workspace & task."""
    now = time.time()
    conn = get_engine_conn(db_path)
    try:
        rows = conn.execute(
            """
            SELECT id, response_text, provider, model, metadata_json, embedding_json
            FROM semantic_cache
            WHERE workspace_id = ? AND task_type = ? AND expires_at > ?
            ORDER BY created_at DESC
            LIMIT 250
            """,
            (workspace_id, task_type, now),
        ).fetchall()
        if not rows:
            return CacheLookupResult(hit=False)

        q_vecs, _, _ = embed_texts([prompt])
        q_vec = q_vecs[0]

        best_row = None
        best_sim = -1.0
        for row in rows:
            try:
                vec = json.loads(row["embedding_json"])
            except Exception:
                continue
            sim = _cosine(q_vec, vec)
            if sim > best_sim:
                best_sim = sim
                best_row = row

        if best_row is not None and best_sim >= threshold:
            conn.execute(
                "UPDATE semantic_cache SET hit_count = hit_count + 1 WHERE id = ?",
                (best_row["id"],),
            )
            conn.commit()
            try:
                meta = json.loads(best_row["metadata_json"] or "{}")
            except Exception:
                meta = {}
            return CacheLookupResult(
                hit=True,
                similarity=round(best_sim, 4),
                entry_id=str(best_row["id"]),
                response_text=str(best_row["response_text"]),
                provider=str(best_row["provider"]),
                model=str(best_row["model"]),
                metadata=meta,
            )
        return CacheLookupResult(hit=False, similarity=round(max(0.0, best_sim), 4))
    finally:
        conn.close()


def store(
    workspace_id: str,
    prompt: str,
    task_type: str,
    provider: str,
    model: str,
    response_text: str,
    *,
    metadata: dict[str, object] | None = None,
    ttl_seconds: int = 3600,
    db_path: Path | None = None,
) -> str:
    """Persist a response embedding into the semantic cache."""
    now = time.time()
    entry_id = str(uuid.uuid4())
    vecs, _, _ = embed_texts([prompt])
    conn = get_engine_conn(db_path)
    try:
        conn.execute(
            """
            INSERT INTO semantic_cache
              (id, workspace_id, prompt, task_type, provider, model,
               response_text, metadata_json, embedding_json, hit_count, created_at, expires_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
            """,
            (
                entry_id,
                workspace_id,
                prompt,
                task_type,
                provider,
                model,
                response_text,
                json.dumps(metadata or {}),
                json.dumps(vecs[0]),
                now,
                now + max(60, int(ttl_seconds)),
            ),
        )
        conn.commit()
        return entry_id
    finally:
        conn.close()


def get_stats(workspace_id: str | None = None, db_path: Path | None = None) -> dict[str, object]:
    """Return active semantic cache entry count and cumulative hit count."""
    now = time.time()
    conn = get_engine_conn(db_path)
    try:
        if workspace_id:
            row = conn.execute(
                """
                SELECT COUNT(*) AS entries, COALESCE(SUM(hit_count), 0) AS hits
                FROM semantic_cache
                WHERE workspace_id = ? AND expires_at > ?
                """,
                (workspace_id, now),
            ).fetchone()
        else:
            row = conn.execute(
                """
                SELECT COUNT(*) AS entries, COALESCE(SUM(hit_count), 0) AS hits
                FROM semantic_cache
                WHERE expires_at > ?
                """,
                (now,),
            ).fetchone()
        return {
            "active_entries": int(row["entries"] or 0),
            "total_hits": int(row["hits"] or 0),
        }
    finally:
        conn.close()


def clear_cache(workspace_id: str | None = None, db_path: Path | None = None) -> int:
    """Clear expired or workspace-scoped semantic cache entries."""
    conn = get_engine_conn(db_path)
    try:
        if workspace_id:
            cur = conn.execute("DELETE FROM semantic_cache WHERE workspace_id = ?", (workspace_id,))
        else:
            cur = conn.execute("DELETE FROM semantic_cache")
        conn.commit()
        return int(cur.rowcount or 0)
    finally:
        conn.close()
