"""Lightweight local SQLite store for OmniMind Engine layers (semantic cache & RSI).

Kept separate from the main PostgreSQL + pgvector operational database so the
optimization cache and RSI experiment history work zero-config on local Windows
and can be backed up, reset, or swapped independently.
"""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from threading import Lock

_BACKEND_DIR = Path(__file__).resolve().parents[2]
_DEFAULT_DB_PATH = _BACKEND_DIR / "data" / "omnimind_engine.db"
_init_lock = Lock()
_initialized_paths: set[str] = set()


def get_engine_db_path() -> Path:
    custom = os.environ.get("OMNIMIND_ENGINE_DB_PATH")
    if custom:
        return Path(custom)
    return _DEFAULT_DB_PATH


def get_engine_conn(db_path: Path | None = None) -> sqlite3.Connection:
    target = Path(db_path) if db_path else get_engine_db_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    key = str(target.resolve())
    with _init_lock:
        conn = sqlite3.connect(key, timeout=10.0)
        conn.row_factory = sqlite3.Row
        if key not in _initialized_paths:
            _init_schema(conn)
            _initialized_paths.add(key)
        return conn


def _init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS semantic_cache (
            id TEXT PRIMARY KEY,
            workspace_id TEXT NOT NULL,
            prompt TEXT NOT NULL,
            task_type TEXT NOT NULL,
            provider TEXT NOT NULL,
            model TEXT NOT NULL,
            response_text TEXT NOT NULL,
            metadata_json TEXT NOT NULL DEFAULT '{}',
            embedding_json TEXT NOT NULL,
            hit_count INTEGER NOT NULL DEFAULT 0,
            created_at REAL NOT NULL,
            expires_at REAL NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_semcache_scope
            ON semantic_cache (workspace_id, task_type, expires_at);

        CREATE TABLE IF NOT EXISTS rsi_experiences (
            id TEXT PRIMARY KEY,
            workspace_id TEXT NOT NULL,
            prompt TEXT NOT NULL,
            response_text TEXT NOT NULL,
            task_type TEXT NOT NULL,
            provider TEXT NOT NULL,
            model TEXT NOT NULL,
            prompt_version TEXT NOT NULL,
            latency_ms INTEGER NOT NULL,
            tokens_per_sec REAL NOT NULL,
            cache_hit INTEGER NOT NULL DEFAULT 0,
            verification_risk TEXT NOT NULL DEFAULT 'unknown',
            unsupported_ratio REAL NOT NULL DEFAULT 0.0,
            invalid_citations INTEGER NOT NULL DEFAULT 0,
            structured_valid INTEGER,
            error_type TEXT,
            feedback_score INTEGER,
            metadata_json TEXT NOT NULL DEFAULT '{}',
            created_at REAL NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_rsi_exp_ws_time
            ON rsi_experiences (workspace_id, created_at DESC);

        CREATE TABLE IF NOT EXISTS rsi_prompt_versions (
            version_id TEXT PRIMARY KEY,
            task_type TEXT NOT NULL,
            label TEXT NOT NULL,
            system_prompt TEXT NOT NULL,
            parent_version_id TEXT,
            rationale TEXT NOT NULL DEFAULT '',
            is_active INTEGER NOT NULL DEFAULT 0,
            benchmark_score REAL,
            created_at REAL NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_rsi_prompt_task
            ON rsi_prompt_versions (task_type, is_active);

        CREATE TABLE IF NOT EXISTS rsi_benchmark_runs (
            id TEXT PRIMARY KEY,
            suite_name TEXT NOT NULL,
            configuration TEXT NOT NULL,
            provider TEXT NOT NULL,
            model TEXT NOT NULL,
            total_questions INTEGER NOT NULL,
            accuracy REAL NOT NULL,
            avg_latency_ms REAL NOT NULL,
            avg_tokens_per_sec REAL NOT NULL,
            avg_unsupported_ratio REAL NOT NULL,
            results_json TEXT NOT NULL,
            created_at REAL NOT NULL
        );
        """
    )
    conn.commit()
