"""Active categories: PostgreSQL behind the Redis cache ``civic:categories`` (D5-2).

``SET civic:categories <json> EX 60`` after a miss; never cleared explicitly (an admin change is
visible within 60 s). Redis down → read PostgreSQL and still answer; the warning
``category cache unavailable`` is logged at most once per minute.
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable
from dataclasses import asdict

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from civic.domain.ports import Category, CategoryCatalog

logger = logging.getLogger("civic.categories")

CACHE_KEY = "civic:categories"
CACHE_TTL_S = 60
WARN_EVERY_S = 60.0

ACTIVE_SQL = text(
    """
    SELECT id, code, name, department_id, sla_hours, sort_order
    FROM civic.categories
    WHERE is_active
    ORDER BY sort_order, id
    """
)


class SqlCategoryCatalog:
    """Active categories straight from ``civic.categories``."""

    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def active(self) -> list[Category]:
        async with self._engine.connect() as conn:
            rows = (await conn.execute(ACTIVE_SQL)).all()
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


def _decode(raw: str | bytes) -> list[Category]:
    data = json.loads(raw)
    if not isinstance(data, list):
        raise ValueError("cached categories are not a list")
    return [Category(**item) for item in data]


class CachedCategoryCatalog:
    """:class:`CategoryCatalog` with the 60 s Redis cache in front of ``source``."""

    def __init__(
        self,
        redis: Redis,
        source: CategoryCatalog,
        *,
        ttl_s: int = CACHE_TTL_S,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._redis = redis
        self._source = source
        self._ttl_s = ttl_s
        self._clock = clock
        self._last_warning: float | None = None

    async def active(self) -> list[Category]:
        try:
            raw = await self._redis.get(CACHE_KEY)
        except RedisError:
            self._warn()
            return await self._source.active()
        if raw:
            try:
                return _decode(raw)
            except ValueError, TypeError:
                logger.warning("category cache entry unreadable; reloading")
        categories = await self._source.active()
        payload = json.dumps([asdict(c) for c in categories], ensure_ascii=False)
        try:
            await self._redis.set(CACHE_KEY, payload, ex=self._ttl_s)
        except RedisError:
            self._warn()
        return categories

    def _warn(self) -> None:
        now = self._clock()
        if self._last_warning is None or now - self._last_warning >= WARN_EVERY_S:
            self._last_warning = now
            logger.warning("category cache unavailable")
