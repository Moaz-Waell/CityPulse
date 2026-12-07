"""The emergency Redis client and its shared "Redis down" memo (architecture.md §19.1, §19.4).

* :func:`create_redis`: connect timeout 0.5 s, socket timeout 1 s, **no** retries (an SOS must get
  ``503 SOS_UNAVAILABLE`` in about a second, so the app can show the direct-dial screen). Lazy: no
  connection is opened until the first command, so the service starts while Redis is down.
* :class:`RealtimeRedis`: wraps the client with :meth:`~RealtimeRedis.guard`. Any Redis error or
  timeout sets a memo for ``REDIS_DOWN_MEMO_S`` (5 s), except a plain ``WatchError`` (a normal
  optimistic-lock conflict; one caused by a lost connection does count). While the memo is set,
  :meth:`~RealtimeRedis.guard` raises
  :class:`RealtimeUnavailable` **before** any network call. Every realtime adapter (alert store,
  P4-02 tracking/pubsub) shares one instance, so one failure fails fast everywhere.
"""

from __future__ import annotations

import logging
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from redis.asyncio import Redis
from redis.asyncio.retry import Retry
from redis.backoff import NoBackoff
from redis.exceptions import RedisError, WatchError

from emergency.config import Settings
from emergency.domain.ports import RealtimeUnavailable

log = logging.getLogger(__name__)


_FAILURES = (RedisError, OSError, TimeoutError)


def _lost_connection(exc: WatchError) -> bool:
    """redis-py turns a connection error or timeout **after** ``WATCH`` into a ``WatchError``
    ("A TimeoutError occurred while watching one or more keys"). That is Redis failing, not a
    conflict: it must set the memo like any other failure."""
    for cause in (exc.__cause__, exc.__context__):
        if isinstance(cause, _FAILURES) and not isinstance(cause, WatchError):
            return True
    return "occurred while watching" in str(exc)


def create_redis(settings: Settings) -> Redis:
    """The service's client (``decode_responses=True``). Does not connect."""
    return Redis.from_url(
        settings.redis_url(),
        decode_responses=True,
        socket_connect_timeout=settings.emergency_redis_connect_timeout_s,
        socket_timeout=settings.emergency_redis_socket_timeout_s,
        retry=Retry(NoBackoff(), 0),
    )


class RealtimeRedis:
    """A Redis client plus the shared "Redis down" memo."""

    def __init__(
        self,
        client: Redis,
        *,
        memo_s: float = 5.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.client = client
        self._memo_s = memo_s
        self._clock = clock
        self._down_until: float | None = None

    @property
    def is_down(self) -> bool:
        return self._down_until is not None and self._clock() < self._down_until

    def mark_down(self) -> None:
        if not self.is_down:
            log.warning("realtime redis unavailable", extra={"memo_s": self._memo_s})
        self._down_until = self._clock() + self._memo_s

    def check(self) -> None:
        """Raise :class:`RealtimeUnavailable` at once while the memo is set."""
        if self.is_down:
            raise RealtimeUnavailable("Realtime store unavailable.")

    @asynccontextmanager
    async def guard(self) -> AsyncIterator[Redis]:
        """``async with realtime.guard() as r:`` → Redis errors become :class:`RealtimeUnavailable`.

        A conflict ``WatchError`` passes through unchanged (the caller retries); one caused by a
        lost connection sets the memo and becomes :class:`RealtimeUnavailable`.
        """
        self.check()
        try:
            yield self.client
        except WatchError as exc:
            if not _lost_connection(exc):
                raise
            self.mark_down()
            raise RealtimeUnavailable("Realtime store unavailable.") from exc
        except (RedisError, OSError, TimeoutError) as exc:
            self.mark_down()
            raise RealtimeUnavailable("Realtime store unavailable.") from exc

    async def aclose(self) -> None:
        await self.client.aclose()


__all__ = ["RealtimeRedis", "create_redis"]
