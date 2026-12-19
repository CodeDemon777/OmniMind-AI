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


class HuggingFaceProvider(LLMProvider):
    """Hosted open-weight inference adapter using Hugging Face Router (OpenAI-compatible API)."""

    provider_id = "huggingface"
    display_name = "Hugging Face Inference"
    is_local = False

    ROUTER_URL = "https://router.huggingface.co/v1/chat/completions"

    def __init__(self) -> None:
        self._settings = get_settings()

    @property
    def configured(self) -> bool:
        return bool(self._settings.hf_api_token.strip())

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._settings.hf_api_token.strip()}",
            "Content-Type": "application/json",
        }

    async def get_status(self) -> ProviderStatus:
        default_model = self._settings.hf_default_model
        return ProviderStatus(
            id=self.provider_id,
            name=self.display_name,
            available=self.configured,
            configured=self.configured,
            is_local=False,
            detail=(
                "HF_API_TOKEN configured."
                if self.configured
                else "Set HF_API_TOKEN in backend/.env to enable hosted open-weight models."
            ),
            models=[
                ModelInfo(
                    id=default_model,
                    name=default_model,
                    provider=self.provider_id,
                    description="Default Hugging Face Inference Router model.",
                    is_local=False,
                ),
                ModelInfo(
                    id="meta-llama/Llama-3.2-3B-Instruct",
                    name="Llama 3.2 3B Instruct",
                    provider=self.provider_id,
                    description="Compact open-weight instruction model (license review required).",
                    is_local=False,
                ),
            ],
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
                "Hugging Face provider is not configured (missing HF_API_TOKEN).",
                provider=self.provider_id,
                status_code=503,
            )
        start = time.perf_counter()
        target_model = model or self._settings.hf_default_model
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
                    self.ROUTER_URL, headers=self._headers(), json=payload
                )
                resp.raise_for_status()
                data = resp.json()
        except httpx.HTTPError as exc:
            raise LLMProviderError(
                f"Hugging Face request failed: {exc}", provider=self.provider_id
            ) from exc

        content = data["choices"][0]["message"]["content"]
        usage = data.get("usage") or {}
        prompt_tokens = int(
            usage.get("prompt_tokens")
            or sum(estimate_tokens(m.content) for m in messages)
        )
        completion_tokens = int(
            usage.get("completion_tokens") or estimate_tokens(content)
        )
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
        if not self.configured:
            raise LLMProviderError(
                "Hugging Face provider is not configured (missing HF_API_TOKEN).",
                provider=self.provider_id,
                status_code=503,
            )
        target_model = model or self._settings.hf_default_model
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
                    "POST", self.ROUTER_URL, headers=self._headers(), json=payload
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
                f"Hugging Face streaming failed: {exc}", provider=self.provider_id
            ) from exc

        yield LLMStreamChunk(
            delta="",
            done=True,
            prompt_tokens=sum(estimate_tokens(m.content) for m in messages),
            completion_tokens=estimate_tokens("".join(full_text)),
        )
