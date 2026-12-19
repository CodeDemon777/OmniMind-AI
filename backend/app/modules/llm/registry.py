from app.modules.llm.base import LLMProvider, LLMProviderError
from app.modules.llm.huggingface_provider import HuggingFaceProvider
from app.modules.llm.ollama_provider import OllamaProvider
from app.modules.llm.optional_api_provider import OptionalAPIProvider
from app.modules.llm.simulator_provider import SimulatorProvider


class ProviderRegistry:
    """Central registry of interchangeable LLM provider adapters."""

    def __init__(self) -> None:
        self._providers: dict[str, LLMProvider] = {
            "ollama": OllamaProvider(),
            "huggingface": HuggingFaceProvider(),
            "openai_compatible": OptionalAPIProvider(),
            "simulator": SimulatorProvider(),
        }

    def all(self) -> list[LLMProvider]:
        return list(self._providers.values())

    def get(self, provider_id: str) -> LLMProvider:
        provider = self._providers.get(provider_id)
        if not provider:
            raise LLMProviderError(
                f"Unknown LLM provider '{provider_id}'.",
                provider=provider_id,
                status_code=400,
            )
        return provider


registry = ProviderRegistry()
