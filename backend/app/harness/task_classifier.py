"""Deterministic task classifier for model routing and prompt selection."""

from __future__ import annotations

import re
from dataclasses import dataclass

TASK_TYPES = (
    "rag_grounded",
    "structured_json",
    "coding",
    "reasoning",
    "summarization",
    "data_analysis",
    "factual_qa",
)

_CODE_RE = re.compile(
    r"\b(code|python|typescript|javascript|sql|fastapi|nextjs|react|function|class|bug|debug|refactor|regex|api endpoint|algorithm|compile|syntax)\b",
    re.I,
)
_REASON_RE = re.compile(
    r"\b(why|prove|derive|calculate|solve|compare|trade-?off|step by step|analyze|evaluate|logic|puzzle|probability|equation|plan)\b",
    re.I,
)
_SUMMARY_RE = re.compile(
    r"\b(summarize|summary|tl;dr|condense|key points|bullet points|recap|briefing)\b",
    re.I,
)
_DATA_RE = re.compile(
    r"\b(csv|excel|dataset|correlation|outlier|missing values|mean|median|revenue|kpi|table|metrics|distribution|forecast)\b",
    re.I,
)
_JSON_RE = re.compile(
    r"\b(json|schema|structured output|key-value|extract fields|pydantic)\b",
    re.I,
)


@dataclass(slots=True)
class TaskClassification:
    task_type: str
    complexity: str  # "low" | "medium" | "high"
    confidence: float
    signals: list[str]
    use_structured_cot: bool


def classify_task(
    prompt: str,
    *,
    has_rag_context: bool = False,
    require_structured_output: bool = False,
) -> TaskClassification:
    """Classify a prompt into a task category and complexity tier."""
    text = (prompt or "").strip()
    signals: list[str] = []

    if require_structured_output or _JSON_RE.search(text):
        signals.append("structured_schema")
        task_type = "structured_json"
        confidence = 0.9 if require_structured_output else 0.78
    elif has_rag_context:
        signals.append("rag_context_attached")
        task_type = "rag_grounded"
        confidence = 0.92
    elif _CODE_RE.search(text):
        signals.append("coding_keywords")
        task_type = "coding"
        confidence = 0.85
    elif _DATA_RE.search(text):
        signals.append("data_keywords")
        task_type = "data_analysis"
        confidence = 0.82
    elif _SUMMARY_RE.search(text):
        signals.append("summarization_keywords")
        task_type = "summarization"
        confidence = 0.84
    elif _REASON_RE.search(text):
        signals.append("reasoning_keywords")
        task_type = "reasoning"
        confidence = 0.78
    else:
        signals.append("default_factual")
        task_type = "factual_qa"
        confidence = 0.65

    length = len(text)
    if length > 600 or task_type in ("coding", "reasoning", "data_analysis"):
        complexity = "high" if length > 400 or "\n" in text else "medium"
    elif length > 180 or task_type in ("rag_grounded", "structured_json"):
        complexity = "medium"
    else:
        complexity = "low"

    use_structured_cot = task_type in ("reasoning", "coding", "data_analysis")
    return TaskClassification(
        task_type=task_type,
        complexity=complexity,
        confidence=confidence,
        signals=signals,
        use_structured_cot=use_structured_cot,
    )
