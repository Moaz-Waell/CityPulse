"""Active categories: PostgreSQL behind the Redis cache ``civic:categories`` (D5-2, P3-06).

Order of reads in :meth:`CachedCategoryCatalog.active` (architecture.md §18, "no request waits
on the DB", SAD Table 3.8):

1. Redis ``civic:categories`` hit → that list.
2. Miss → PostgreSQL, bounded by ``CATEGORY_DB_TIMEOUT_S`` (0.3 s). On success:
   ``SET civic:categories <json> EX 60``, ``SET civic:categories:last_good <json>`` (no TTL) and
   an in-process copy.
3. PostgreSQL slow or down → the in-process copy, else ``civic:categories:last_good``; the
   warning ``category catalog stale`` is logged at most once per minute.
4. Nothing anywhere → :class:`CategoryCatalogUnavailableError` (the API answers ``503``).

Never cleared explicitly (an admin change is visible within 60 s). Any Redis error marks the
shared :class:`RedisHealth` memo down: Redis calls are skipped until it is back and the warning
``category cache unavailable`` is logged at most once per minute; PostgreSQL and the in-process
copy still answer. The worker re-checks ``CATEGORY_INACTIVE``, so a stale list is acceptable.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import Callable
from dataclasses import asdict
from typing import Any

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine

from civic.adapters.redis_health import RedisHealth
from civic.domain.ports import Category, CategoryCatalog, CategoryCatalogUnavailableError

logger = logging.getLogger("civic.categories")

CACHE_KEY = "civic:categories"
LAST_GOOD_KEY = "civic:categories:last_good"
CACHE_TTL_S = 60
WARN_EVERY_S = 60.0
CATEGORY_DB_TIMEOUT_S = 0.3
#: After the timeout: re-cancel the read every ``_RECANCEL_EVERY_S`` for at most ``STOP_GRACE_S``.
STOP_GRACE_S = 0.5
_RECANCEL_EVERY_S = 0.02

ACTIVE_SQL = text(
    """
    SELECT c.id, c.code, c.name, c.department_id, c.sla_hours, c.sort_order
    FROM civic.categories AS c
    JOIN civic.departments AS d ON d.id = c.department_id
    WHERE c.is_active AND d.is_active
    ORDER BY c.sort_order, c.id
    """
)


class SqlCategoryCatalog:
    """Active categories straight from ``civic.categories``, bounded by ``timeout_s``.

    The whole read (pool checkout, pre-ping, query, return to the pool) runs as its own task.
    When it is not done after ``timeout_s`` it is cancelled: SQLAlchemy then invalidates the
    connection (never reused mid-query) and tries a *graceful* close, shielded, for up to 2 s
    (``AsyncAdapt_terminate``), which a paused PostgreSQL never answers. A second cancel turns
    that into an immediate force close, so the read is re-cancelled every 20 ms until it ends
    (at most ``STOP_GRACE_S``). Timeout or database error →
    :class:`CategoryCatalogUnavailableError`.
    """

    def __init__(self, engine: AsyncEngine, *, timeout_s: float = CATEGORY_DB_TIMEOUT_S) -> None:
        self._engine = engine
        self._timeout_s = timeout_s
        self._stragglers: set[asyncio.Task[Any]] = set()

    async def active(self) -> list[Category]:
        task = asyncio.create_task(self._read(), name="civic-category-read")
        try:
            done, _ = await asyncio.wait({task}, timeout=self._timeout_s)
        except asyncio.CancelledError:  # the request itself was cancelled
            self._abandon(task)
            raise
        if not done:
            await self._stop(task)
            raise CategoryCatalogUnavailableError("category read timed out")
        try:
            rows = task.result()
        except (SQLAlchemyError, OSError) as exc:
            raise CategoryCatalogUnavailableError(type(exc).__name__) from None
        return [
            Category(
                id=r.id,
                code=r.code,
                name=r.name,
                department_id=r.department_id,
                sla_hours=r.sla_hours,
                sort_order=r.sort_order,
            )
            for r in rows
        ]

    async def _read(self) -> list[Any]:
        async with self._engine.connect() as conn:
            return list((await conn.execute(ACTIVE_SQL)).all())

    async def _stop(self, task: asyncio.Task[Any]) -> None:
        deadline = time.monotonic() + STOP_GRACE_S
        while not task.done() and time.monotonic() < deadline:
            task.cancel()
            await asyncio.wait({task}, timeout=_RECANCEL_EVERY_S)
        if task.done():
            _retrieve(task)
        else:
            self._abandon(task)

    def _abandon(self, task: asyncio.Task[Any]) -> None:
        """Let ``task`` finish in the background; keep a reference and read its outcome."""
        task.cancel()
        self._stragglers.add(task)
        task.add_done_callback(self._forget)

    def _forget(self, task: asyncio.Task[Any]) -> None:
        self._stragglers.discard(task)
        _retrieve(task)


def _retrieve(task: asyncio.Task[Any]) -> None:
    """Read the outcome so asyncio never logs "exception was never retrieved"."""
    if not task.cancelled():
        task.exception()


def _decode(raw: str | bytes) -> list[Category]:
    data = json.loads(raw)
    if not isinstance(data, list):
        raise ValueError("cached categories are not a list")
    return [Category(**item) for item in data]


def _encode(categories: list[Category]) -> str:
    return json.dumps([asdict(c) for c in categories], ensure_ascii=False)


class _RateLimitedWarning:
    """One warning line at most every ``WARN_EVERY_S`` seconds."""

    def __init__(self, message: str, clock: Callable[[], float]) -> None:
        self._message = message
        self._clock = clock
        self._last: float | None = None

    def __call__(self) -> None:
        now = self._clock()
        if self._last is None or now - self._last >= WARN_EVERY_S:
            self._last = now
            logger.warning(self._message)


class CachedCategoryCatalog:
    """:class:`CategoryCatalog` with the 60 s Redis cache and the last-good fallback (P3-06)."""

    def __init__(
        self,
        redis: Redis,
        source: CategoryCatalog,
        *,
        health: RedisHealth | None = None,
        ttl_s: int = CACHE_TTL_S,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._redis = redis
        self._source = source
        self._health = health or RedisHealth(clock=clock)
        self._ttl_s = ttl_s
        self._copy: list[Category] | None = None
        self._warn_cache = _RateLimitedWarning("category cache unavailable", clock)
        self._warn_stale = _RateLimitedWarning("category catalog stale", clock)

    async def active(self) -> list[Category]:
        cached = await self._redis_read(CACHE_KEY)
        if cached is not None:
            self._copy = cached
            return cached
        try:
            categories = await self._source.active()
        except CategoryCatalogUnavailableError:
            return await self._fallback()
        self._copy = categories
        payload = _encode(categories)
        await self._redis_write(CACHE_KEY, payload, ex=self._ttl_s)
        await self._redis_write(LAST_GOOD_KEY, payload, ex=None)
        return categories

    async def _fallback(self) -> list[Category]:
        if self._copy is not None:
            self._warn_stale()
            return self._copy
        last_good = await self._redis_read(LAST_GOOD_KEY)
        if last_good is not None:
            self._copy = last_good
            self._warn_stale()
            return last_good
        raise CategoryCatalogUnavailableError("no last-good category list")

    async def _redis_read(self, key: str) -> list[Category] | None:
        if self._health.is_down():
            return None
        attempt = self._health.attempt()
        try:
            raw = await self._redis.get(key)
        except RedisError:
            self._redis_failed(attempt)
            return None
        if not raw:
            return None
        try:
            return _decode(raw)
        except ValueError, TypeError:
            logger.warning("category cache entry unreadable; reloading")
            return None

    async def _redis_write(self, key: str, payload: str, *, ex: int | None) -> None:
        if self._health.is_down():
            return
        attempt = self._health.attempt()
        try:
            await self._redis.set(key, payload, ex=ex)
        except RedisError:
            self._redis_failed(attempt)

    def _redis_failed(self, attempt: int) -> None:
        self._health.mark_down(attempt)
        self._warn_cache()
