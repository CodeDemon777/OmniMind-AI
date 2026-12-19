from collections.abc import AsyncIterator

from app.modules.llm.base import ChatMessage, LLMResult, LLMStreamChunk, ModelInfo, ProviderStatus
from app.modules.llm.registry import registry


async def get_all_provider_statuses() -> list[ProviderStatus]:
    return [await provider.get_status() for provider in registry.all()]


async def list_all_models() -> list[ModelInfo]:
    statuses = await get_all_provider_statuses()
    models: list[ModelInfo] = []
    for status in statuses:
        models.extend(status.models)
    return models


async def generate_completion(
    provider_id: str,
    model: str,
    messages: list[ChatMessage],
    *,
    temperature: float = 0.7,
    max_tokens: int = 1024,
) -> LLMResult:
    provider = registry.get(provider_id)
    return await provider.generate(
        messages, model, temperature=temperature, max_tokens=max_tokens
    )


def stream_completion(
    provider_id: str,
    model: str,
    messages: list[ChatMessage],
    *,
    temperature: float = 0.7,
    max_tokens: int = 1024,
) -> AsyncIterator[LLMStreamChunk]:
    provider = registry.get(provider_id)
    return provider.stream(
        messages, model, temperature=temperature, max_tokens=max_tokens
    )
