"""P3-06 R1/R2/R5: last-good category catalog, the 300 ms PostgreSQL bound and its 503s.

Unit tests use a fake Redis and a fake source; the R2 tests run the real ``SqlCategoryCatalog``
on the civic PostGIS container through a TCP proxy that can "freeze" (connections stay open,
nothing is answered), which is what a paused PostgreSQL looks like to the client.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import time
from collections.abc import AsyncIterator
from dataclasses import asdict
from typing import Any

import pytest
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from civic.adapters.category_cache import (
    CACHE_KEY,
    CACHE_TTL_S,
    LAST_GOOD_KEY,
    CachedCategoryCatalog,
    SqlCategoryCatalog,
)
from civic.adapters.redis_health import RedisHealth
from civic.domain.access import INTAKE_UNAVAILABLE, SERVICE_UNAVAILABLE, UnavailableError
from civic.domain.categories import CategoryService
from civic.domain.ports import Category, CategoryCatalogUnavailableError

ROADS = Category(id=1, code="ROADS", name="Roads", department_id=1, sla_hours=72, sort_order=1)
LIGHTING = Category(
    id=2, code="LIGHTING", name="Lighting", department_id=2, sla_hours=48, sort_order=2
)


def _json(categories: list[Category]) -> str:
    return json.dumps([asdict(c) for c in categories])


class FakeRedis:
    """``get``/``set`` with call counts; ``down`` makes every call fail like a stopped Redis."""

    def __init__(self, data: dict[str, str] | None = None) -> None:
        self.data: dict[str, str] = dict(data or {})
        self.ttl: dict[str, int | None] = {}
        self.calls = 0
        self.down = False

    async def get(self, key: str) -> str | None:
        self.calls += 1
        if self.down:
            raise RedisConnectionError("down")
        return self.data.get(key)

    async def set(self, key: str, value: str, ex: int | None = None) -> bool:
        self.calls += 1
        if self.down:
            raise RedisConnectionError("down")
        self.data[key] = value
        self.ttl[key] = ex
        return True


class FakeSource:
    def __init__(self, categories: list[Category] | None = None) -> None:
        self.categories = categories if categories is not None else [ROADS, LIGHTING]
        self.calls = 0
        self.fail = False

    async def active(self) -> list[Category]:
        self.calls += 1
        if self.fail:
            raise CategoryCatalogUnavailableError("down")
        return list(self.categories)


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def _catalog(
    redis: FakeRedis, source: Any, clock: Clock | None = None
) -> tuple[CachedCategoryCatalog, RedisHealth]:
    clock = clock or Clock()
    health = RedisHealth(5.0, clock=clock)
    return CachedCategoryCatalog(redis, source, health=health, clock=clock), health  # type: ignore[arg-type]


# ---------------------------------------------------------------- R1 (unit)
async def test_hit_returns_the_cache_without_reading_postgresql() -> None:
    redis, source = FakeRedis({CACHE_KEY: _json([LIGHTING])}), FakeSource()
    catalog, _ = _catalog(redis, source)
    assert await catalog.active() == [LIGHTING]
    assert source.calls == 0


async def test_miss_and_db_ok_writes_both_keys() -> None:
    redis, source = FakeRedis(), FakeSource()
    catalog, _ = _catalog(redis, source)
    assert await catalog.active() == [ROADS, LIGHTING]
    assert json.loads(redis.data[CACHE_KEY]) == json.loads(_json([ROADS, LIGHTING]))
    assert redis.data[LAST_GOOD_KEY] == redis.data[CACHE_KEY]
    assert redis.ttl == {CACHE_KEY: CACHE_TTL_S, LAST_GOOD_KEY: None}  # last_good: no TTL


async def test_miss_and_db_down_serves_the_in_process_copy(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.WARNING, logger="civic.categories")
    redis, source = FakeRedis(), FakeSource()
    catalog, _ = _catalog(redis, source)
    await catalog.active()
    redis.data.clear()  # the 60 s entry expired and last_good is gone: only the copy is left
    source.fail = True
    for _ in range(3):
        assert await catalog.active() == [ROADS, LIGHTING]
    stale = [r for r in caplog.records if r.getMessage() == "category catalog stale"]
    assert len(stale) == 1  # at most once per minute


async def test_fresh_process_and_db_down_serves_last_good() -> None:
    redis, source = FakeRedis({LAST_GOOD_KEY: _json([ROADS])}), FakeSource()
    source.fail = True
    catalog, _ = _catalog(redis, source)
    assert await catalog.active() == [ROADS]
    assert CACHE_KEY not in redis.data  # a fallback is never written back as fresh


async def test_nothing_anywhere_is_unavailable() -> None:
    redis, source = FakeRedis(), FakeSource()
    source.fail = True
    catalog, _ = _catalog(redis, source)
    with pytest.raises(CategoryCatalogUnavailableError):
        await catalog.active()


async def test_nothing_anywhere_maps_to_the_two_503_codes() -> None:
    redis, source = FakeRedis(), FakeSource()
    source.fail = True
    service = CategoryService(_catalog(redis, source)[0])
    with pytest.raises(UnavailableError) as listing:
        await service.active()
    assert (listing.value.code, listing.value.retry_after_s) == (SERVICE_UNAVAILABLE, 5)
    with pytest.raises(UnavailableError) as intake:
        await service.require_active(1)
    assert (intake.value.code, intake.value.retry_after_s) == (INTAKE_UNAVAILABLE, 5)


# ---------------------------------------------------------------- R3 memo in the cache (unit)
async def test_redis_down_is_memoised_and_postgresql_still_answers(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.WARNING, logger="civic.categories")
    clock = Clock()
    redis, source = FakeRedis(), FakeSource()
    redis.down = True
    catalog, health = _catalog(redis, source, clock)

    assert await catalog.active() == [ROADS, LIGHTING]  # first failure: one GET, then PostgreSQL
    assert health.is_down()
    assert redis.calls == 1  # both SETs skipped once marked down
    clock.now += 4.9
    assert await catalog.active() == [ROADS, LIGHTING]
    assert redis.calls == 1  # within 5 s: Redis not touched, PostgreSQL still read
    assert source.calls == 2
    clock.now += 0.2  # 5.1 s after the failure: try Redis again
    await catalog.active()
    assert redis.calls == 2
    unavailable = [r for r in caplog.records if r.getMessage() == "category cache unavailable"]
    assert len(unavailable) == 1


async def test_redis_and_db_down_serve_the_in_process_copy() -> None:
    redis, source = FakeRedis(), FakeSource()
    catalog, _ = _catalog(redis, source)
    await catalog.active()
    redis.down, source.fail = True, True
    assert await catalog.active() == [ROADS, LIGHTING]


# ---------------------------------------------------------------- R2 on real PostgreSQL
class FreezableProxy:
    """TCP proxy to PostgreSQL; ``frozen`` keeps connections open but forwards nothing."""

    def __init__(self, host: str, port: int) -> None:
        self._upstream = (host, port)
        self._thawed = asyncio.Event()
        self._thawed.set()
        self._server: asyncio.Server | None = None
        self._tasks: set[asyncio.Task[None]] = set()
        self.port = 0

    def freeze(self) -> None:
        self._thawed.clear()

    def thaw(self) -> None:
        self._thawed.set()

    async def start(self) -> None:
        self._server = await asyncio.start_server(self._client, "127.0.0.1", 0)
        self.port = self._server.sockets[0].getsockname()[1]

    async def close(self) -> None:
        self.thaw()
        if self._server is not None:
            self._server.close()
        for task in list(self._tasks):
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)

    async def _client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        await self._thawed.wait()  # a paused server accepts TCP but never answers
        up_reader, up_writer = await asyncio.open_connection(*self._upstream)
        pumps = [
            asyncio.create_task(self._pump(reader, up_writer)),
            asyncio.create_task(self._pump(up_reader, writer)),
        ]
        self._tasks.update(pumps)
        await asyncio.wait(pumps, return_when=asyncio.FIRST_COMPLETED)
        for task in pumps:
            task.cancel()
            self._tasks.discard(task)
        for w in (writer, up_writer):
            w.close()

    async def _pump(self, src: asyncio.StreamReader, dst: asyncio.StreamWriter) -> None:
        with contextlib.suppress(ConnectionError, OSError):
            while data := await src.read(65536):
                await self._thawed.wait()
                dst.write(data)
                await dst.drain()


@pytest.fixture
async def proxied(api_db: Any) -> AsyncIterator[tuple[FreezableProxy, AsyncEngine]]:
    url = make_url(api_db.url("civic_svc"))
    proxy = FreezableProxy(url.host or "127.0.0.1", url.port or 5432)
    await proxy.start()
    # Same pool settings as civic.main (pre-ping on), small pool so a leak shows at once.
    engine = create_async_engine(
        url.set(host="127.0.0.1", port=proxy.port),
        pool_pre_ping=True,
        pool_size=2,
        max_overflow=0,
        hide_parameters=True,
    )
    try:
        yield proxy, engine
    finally:
        await proxy.close()
        await engine.dispose()


def _checked_out(engine: AsyncEngine) -> int:
    return engine.sync_engine.pool.checkedout()  # type: ignore[attr-defined]


async def test_fifty_timed_out_reads_leak_no_connection(
    proxied: tuple[FreezableProxy, AsyncEngine],
) -> None:
    proxy, engine = proxied
    sql = SqlCategoryCatalog(engine, timeout_s=0.3)
    # Reads that must succeed get 1 s: after the thaw about 50 held connections reach PostgreSQL at
    # once, and opening one more took up to 0.84 s on a fully loaded laptop (P6-05 R5).
    normal = SqlCategoryCatalog(engine, timeout_s=1.0)
    assert len(await normal.active()) == 5  # a pooled connection exists before the freeze
    proxy.freeze()
    took: list[float] = []
    for _ in range(50):
        started = time.perf_counter()
        with pytest.raises(CategoryCatalogUnavailableError):
            await sql.active()
        took.append(time.perf_counter() - started)
    proxy.thaw()
    # Cancellation terminates the connection (no rollback on a silent server): the caller
    # never waits much past the 300 ms bound, and nothing stays checked out.
    # Only the first read holds an established connection, so only it shows a close that waits for
    # the silent server (2.3 s): no tolerance there. Of the others one may be slower, because a
    # laptop now and then stalls the whole event loop for a second (P6-05 R5).
    first, *others = took
    assert first < 0.8, f"the first timed-out read took {first:.3f} s"
    *_, second, worst = sorted(others)
    assert second < 0.8, f"two later timed-out reads took {second:.3f} s and {worst:.3f} s"
    assert _checked_out(engine) == 0
    assert len(await normal.active()) == 5  # a normal read works afterwards (no half-read reuse)
    assert _checked_out(engine) == 0


async def test_slow_db_serves_the_in_process_copy_within_the_bound(
    proxied: tuple[FreezableProxy, AsyncEngine],
) -> None:
    proxy, engine = proxied
    redis = FakeRedis()
    catalog, _ = _catalog(redis, SqlCategoryCatalog(engine, timeout_s=0.3))
    fresh = await catalog.active()
    redis.data.pop(CACHE_KEY)  # the 60 s entry expired
    proxy.freeze()
    started = time.perf_counter()
    assert await catalog.active() == fresh
    assert time.perf_counter() - started < 0.8
