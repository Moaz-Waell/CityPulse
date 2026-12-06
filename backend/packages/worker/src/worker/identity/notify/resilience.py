"""Calls to notification providers (SAD Table 4.12): 5 s timeout, 3 back-off retries, breaker.

* :func:`call_with_retries` runs one provider call with a timeout. :class:`TransientError` and
  timeouts are retried after 0.5 s, 1 s and 2 s (a ``Retry-After`` ≤ 5 s replaces the delay; a
  longer one is capped at 5 s). :class:`~worker.runtime.PermanentError` is raised at once.
* :class:`CircuitBreaker`, one per provider: 5 consecutive failed calls open it for 60 s; then
  one trial call goes through (half-open). Success closes it, failure opens it again. While it is
  open, :class:`CircuitOpenError` is raised without calling the provider; the handler lets it
  propagate so the runtime redelivers later and dead-letters after 5 deliveries (Table 4.11).

Nothing here logs params, phone numbers, tokens or message text.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable, Sequence
from enum import StrEnum
from typing import Final

TIMEOUT_S: Final = 5.0
RETRY_DELAYS_S: Final = (0.5, 1.0, 2.0)
MAX_RETRY_AFTER_S: Final = 5.0
FAILURE_THRESHOLD: Final = 5
OPEN_FOR_S: Final = 60.0

logger = logging.getLogger("worker.identity.notify")

Clock = Callable[[], float]
Sleep = Callable[[float], Awaitable[None]]


class TransientError(Exception):
    """Timeout, network error, 5xx or 429: worth retrying."""

    def __init__(self, reason: str, *, retry_after: float | None = None) -> None:
        super().__init__(reason)
        self.retry_after = retry_after


class ProviderUnavailableError(Exception):
    """The provider is not configured (missing URL, credentials or service account). Retried by
    the runtime, then dead-lettered; never crashes the worker."""


class CircuitOpenError(Exception):
    """The provider's breaker is open; the call was not made."""


class BreakerState(StrEnum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitBreaker:
    def __init__(
        self,
        name: str,
        *,
        threshold: int = FAILURE_THRESHOLD,
        open_for_s: float = OPEN_FOR_S,
        clock: Clock = time.monotonic,
    ) -> None:
        self.name = name
        self._threshold = threshold
        self._open_for_s = open_for_s
        self._clock = clock
        self._failures = 0
        self._opened_at: float | None = None
        self._trial_running = False

    @property
    def state(self) -> BreakerState:
        if self._opened_at is None:
            return BreakerState.CLOSED
        if self._clock() - self._opened_at >= self._open_for_s:
            return BreakerState.HALF_OPEN
        return BreakerState.OPEN

    def before_call(self) -> None:
        """Raise :class:`CircuitOpenError` unless a call may go through now."""
        state = self.state
        if state is BreakerState.CLOSED:
            return
        if state is BreakerState.HALF_OPEN and not self._trial_running:
            self._trial_running = True
            return
        raise CircuitOpenError(self.name)

    def record_success(self) -> None:
        if self._opened_at is not None:
            logger.info("breaker closed", extra={"provider": self.name})
        self._failures = 0
        self._opened_at = None
        self._trial_running = False

    def record_failure(self) -> None:
        self._failures += 1
        was_trial = self._trial_running
        self._trial_running = False
        if was_trial or (self._opened_at is None and self._failures >= self._threshold):
            self._opened_at = self._clock()
            logger.warning("breaker opened", extra={"provider": self.name})

    def release(self) -> None:
        """The call ended without saying anything about the provider's health (e.g. a 4xx)."""
        self._trial_running = False


async def call_with_retries[T](
    call: Callable[[], Awaitable[T]],
    *,
    breaker: CircuitBreaker,
    timeout_s: float = TIMEOUT_S,
    delays: Sequence[float] = RETRY_DELAYS_S,
    sleep: Sleep = asyncio.sleep,
) -> T:
    attempts = len(delays) + 1
    for attempt in range(attempts):
        breaker.before_call()
        try:
            result = await asyncio.wait_for(call(), timeout_s)
        except (TransientError, TimeoutError) as exc:
            breaker.record_failure()
            logger.warning(
                "provider call failed",
                extra={
                    "provider": breaker.name,
                    "error": type(exc).__name__,
                    "attempt": attempt + 1,
                },
            )
            if attempt == attempts - 1:
                raise
            delay = delays[attempt]
            retry_after = exc.retry_after if isinstance(exc, TransientError) else None
            if retry_after is not None:
                delay = min(max(retry_after, 0.0), MAX_RETRY_AFTER_S)
            await sleep(delay)
        except BaseException:
            # PermanentError (a 4xx), ProviderUnavailableError, cancellation: the provider's
            # health is unknown, so the breaker neither counts it nor keeps the trial slot.
            breaker.release()
            raise
        else:
            breaker.record_success()
            return result
    raise AssertionError("unreachable")  # pragma: no cover


__all__ = [
    "BreakerState",
    "CircuitBreaker",
    "CircuitOpenError",
    "ProviderUnavailableError",
    "TransientError",
    "call_with_retries",
]
