"""Prompt manager bridging the AI Harness with RSI-versioned system prompts."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from app.harness.structured_output import build_json_instruction
from app.harness.task_classifier import TaskClassification
from app.rsi.version_manager import ensure_default_version


@dataclass(slots=True)
class BuiltPrompt:
    version_id: str
    system_prompt: str
    user_prompt: str


def build_prompt(
    user_prompt: str,
    classification: TaskClassification,
    *,
    sources: list[dict[str, object]] | None = None,
    json_schema: dict[str, object] | None = None,
    extra_system: str | None = None,
    db_path: Path | None = None,
) -> BuiltPrompt:
    """Assemble a versioned system prompt with optional RAG sources, CoT, and JSON schema."""
    ver = ensure_default_version(classification.task_type, db_path)
    system_parts: list[str] = [ver.system_prompt]

    if classification.use_structured_cot and not json_schema:
        system_parts.append("Structure your thinking concisely: (1) Key steps, (2) Final answer.")
    if json_schema:
        system_parts.append(build_json_instruction(json_schema))
    if extra_system and extra_system.strip():
        system_parts.append(extra_system.strip())

    user_parts: list[str] = []
    if sources:
        formatted = "\n".join(
            f"[{s.get('citation_index', i + 1)}] ({s.get('filename', 'source')}): {s.get('content', '')}"
            for i, s in enumerate(sources)
        )
        user_parts.append(f"Retrieved Sources:\n{formatted}")
    user_parts.append(user_prompt)

    return BuiltPrompt(
        version_id=ver.version_id,
        system_prompt="\n\n".join(system_parts),
        user_prompt="\n\n".join(user_parts),
    )
