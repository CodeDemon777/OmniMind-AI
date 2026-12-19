import logging
import time
from collections import defaultdict, deque

from fastapi import Request, Response
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.db.redis_client import get_redis_client

logger = logging.getLogger(__name__)
settings = get_settings()

# In-memory sliding window fallback if Redis is temporarily unavailable
_memory_buckets: dict[str, deque[float]] = defaultdict(deque)

RATE_LIMITED_PATHS = {
    "/api/v1/auth/login",
    "/api/v1/auth/register",
}


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _check_redis_limit(key: str, limit: int, window_seconds: int) -> tuple[bool, int]:
    """Increment Redis counter and return (allowed, retry_after_seconds)."""
    try:
        client = get_redis_client()
        count = client.incr(key)
        if count == 1:
            client.expire(key, window_seconds)
        ttl = client.ttl(key)
        retry_after = max(1, int(ttl if ttl and ttl > 0 else window_seconds))
        return count <= limit, retry_after
    except Exception as exc:
        logger.debug("Redis rate limiter fallback to memory: %s", exc)
        return _check_memory_limit(key, limit, window_seconds)


def _check_memory_limit(key: str, limit: int, window_seconds: int) -> tuple[bool, int]:
    now = time.monotonic()
    bucket = _memory_buckets[key]
    while bucket and now - bucket[0] > window_seconds:
        bucket.popleft()
    if len(bucket) >= limit:
        retry_after = max(1, int(window_seconds - (now - bucket[0])))
        return False, retry_after
    bucket.append(now)
    return True, window_seconds


def reset_memory_buckets() -> None:
    _memory_buckets.clear()


async def auth_rate_limit_middleware(request: Request, call_next) -> Response:
    if (
        settings.rate_limit_enabled
        and request.method == "POST"
        and request.url.path in RATE_LIMITED_PATHS
    ):
        ip = _client_ip(request)
        key = f"omnimind:rl:{request.url.path}:{ip}"
        allowed, retry_after = _check_redis_limit(
            key,
            limit=settings.auth_rate_limit_requests,
            window_seconds=settings.auth_rate_limit_window_seconds,
        )
        if not allowed:
            return JSONResponse(
                status_code=429,
                content={
                    "detail": f"Too many requests. Please retry after {retry_after} seconds."
                },
                headers={"Retry-After": str(retry_after)},
            )
    return await call_next(request)
