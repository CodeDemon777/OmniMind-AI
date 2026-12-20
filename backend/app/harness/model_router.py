"""Model-agnostic router decoupled from any specific LLM vendor or weight."""

from __future__ import annotations

from dataclasses import dataclass

from app.core.config import get_settings
from app.harness.task_classifier import TaskClassification
from app.modules.llm.registry import registry


@dataclass(slots=True)
class RoutingDecision:
    provider: str
    model: str
    temperature: float
    max_tokens: int
    reason: str
    fallback_used: bool = False


_TASK_PARAMS: dict[str, tuple[float, int]] = {
    "factual_qa": (0.1, 512),
    "rag_grounded": (0.1, 640),
    "structured_json": (0.0, 640),
    "coding": (0.15, 1024),
    "reasoning": (0.2, 1024),
    "summarization": (0.2, 512),
    "data_analysis": (0.15, 768),
}


async def route_model(
    classification: TaskClassification,
    *,
    requested_provider: str | None = None,
    requested_model: str | None = None,
    temperature_override: float | None = None,
    max_tokens_override: int | None = None,
) -> RoutingDecision:
    """Select provider, model, and decoding parameters based on task and live availability."""
    settings = get_settings()
    base_temp, base_max_tokens = _TASK_PARAMS.get(classification.task_type, (0.2, 640))
    temperature = base_temp if temperature_override is None else float(temperature_override)
    max_tokens = base_max_tokens if max_tokens_override is None else int(max_tokens_override)

    # Explicit caller choice takes precedence
    if requested_provider:
        model = requested_model or (
            settings.ollama_default_model
            if requested_provider == "ollama"
            else "omnimind-sim-v1"
        )
        return RoutingDecision(
            provider=requested_provider,
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            reason=f"Caller selected {requested_provider}/{model} for {classification.task_type}.",
            fallback_used=False,
        )

    # Auto-routing prefers configured default if available, else local simulator fallback
    default_prov = settings.default_llm_provider
    default_model = settings.default_llm_model
    statuses = await registry.list_statuses()
    available_map = {s.id: s for s in statuses if s.available}

    if default_prov in available_map:
        status = available_map[default_prov]
        chosen_model = requested_model or (
            default_model
            if any(m.id == default_model for m in status.models)
            else (status.models[0].id if status.models else default_model)
        )
        return RoutingDecision(
            provider=default_prov,
            model=chosen_model,
            temperature=temperature,
            max_tokens=max_tokens,
            reason=f"Auto-routed {classification.task_type} ({classification.complexity}) to available default {default_prov}/{chosen_model}.",
            fallback_used=False,
        )

    # Fallback to any live non-simulator provider, then simulator
    for prov_id, status in available_map.items():
        if not status.is_simulator and status.models:
            chosen_model = status.models[0].id
            return RoutingDecision(
                provider=prov_id,
                model=chosen_model,
                temperature=temperature,
                max_tokens=max_tokens,
                reason=f"Default provider unavailable; routed {classification.task_type} to {prov_id}/{chosen_model}.",
                fallback_used=True,
            )

    return RoutingDecision(
        provider="simulator",
        model="omnimind-sim-v1",
        temperature=temperature,
        max_tokens=max_tokens,
        reason=f"No live LLM reachable; safely fell back to simulator for {classification.task_type}.",
        fallback_used=True,
    )
