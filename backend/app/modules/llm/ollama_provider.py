from collections.abc import AsyncIterator
import json
import time

import httpx

from app.core.config import get_settings
from app.modules.llm.base import (
    ChatMessage,
    LLMProvider,
    LLMProviderError,
    LLMResult,
    LLMStreamChunk,
    ModelInfo,
    ProviderStatus,
    estimate_tokens,
)


class OllamaProvider(LLMProvider):
    """Local open-weight inference adapter using Ollama REST API."""

    provider_id = "ollama"
    display_name = "Ollama (Local)"
    is_local = True

    def __init__(self) -> None:
        self._settings = get_settings()

    @property
    def base_url(self) -> str:
        return self._settings.ollama_base_url.rstrip("/")

    async def get_status(self) -> ProviderStatus:
        try:
            async with httpx.AsyncClient(timeout=2.0) as client:
                resp = await client.get(f"{self.base_url}/api/tags")
                resp.raise_for_status()
                data = resp.json()
            models = []
            for m in data.get("models", []):
                name = m.get("name")
                if not name:
                    continue
                details = m.get("details") or {}
                param_size = details.get("parameter_size", "unknown size")
                quant = details.get("quantization_level")
                meta = f"{param_size}, {quant}" if quant else param_size
                models.append(
                    ModelInfo(
                        id=name,
                        name=name,
                        provider=self.provider_id,
                        description=f"Local Ollama model ({meta})",
                        is_local=True,
                    )
                )
            return ProviderStatus(
                id=self.provider_id,
                name=self.display_name,
                available=True,
                configured=True,
                is_local=True,
                detail=f"Connected to {self.base_url} ({len(models)} model(s) installed).",
                models=models,
            )
        except Exception:
            return ProviderStatus(
                id=self.provider_id,
                name=self.display_name,
                available=False,
                configured=True,
                is_local=True,
                detail=f"Not reachable at {self.base_url}. Start Ollama and pull a model (e.g. ollama pull qwen3:4b).",
                models=[
                    ModelInfo(
                        id=self._settings.ollama_default_model,
                        name=self._settings.ollama_default_model,
                        provider=self.provider_id,
                        description="Configured default Ollama model (not currently reachable).",
                        is_local=True,
                    )
                ],
            )

    async def generate(
        self,
        messages: list[ChatMessage],
        model: str,
        *,
        temperature: float = 0.7,
        max_tokens: int = 1024,
        json_schema: dict[str, object] | None = None,
    ) -> LLMResult:
        start = time.perf_counter()
        target_model = model or self._settings.ollama_default_model
        payload: dict[str, object] = {
            "model": target_model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens,
                "num_ctx": self._settings.ollama_num_ctx,
            },
        }
        if json_schema is not None:
            payload["format"] = json_schema
        if self._settings.ollama_think is not None:
            payload["think"] = self._settings.ollama_think
        try:
            async with httpx.AsyncClient(
                timeout=self._settings.llm_request_timeout_seconds
            ) as client:
                resp = await client.post(f"{self.base_url}/api/chat", json=payload)
                resp.raise_for_status()
                data = resp.json()
        except httpx.HTTPError as exc:
            detail = str(exc) or type(exc).__name__
            raise LLMProviderError(
                f"Ollama request failed ({self.base_url}): {detail}",
                provider=self.provider_id,
            ) from exc

        content = data.get("message", {}).get("content", "")
        prompt_tokens = int(
            data.get("prompt_eval_count")
            or sum(estimate_tokens(m.content) for m in messages)
        )
        completion_tokens = int(data.get("eval_count") or estimate_tokens(content))
        latency_ms = max(1, int((time.perf_counter() - start) * 1000))
        return LLMResult(
            content=content,
            provider=self.provider_id,
            model=target_model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            latency_ms=latency_ms,
        )

    async def stream(
        self,
        messages: list[ChatMessage],
        model: str,
        *,
        temperature: float = 0.7,
        max_tokens: int = 1024,
    ) -> AsyncIterator[LLMStreamChunk]:
        target_model = model or self._settings.ollama_default_model
        payload: dict[str, object] = {
            "model": target_model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": True,
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens,
                "num_ctx": self._settings.ollama_num_ctx,
            },
        }
        if self._settings.ollama_think is not None:
            payload["think"] = self._settings.ollama_think
        full_text: list[str] = []
        try:
            async with httpx.AsyncClient(
                timeout=self._settings.llm_request_timeout_seconds
            ) as client:
                async with client.stream(
                    "POST", f"{self.base_url}/api/chat", json=payload
                ) as resp:
                    resp.raise_for_status()
                    async for line in resp.aiter_lines():
                        if not line:
                            continue
                        data = json.loads(line)
                        delta = data.get("message", {}).get("content", "")
                        if delta:
                            full_text.append(delta)
                            yield LLMStreamChunk(delta=delta)
                        if data.get("done"):
                            yield LLMStreamChunk(
                                delta="",
                                done=True,
                                prompt_tokens=int(
                                    data.get("prompt_eval_count")
                                    or sum(estimate_tokens(m.content) for m in messages)
                                ),
                                completion_tokens=int(
                                    data.get("eval_count")
                                    or estimate_tokens("".join(full_text))
                                ),
                            )
                            return
        except httpx.HTTPError as exc:
            detail = str(exc) or type(exc).__name__
            raise LLMProviderError(
                f"Ollama streaming failed ({self.base_url}): {detail}",
                provider=self.provider_id,
            ) from exc
