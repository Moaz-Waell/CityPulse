"""Shared "Redis is down" memo of the Civic API (P3-06, architecture.md §18).

The first Redis failure in the category cache or the intake script marks Redis down for
``memo_s`` (5 s). While it is marked down both skip Redis at once: the category cache serves
PostgreSQL or its in-process copy, the intake answers ``503 INTAKE_UNAVAILABLE`` without a
connect attempt. After ``memo_s`` the next call tries Redis again. ``GET /receipts`` does not
use it. One instance per process, wired in ``civic.main``.
"""

from __future__ import annotations

import time
from collections.abc import Callable

REDIS_DOWN_MEMO_S = 5.0


class RedisHealth:
    def __init__(
        self,
        memo_s: float = REDIS_DOWN_MEMO_S,
        *,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._memo_s = memo_s
        self._clock = clock
        self._down_until: float | None = None

    def mark_down(self) -> None:
        """Record a failure: Redis is skipped for the next ``memo_s`` seconds."""
        self._down_until = self._clock() + self._memo_s

    def is_down(self) -> bool:
        """``True`` while a failure seen less than ``memo_s`` ago is remembered."""
        if self._down_until is None:
            return False
        if self._clock() < self._down_until:
            return True
        self._down_until = None
        return False
