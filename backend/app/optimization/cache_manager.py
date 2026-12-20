"""Ollama KV-cache and runtime decoding configuration optimizer.

Note: Ollama manages KV caching internally via llama.cpp. Instead of reimplementing
a KV cache, OmniMind tunes `num_ctx`, `num_predict`, `keep_alive`, and `temperature`
per task class so memory and CPU latency stay predictable.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.core.config import get_settings


@dataclass(slots=True)
class RuntimeTuning:
    task_type: str
    num_ctx: int
    num_predict: int
    temperature: float
    keep_alive: str
    rationale: str


_TASK_CAPS: dict[str, tuple[int, int, float, str]] = {
    "factual_qa": (2048, 384, 0.1, "Short KV context minimizes CPU prompt-eval latency."),
    "rag_grounded": (4096, 512, 0.1, "Balanced 4K KV window fits top-k chunks safely on 16 GB RAM."),
    "structured_json": (2048, 512, 0.0, "Zero temperature maximizes schema adherence."),
    "coding": (4096, 1024, 0.15, "Higher output budget preserves complete code snippets."),
    "reasoning": (4096, 896, 0.2, "Allows structured step-by-step analysis without runaway generation."),
    "summarization": (4096, 512, 0.2, "Larger context for input text, bounded summary output."),
    "data_analysis": (4096, 640, 0.15, "Fits schema/stats context with concise insight output."),
}


def build_runtime_tuning(task_type: str) -> RuntimeTuning:
    """Return KV-cache and decoding config tuned for the task and configured ceiling."""
    settings = get_settings()
    ceiling = max(1024, int(settings.ollama_num_ctx))
    ctx, pred, temp, why = _TASK_CAPS.get(
        task_type, (ceiling, 512, 0.2, "Balanced default Ollama runtime profile.")
    )
    return RuntimeTuning(
        task_type=task_type,
        num_ctx=min(ctx, ceiling),
        num_predict=pred,
        temperature=temp,
        keep_alive="10m",
        rationale=why,
    )
