from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables / .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "OmniMind AI"
    app_version: str = "0.1.0"
    app_env: str = "development"
    debug: bool = True
    api_v1_prefix: str = "/api/v1"

    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    postgres_user: str = "omnimind"
    postgres_password: str = "omnimind_dev_password"
    postgres_db: str = "omnimind_db"
    postgres_host: str = "localhost"
    postgres_port: int = 5433
    database_url: str = (
        "postgresql+psycopg://omnimind:omnimind_dev_password@localhost:5433/omnimind_db"
    )

    redis_url: str = "redis://localhost:6379/0"

    # Authentication & Security
    jwt_secret_key: str = "dev-only-insecure-secret-change-in-env-min-32-chars"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7
    cookie_secure: bool = False
    cookie_samesite: str = "lax"
    auth_cookie_domain: str = ""

    access_cookie_name: str = "omnimind_access"
    refresh_cookie_name: str = "omnimind_refresh"
    csrf_cookie_name: str = "omnimind_csrf"
    csrf_header_name: str = "X-CSRF-Token"

    # LLM Provider Gateway
    default_llm_provider: str = "simulator"
    default_llm_model: str = "omnimind-sim-v1"
    ollama_base_url: str = "http://localhost:11434"
    ollama_default_model: str = "qwen3:4b"
    ollama_num_ctx: int = 4096
    ollama_think: bool | None = None
    hf_api_token: str = ""
    hf_default_model: str = "Qwen/Qwen2.5-7B-Instruct"
    optional_api_base_url: str = ""
    optional_api_key: str = ""
    optional_api_model: str = ""
    llm_request_timeout_seconds: float = 120.0

    # Knowledge & RAG
    upload_dir: str = "data/uploads"
    max_upload_size_mb: int = 15
    embedding_provider: str = "auto"  # auto | local_hash | ollama | sentence_transformers
    embedding_dim: int = 384
    ollama_embedding_model: str = "nomic-embed-text"
    sentence_transformer_model: str = "BAAI/bge-small-en-v1.5"
    rag_chunk_size: int = 800
    rag_chunk_overlap: int = 120
    rag_top_k: int = 5

    # Rate Limiting
    rate_limit_enabled: bool = True
    auth_rate_limit_requests: int = 30
    auth_rate_limit_window_seconds: int = 60

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
