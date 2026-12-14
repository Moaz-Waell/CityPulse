"""Shared "Redis is down" memo of the Civic API (P3-06, P7-07, architecture.md §18).

The first Redis failure in the category cache or the intake script marks Redis down. While it is
marked down both skip Redis at once: the category cache serves PostgreSQL or its in-process copy,
the intake answers ``503 INTAKE_UNAVAILABLE`` without a connect attempt.

**Requests never test Redis again.** One background task does: it waits ``memo_s`` (5 s), runs
``probe`` (one ``PING`` with its own short timeouts) and, after a failed probe, the next one
``probe_every_s`` (1 s) later, until Redis answers. Only then does :meth:`RedisHealth.is_down`
become ``False``. Without a ``probe`` (tests) the memo simply ends after ``memo_s``.

**Late failures are ignored.** A request takes :meth:`RedisHealth.attempt` before it calls Redis
and hands it to :meth:`RedisHealth.mark_down`. If Redis was marked down, or came back, in between,
the failure says nothing new: it neither moves the probe nor opens another outage.

``GET /receipts`` does not use the memo. One instance per process, wired in ``civic.main``, which
also closes it (before the Redis client) at shutdown.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable

logger = logging.getLogger("civic.redis")

REDIS_DOWN_MEMO_S = 5.0
REDIS_PROBE_EVERY_S = 1.0
#: Upper bound of one whole probe, whatever the client's own timeouts do.
REDIS_PROBE_LIMIT_S = 1.0


class RedisHealth:
    def __init__(
        self,
        memo_s: float = REDIS_DOWN_MEMO_S,
        *,
        clock: Callable[[], float] = time.monotonic,
        probe: Callable[[], Awaitable[None]] | None = None,
        probe_every_s: float = REDIS_PROBE_EVERY_S,
        probe_timeout_s: float = REDIS_PROBE_LIMIT_S,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._memo_s = memo_s
        self._clock = clock
        self._probe = probe
        self._probe_every_s = probe_every_s
        self._probe_timeout_s = probe_timeout_s
        self._sleep = sleep
        self._down_since: float | None = None
        self._changes = 0  # +1 each time Redis is marked down or found back
        self._task: asyncio.Task[None] | None = None
        self._closed = False

    def attempt(self) -> int:
        """Take this before a Redis call and give it to :meth:`mark_down` if the call fails."""
        return self._changes

    def mark_down(self, attempt: int | None = None) -> None:
        """Record a failure. Only the first one of an outage counts (see the module text)."""
        if self.is_down() or (attempt is not None and attempt != self._changes):
            return
        self._down_since = self._clock()
        self._changes += 1
        logger.warning("redis marked down")
        if self._probe is not None and not self._closed:
            self._task = asyncio.create_task(
                self._probe_until_back(self._probe), name="civic-redis-probe"
            )

    def is_down(self) -> bool:
        """``True`` from the first failure until a probe succeeds."""
        if self._down_since is None:
            return False
        if self._probe is None and self._clock() - self._down_since >= self._memo_s:
            self._up()
            return False
        return True

    async def aclose(self) -> None:
        """Stop the probe and wait until it has ended. Safe to call twice."""
        self._closed = True
        task, self._task = self._task, None
        if task is not None:
            task.cancel()
            await asyncio.wait({task})

    def _up(self) -> None:
        self._down_since = None
        self._changes += 1

    async def _probe_until_back(self, probe: Callable[[], Awaitable[None]]) -> None:
        await self._sleep(self._memo_s)
        while not await self._answers(probe):
            await self._sleep(self._probe_every_s)
        self._up()
        logger.info("redis is back")

    async def _answers(self, probe: Callable[[], Awaitable[None]]) -> bool:
        """One probe. Any error is "still down": a dead task would refuse reports for ever."""
        try:
            async with asyncio.timeout(self._probe_timeout_s):
                await probe()
        except Exception as exc:
            logger.debug("redis probe failed", extra={"error": type(exc).__name__})
            return False
        return True
