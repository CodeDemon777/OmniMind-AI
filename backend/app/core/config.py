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

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
