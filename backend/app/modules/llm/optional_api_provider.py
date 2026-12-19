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


class OptionalAPIProvider(LLMProvider):
    """Generic OpenAI-compatible API adapter (Groq, OpenRouter, LM Studio, vLLM, etc.)."""

    provider_id = "openai_compatible"
    display_name = "Custom OpenAI-Compatible API"
    is_local = False

    def __init__(self) -> None:
        self._settings = get_settings()

    @property
    def configured(self) -> bool:
        return bool(
            self._settings.optional_api_base_url.strip()
            and self._settings.optional_api_model.strip()
        )

    @property
    def endpoint(self) -> str:
        return self._settings.optional_api_base_url.rstrip("/") + "/chat/completions"

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self._settings.optional_api_key.strip():
            headers["Authorization"] = f"Bearer {self._settings.optional_api_key.strip()}"
        return headers

    async def get_status(self) -> ProviderStatus:
        models = (
            [
                ModelInfo(
                    id=self._settings.optional_api_model,
                    name=self._settings.optional_api_model,
                    provider=self.provider_id,
                    description=f"Configured via {self._settings.optional_api_base_url}",
                    is_local=False,
                )
            ]
            if self.configured
            else []
        )
        return ProviderStatus(
            id=self.provider_id,
            name=self.display_name,
            available=self.configured,
            configured=self.configured,
            is_local=False,
            detail=(
                f"Configured endpoint: {self._settings.optional_api_base_url}"
                if self.configured
                else "Set OPTIONAL_API_BASE_URL, OPTIONAL_API_KEY, and OPTIONAL_API_MODEL in backend/.env."
            ),
            models=models,
        )

    async def generate(
        self,
        messages: list[ChatMessage],
        model: str,
        *,
        temperature: float = 0.7,
        max_tokens: int = 1024,
    ) -> LLMResult:
        if not self.configured:
            raise LLMProviderError(
                "Custom OpenAI-compatible provider is not configured.",
                provider=self.provider_id,
                status_code=503,
            )
        start = time.perf_counter()
        target_model = model or self._settings.optional_api_model
        payload = {
            "model": target_model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": False,
        }
        try:
            async with httpx.AsyncClient(
                timeout=self._settings.llm_request_timeout_seconds
            ) as client:
                resp = await client.post(
                    self.endpoint, headers=self._headers(), json=payload
                )
                resp.raise_for_status()
                data = resp.json()
        except httpx.HTTPError as exc:
            raise LLMProviderError(
                f"Custom API request failed: {exc}", provider=self.provider_id
            ) from exc

        content = data["choices"][0]["message"]["content"]
        usage = data.get("usage") or {}
        latency_ms = max(1, int((time.perf_counter() - start) * 1000))
        return LLMResult(
            content=content,
            provider=self.provider_id,
            model=target_model,
            prompt_tokens=int(
                usage.get("prompt_tokens")
                or sum(estimate_tokens(m.content) for m in messages)
            ),
            completion_tokens=int(
                usage.get("completion_tokens") or estimate_tokens(content)
            ),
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
        if not self.configured:
            raise LLMProviderError(
                "Custom OpenAI-compatible provider is not configured.",
                provider=self.provider_id,
                status_code=503,
            )
        target_model = model or self._settings.optional_api_model
        payload = {
            "model": target_model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
        }
        full_text: list[str] = []
        try:
            async with httpx.AsyncClient(
                timeout=self._settings.llm_request_timeout_seconds
            ) as client:
                async with client.stream(
                    "POST", self.endpoint, headers=self._headers(), json=payload
                ) as resp:
                    resp.raise_for_status()
                    async for line in resp.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        raw = line[5:].strip()
                        if raw == "[DONE]":
                            break
                        data = json.loads(raw)
                        delta = (
                            data.get("choices", [{}])[0]
                            .get("delta", {})
                            .get("content", "")
                        )
                        if delta:
                            full_text.append(delta)
                            yield LLMStreamChunk(delta=delta)
        except httpx.HTTPError as exc:
            raise LLMProviderError(
                f"Custom API streaming failed: {exc}", provider=self.provider_id
            ) from exc

        yield LLMStreamChunk(
            delta="",
            done=True,
            prompt_tokens=sum(estimate_tokens(m.content) for m in messages),
            completion_tokens=estimate_tokens("".join(full_text)),
        )
