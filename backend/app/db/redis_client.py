import logging
import redis

from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


def get_redis_client() -> redis.Redis:
    return redis.from_url(
        settings.redis_url,
        decode_responses=True,
        socket_connect_timeout=3,
        socket_timeout=3,
    )


def check_redis() -> dict[str, str | bool | None]:
    """Verify Redis connectivity with PING."""
    try:
        client = get_redis_client()
        pong = client.ping()
        info = client.info("server")
        return {
            "connected": bool(pong),
            "redis_version": info.get("redis_version"),
            "error": None,
        }
    except Exception as exc:
        logger.warning("Redis readiness check failed: %s", exc)
        return {
            "connected": False,
            "redis_version": None,
            "error": str(exc),
        }
