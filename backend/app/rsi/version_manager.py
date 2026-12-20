"""Prompt version management with active-pointer promotion and instant rollback."""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from pathlib import Path

from app.core.engine_store import get_engine_conn

DEFAULT_SYSTEM_PROMPTS: dict[str, str] = {
    "factual_qa": (
        "You are OmniMind AI, an accurate, concise enterprise assistant. "
        "State facts clearly and admit uncertainty instead of inventing details."
    ),
    "rag_grounded": (
        "You are OmniMind AI, a grounded knowledge assistant. Answer using ONLY "
        "the provided source passages, cite source numbers like [1], and clearly state "
        "when the context does not contain the answer."
    ),
    "structured_json": (
        "You are OmniMind AI, a precise JSON extraction engine. Output strictly valid "
        "JSON matching the requested schema with no extra prose."
    ),
    "coding": (
        "You are OmniMind AI, a senior software engineer. Provide minimal, secure, "
        "runnable code with brief, clear explanations."
    ),
    "reasoning": (
        "You are OmniMind AI, an analytical reasoning assistant. Break the problem "
        "into clear concise steps, verify arithmetic/logic, and conclude decisively."
    ),
    "summarization": (
        "You are OmniMind AI, an executive summarizer. Produce concise, faithful "
        "bullet points without adding unsupported facts."
    ),
    "data_analysis": (
        "You are OmniMind AI, a rigorous data analyst. Reference exact provided metrics, "
        "highlight anomalies or missing data, and state limitations."
    ),
}


@dataclass(slots=True)
class PromptVersionRecord:
    version_id: str
    task_type: str
    label: str
    system_prompt: str
    parent_version_id: str | None
    rationale: str
    is_active: bool
    benchmark_score: float | None
    created_at: float


def _row_to_record(row) -> PromptVersionRecord:
    return PromptVersionRecord(
        version_id=str(row["version_id"]),
        task_type=str(row["task_type"]),
        label=str(row["label"]),
        system_prompt=str(row["system_prompt"]),
        parent_version_id=row["parent_version_id"],
        rationale=str(row["rationale"] or ""),
        is_active=bool(row["is_active"]),
        benchmark_score=float(row["benchmark_score"]) if row["benchmark_score"] is not None else None,
        created_at=float(row["created_at"]),
    )


def ensure_default_version(task_type: str, db_path: Path | None = None) -> PromptVersionRecord:
    conn = get_engine_conn(db_path)
    try:
        row = conn.execute(
            "SELECT * FROM rsi_prompt_versions WHERE task_type = ? AND is_active = 1 LIMIT 1",
            (task_type,),
        ).fetchone()
        if row:
            return _row_to_record(row)

        any_row = conn.execute(
            "SELECT * FROM rsi_prompt_versions WHERE task_type = ? ORDER BY created_at DESC LIMIT 1",
            (task_type,),
        ).fetchone()
        if any_row:
            conn.execute(
                "UPDATE rsi_prompt_versions SET is_active = 1 WHERE version_id = ?",
                (any_row["version_id"],),
            )
            conn.commit()
            refreshed = conn.execute(
                "SELECT * FROM rsi_prompt_versions WHERE version_id = ?",
                (any_row["version_id"],),
            ).fetchone()
            return _row_to_record(refreshed)

        vid = f"{task_type}-v1-base"
        prompt = DEFAULT_SYSTEM_PROMPTS.get(task_type, DEFAULT_SYSTEM_PROMPTS["factual_qa"])
        now = time.time()
        conn.execute(
            """
            INSERT INTO rsi_prompt_versions
              (version_id, task_type, label, system_prompt, parent_version_id, rationale, is_active, benchmark_score, created_at)
            VALUES (?, ?, ?, ?, NULL, ?, 1, NULL, ?)
            """,
            (vid, task_type, "v1 (baseline)", prompt, "Initial baseline prompt preset.", now),
        )
        conn.commit()
        created = conn.execute(
            "SELECT * FROM rsi_prompt_versions WHERE version_id = ?", (vid,)
        ).fetchone()
        return _row_to_record(created)
    finally:
        conn.close()


def create_version(
    task_type: str,
    label: str,
    system_prompt: str,
    *,
    parent_version_id: str | None = None,
    rationale: str = "",
    activate: bool = False,
    benchmark_score: float | None = None,
    db_path: Path | None = None,
) -> PromptVersionRecord:
    ensure_default_version(task_type, db_path)
    vid = f"{task_type}-{uuid.uuid4().hex[:8]}"
    now = time.time()
    conn = get_engine_conn(db_path)
    try:
        if activate:
            conn.execute(
                "UPDATE rsi_prompt_versions SET is_active = 0 WHERE task_type = ?",
                (task_type,),
            )
        conn.execute(
            """
            INSERT INTO rsi_prompt_versions
              (version_id, task_type, label, system_prompt, parent_version_id, rationale, is_active, benchmark_score, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                vid,
                task_type,
                label.strip() or f"candidate-{vid[-4:]}",
                system_prompt.strip(),
                parent_version_id,
                rationale.strip(),
                1 if activate else 0,
                benchmark_score,
                now,
            ),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM rsi_prompt_versions WHERE version_id = ?", (vid,)
        ).fetchone()
        return _row_to_record(row)
    finally:
        conn.close()


def list_versions(task_type: str | None = None, db_path: Path | None = None) -> list[PromptVersionRecord]:
    if task_type:
        ensure_default_version(task_type, db_path)
    conn = get_engine_conn(db_path)
    try:
        if task_type:
            rows = conn.execute(
                "SELECT * FROM rsi_prompt_versions WHERE task_type = ? ORDER BY created_at DESC",
                (task_type,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM rsi_prompt_versions ORDER BY task_type ASC, created_at DESC"
            ).fetchall()
        return [_row_to_record(r) for r in rows]
    finally:
        conn.close()


def promote_version(version_id: str, db_path: Path | None = None) -> PromptVersionRecord:
    conn = get_engine_conn(db_path)
    try:
        row = conn.execute(
            "SELECT * FROM rsi_prompt_versions WHERE version_id = ?", (version_id,)
        ).fetchone()
        if not row:
            raise ValueError(f"Prompt version '{version_id}' not found.")
        task_type = str(row["task_type"])
        conn.execute(
            "UPDATE rsi_prompt_versions SET is_active = 0 WHERE task_type = ?",
            (task_type,),
        )
        conn.execute(
            "UPDATE rsi_prompt_versions SET is_active = 1 WHERE version_id = ?",
            (version_id,),
        )
        conn.commit()
        updated = conn.execute(
            "SELECT * FROM rsi_prompt_versions WHERE version_id = ?", (version_id,)
        ).fetchone()
        return _row_to_record(updated)
    finally:
        conn.close()


def rollback_version(task_type: str, db_path: Path | None = None) -> PromptVersionRecord:
    """Roll back the active prompt to its parent (or previous chronological version)."""
    conn = get_engine_conn(db_path)
    try:
        current = conn.execute(
            "SELECT * FROM rsi_prompt_versions WHERE task_type = ? AND is_active = 1 LIMIT 1",
            (task_type,),
        ).fetchone()
        if not current:
            raise ValueError(f"No active prompt version found for '{task_type}'.")

        target_id = current["parent_version_id"]
        target = (
            conn.execute(
                "SELECT * FROM rsi_prompt_versions WHERE version_id = ?", (target_id,)
            ).fetchone()
            if target_id
            else None
        )
        if not target:
            target = conn.execute(
                """
                SELECT * FROM rsi_prompt_versions
                WHERE task_type = ? AND version_id != ?
                ORDER BY created_at DESC LIMIT 1
                """,
                (task_type, current["version_id"]),
            ).fetchone()
        if not target:
            raise ValueError(f"No previous version available to roll back for '{task_type}'.")

        conn.execute(
            "UPDATE rsi_prompt_versions SET is_active = 0 WHERE task_type = ?",
            (task_type,),
        )
        conn.execute(
            "UPDATE rsi_prompt_versions SET is_active = 1 WHERE version_id = ?",
            (target["version_id"],),
        )
        conn.commit()
        updated = conn.execute(
            "SELECT * FROM rsi_prompt_versions WHERE version_id = ?", (target["version_id"],)
        ).fetchone()
        return _row_to_record(updated)
    finally:
        conn.close()
