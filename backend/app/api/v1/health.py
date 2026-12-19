from datetime import datetime, timezone
from fastapi import APIRouter, Response, status
from pydantic import BaseModel

from app.core.config import get_settings
from app.db.redis_client import check_redis
from app.db.session import check_database

router = APIRouter(prefix="/health", tags=["Health"])
settings = get_settings()


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
    environment: str
    timestamp: str


class DatabaseStatus(BaseModel):
    connected: bool
    postgres_version: str | None = None
    pgvector_enabled: bool
    pgvector_version: str | None = None
    error: str | None = None


class RedisStatus(BaseModel):
    connected: bool
    redis_version: str | None = None
    error: str | None = None


class ReadinessResponse(BaseModel):
    status: str
    service: str
    version: str
    environment: str
    timestamp: str
    database: DatabaseStatus
    redis: RedisStatus


@router.get("", response_model=HealthResponse, summary="Liveness check")
def liveness() -> HealthResponse:
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        timestamp=datetime.now(timezone.utc).isoformat(),
    )


@router.get("/ready", response_model=ReadinessResponse, summary="Readiness check")
def readiness(response: Response) -> ReadinessResponse:
    db_status = DatabaseStatus(**check_database())
    redis_status = RedisStatus(**check_redis())

    all_ready = db_status.connected and db_status.pgvector_enabled and redis_status.connected
    if not all_ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return ReadinessResponse(
        status="ready" if all_ready else "degraded",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        timestamp=datetime.now(timezone.utc).isoformat(),
        database=db_status,
        redis=redis_status,
    )
