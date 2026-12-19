import asyncio
from collections.abc import AsyncIterator
import time

from app.modules.llm.base import (
    ChatMessage,
    LLMProvider,
    LLMResult,
    LLMStreamChunk,
    ModelInfo,
    ProviderStatus,
    estimate_tokens,
)


class SimulatorProvider(LLMProvider):
    """Clearly labeled local development simulator for zero-cost testing without a live LLM."""

    provider_id = "simulator"
    display_name = "Local Simulator (Dev)"
    is_local = True
    is_simulator = True

    def _build_reply(self, messages: list[ChatMessage], model: str) -> str:
        last_user = next(
            (m.content for m in reversed(messages) if m.role == "user"),
            "",
        )
        system_msg = next((m.content for m in messages if m.role == "system"), None)
        sys_note = (
            f"System instructions received ({len(system_msg)} chars)."
            if system_msg
            else "No custom system prompt provided."
        )
        snippet = last_user.strip()[:280] or "(empty prompt)"
        return (
            f"[Local Simulator · {model}] No external LLM provider is active for this request, "
            "so this response is generated deterministically to verify streaming, conversation "
            "persistence, and usage tracking.\n\n"
            f"- **Echoed prompt:** {snippet}\n"
            f"- **Context:** {len(messages)} message(s) in conversation. {sys_note}\n\n"
            "To connect a real open-weight model, install **Ollama** locally (`ollama pull qwen2.5:3b`) "
            "or configure `HF_API_TOKEN` / `OPTIONAL_API_BASE_URL` in `backend/.env`."
        )

    async def get_status(self) -> ProviderStatus:
        return ProviderStatus(
            id=self.provider_id,
            name=self.display_name,
            available=True,
            configured=True,
            is_local=True,
            is_simulator=True,
            detail="Always available for local pipeline testing (not a real LLM).",
            models=[
                ModelInfo(
                    id="omnimind-sim-v1",
                    name="OmniMind Dev Simulator v1",
                    provider=self.provider_id,
                    description="Deterministic streaming simulator for verifying chat, storage, and metrics.",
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
    ) -> LLMResult:
        start = time.perf_counter()
        content = self._build_reply(messages, model or "omnimind-sim-v1")
        prompt_tokens = sum(estimate_tokens(m.content) for m in messages)
        completion_tokens = estimate_tokens(content)
        latency_ms = max(1, int((time.perf_counter() - start) * 1000))
        return LLMResult(
            content=content,
            provider=self.provider_id,
            model=model or "omnimind-sim-v1",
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
        content = self._build_reply(messages, model or "omnimind-sim-v1")
        prompt_tokens = sum(estimate_tokens(m.content) for m in messages)
        completion_tokens = estimate_tokens(content)
        words = content.split(" ")
        for idx, word in enumerate(words):
            suffix = " " if idx < len(words) - 1 else ""
            yield LLMStreamChunk(delta=word + suffix)
            await asyncio.sleep(0.015)
        yield LLMStreamChunk(
            delta="",
            done=True,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )
