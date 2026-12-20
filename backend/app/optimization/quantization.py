"""Ollama quantization inspection and RAM-aware local model recommendations."""

from __future__ import annotations

from dataclasses import dataclass, field

import httpx

from app.core.config import get_settings


@dataclass(slots=True)
class InstalledModelQuant:
    name: str
    parameter_size: str
    quantization_level: str
    size_gb: float
    family: str


@dataclass(slots=True)
class QuantizationProfile:
    ollama_reachable: bool
    installed_models: list[InstalledModelQuant] = field(default_factory=list)
    recommended_quantization: str = "Q4_K_M"
    recommended_context: int = 4096
    speculative_decoding_status: str = (
        "Not enabled: Ollama CPU-first inference with a single 4B model rarely benefits "
        "from speculative decoding unless a matching smaller draft model is benchmarked."
    )
    notes: list[str] = field(default_factory=list)


def get_quantization_profile() -> QuantizationProfile:
    """Inspect locally installed Ollama models and quantization metadata."""
    settings = get_settings()
    base_url = settings.ollama_base_url.rstrip("/")
    models: list[InstalledModelQuant] = []
    notes: list[str] = [
        "Q4_K_M balances memory headroom and quality on 16 GB RAM CPU laptops.",
        "Test Q5_K_M only when comparing quality vs. latency on the same benchmark suite.",
    ]

    try:
        with httpx.Client(timeout=3.0) as client:
            resp = client.get(f"{base_url}/api/tags")
            resp.raise_for_status()
            payload = resp.json()
        for item in payload.get("models", []):
            details = item.get("details") or {}
            size_bytes = float(item.get("size") or 0)
            models.append(
                InstalledModelQuant(
                    name=str(item.get("name", "")),
                    parameter_size=str(details.get("parameter_size") or "unknown"),
                    quantization_level=str(details.get("quantization_level") or "unknown"),
                    size_gb=round(size_bytes / (1024**3), 2),
                    family=str(details.get("family") or "unknown"),
                )
            )
        return QuantizationProfile(
            ollama_reachable=True,
            installed_models=models,
            recommended_quantization="Q4_K_M",
            recommended_context=settings.ollama_num_ctx,
            notes=notes,
        )
    except Exception as exc:
        notes.append(f"Ollama tags endpoint not reachable at {base_url}: {type(exc).__name__}")
        return QuantizationProfile(
            ollama_reachable=False,
            installed_models=[],
            recommended_quantization="Q4_K_M",
            recommended_context=settings.ollama_num_ctx,
            notes=notes,
        )
