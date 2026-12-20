"""Controlled async retry loop with feedback-aware correction attempts."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Generic, TypeVar

T = TypeVar("T")


@dataclass(slots=True)
class RetryOutcome(Generic[T]):
    success: bool
    value: T | None
    attempts: int
    errors: list[str] = field(default_factory=list)


async def run_with_retry(
    fn: Callable[[int, str | None], Awaitable[T]],
    *,
    max_attempts: int = 2,
    base_delay_s: float = 0.25,
    validator: Callable[[T], str | None] | None = None,
) -> RetryOutcome[T]:
    """Execute an async step with bounded retries and corrective error feedback.

    `fn` receives `(attempt_number_1_based, previous_error_or_none)`.
    If `validator(result)` returns an error string, the loop retries with that
    string passed as feedback so the model can self-correct structured outputs.
    """
    attempts = 0
    errors: list[str] = []
    feedback: str | None = None
    bounded = max(1, min(int(max_attempts), 5))

    while attempts < bounded:
        attempts += 1
        try:
            value = await fn(attempts, feedback)
            if validator is not None:
                err = validator(value)
                if err:
                    errors.append(f"attempt {attempts}: {err}")
                    feedback = err
                    if attempts < bounded:
                        await asyncio.sleep(base_delay_s * attempts)
                        continue
                    return RetryOutcome(success=False, value=value, attempts=attempts, errors=errors)
            return RetryOutcome(success=True, value=value, attempts=attempts, errors=errors)
        except Exception as exc:
            err_msg = str(exc) or type(exc).__name__
            errors.append(f"attempt {attempts}: {err_msg}")
            feedback = err_msg
            if attempts < bounded:
                await asyncio.sleep(base_delay_s * attempts)

    return RetryOutcome(success=False, value=None, attempts=attempts, errors=errors)
