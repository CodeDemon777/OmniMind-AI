from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass, field


def estimate_tokens(text: str) -> int:
    """Lightweight heuristic token estimate (~4 chars/token) when provider omits counts."""
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)


@dataclass(slots=True)
class ChatMessage:
    role: str  # "system" | "user" | "assistant"
    content: str


@dataclass(slots=True)
class LLMResult:
    content: str
    provider: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_ms: int = 0


@dataclass(slots=True)
class LLMStreamChunk:
    delta: str
    done: bool = False
    prompt_tokens: int | None = None
    completion_tokens: int | None = None


@dataclass(slots=True)
class ModelInfo:
    id: str
    name: str
    provider: str
    description: str = ""
    is_local: bool = False


@dataclass(slots=True)
class ProviderStatus:
    id: str
    name: str
    available: bool
    configured: bool
    is_local: bool
    is_simulator: bool = False
    detail: str = ""
    models: list[ModelInfo] = field(default_factory=list)


class LLMProviderError(RuntimeError):
    """Raised when an LLM provider fails to complete a request."""

    def __init__(self, message: str, provider: str, status_code: int = 502):
        super().__init__(message)
        self.provider = provider
        self.status_code = status_code


class LLMProvider(ABC):
    """Common interface implemented by every model provider adapter."""

    provider_id: str
    display_name: str
    is_local: bool = False
    is_simulator: bool = False

    @abstractmethod
    async def get_status(self) -> ProviderStatus:
        raise NotImplementedError

    @abstractmethod
    async def generate(
        self,
        messages: list[ChatMessage],
        model: str,
        *,
        temperature: float = 0.7,
        max_tokens: int = 1024,
    ) -> LLMResult:
        raise NotImplementedError

    @abstractmethod
    async def stream(
        self,
        messages: list[ChatMessage],
        model: str,
        *,
        temperature: float = 0.7,
        max_tokens: int = 1024,
    ) -> AsyncIterator[LLMStreamChunk]:
        raise NotImplementedError
