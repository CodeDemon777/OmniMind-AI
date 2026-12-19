from app.core.rate_limit import _check_memory_limit, reset_memory_buckets


def test_memory_rate_limiter_enforces_limit_and_retry_after():
    reset_memory_buckets()
    key = "test:auth:login:1.2.3.4"
    for _ in range(3):
        allowed, _ = _check_memory_limit(key, limit=3, window_seconds=60)
        assert allowed is True

    allowed, retry_after = _check_memory_limit(key, limit=3, window_seconds=60)
    assert allowed is False
    assert retry_after >= 1
    reset_memory_buckets()
