"""P7-07: one background probe looks for Redis while it is marked down; requests never do.

Fake clock, fake sleep and fake Redis: no Docker, no real waiting. The live proof is F3 of
``tests/resilience``.
"""

from __future__ import annotations

import asyncio
import gc
import logging
import socket
import time
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
from redis.exceptions import ConnectionError as RedisConnectionError
from redis.exceptions import RedisError

from civic import main
from civic.adapters import redis_connection
from civic.adapters.category_cache import CachedCategoryCatalog
from civic.adapters.intake_publisher import RedisIntakeQueue
from civic.adapters.redis_health import RedisHealth
from civic.config import Settings
from civic.domain.geo import LatLng
from civic.domain.intake import IntakeMessage
from civic.domain.intake_service import IntakeQueueError
from civic.domain.ports import Category, CategoryCatalogUnavailableError

ROADS = Category(id=1, code="ROADS", name="Roads", department_id=1, sla_hours=72, sort_order=1)


class FakeTime:
    """A clock and a ``sleep`` that only move when the test calls :meth:`advance`."""

    def __init__(self) -> None:
        self.now = 100.0
        self._sleepers: list[tuple[float, asyncio.Future[None]]] = []

    def clock(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        wake = asyncio.get_running_loop().create_future()
        self._sleepers.append((self.now + seconds, wake))
        await wake

    async def advance(self, seconds: float) -> None:
        await settle()  # let a new task reach its first sleep
        self.now = round(self.now + seconds, 6)
        for due, wake in list(self._sleepers):
            if due <= self.now and not wake.done():
                wake.set_result(None)
        self._sleepers = [(due, wake) for due, wake in self._sleepers if not wake.done()]
        await settle()


async def settle() -> None:
    for _ in range(10):
        await asyncio.sleep(0)


class FakeRedis:
    """Every command counts; while ``down`` each one fails, otherwise it answers."""

    def __init__(self) -> None:
        self.down = True
        self.commands = 0
        self.pings = 0
        self.running_pings = 0
        self.most_pings_at_once = 0
        self.ping_gate: asyncio.Event | None = None
        self.ping_error: Exception | None = None

    async def ping(self) -> None:
        self.pings += 1
        self.running_pings += 1
        self.most_pings_at_once = max(self.most_pings_at_once, self.running_pings)
        try:
            if self.ping_gate is not None:
                await self.ping_gate.wait()
            if self.ping_error is not None:
                raise self.ping_error
            if self.down:
                raise RedisConnectionError("down")
        finally:
            self.running_pings -= 1

    async def _command(self, answer: Any) -> Any:
        self.commands += 1
        if self.down:
            raise RedisConnectionError("down")
        return answer

    async def eval(self, *_: Any) -> Any:
        return await self._command(["new", str(uuid4())])

    async def get(self, _key: str) -> Any:
        return await self._command(None)

    async def set(self, *_: Any, **__: Any) -> Any:
        return await self._command(True)


class Source:
    def __init__(self) -> None:
        self.fail = False

    async def active(self) -> list[Category]:
        if self.fail:
            raise CategoryCatalogUnavailableError("down")
        return [ROADS]


def _health(time_: FakeTime, redis: FakeRedis, **options: Any) -> RedisHealth:
    return RedisHealth(5.0, clock=time_.clock, probe=redis.ping, sleep=time_.sleep, **options)


async def _enqueue(queue: RedisIntakeQueue) -> Any:
    message = IntakeMessage(
        receipt_id=uuid4(),
        reporter_id=uuid4(),
        category_id=1,
        location=LatLng(lat=30.0444, lng=31.2357),
        landmark_text=None,
        media_keys=(f"uploads/{uuid4()}/{uuid4()}.jpg",),
        upvote_ticket_id=None,
        submitted_at=datetime.now(UTC),
    )
    return await queue.enqueue(
        user_id=uuid4(), idempotency_key=uuid4(), body_hash="h", message=message
    )


# ---------------------------------------------------------------- R4 (a), (b), (c)
async def test_first_failure_stops_intake_and_cache_from_touching_redis() -> None:
    time_, redis = FakeTime(), FakeRedis()
    health = _health(time_, redis)
    queue = RedisIntakeQueue(redis, health=health)  # type: ignore[arg-type]
    catalog = CachedCategoryCatalog(redis, Source(), health=health, clock=time_.clock)  # type: ignore[arg-type]
    try:
        assert await catalog.active() == [ROADS]  # GET fails, PostgreSQL answers
        assert redis.commands == 1
        with pytest.raises(IntakeQueueError):  # same request: no second wait on Redis
            await _enqueue(queue)
        assert await catalog.active() == [ROADS]
        assert redis.commands == 1
        assert redis.pings == 0  # the first probe waits for the end of the memo
    finally:
        await health.aclose()


async def test_memo_end_with_redis_still_down_runs_one_probe_and_no_request() -> None:
    time_, redis = FakeTime(), FakeRedis()
    health = _health(time_, redis)
    queue = RedisIntakeQueue(redis, health=health)  # type: ignore[arg-type]
    source = Source()
    catalog = CachedCategoryCatalog(redis, source, health=health, clock=time_.clock)  # type: ignore[arg-type]
    try:
        assert await catalog.active() == [ROADS]
        redis.ping_gate = asyncio.Event()  # the probe hangs, as on a slow DNS
        await time_.advance(4.9)
        assert redis.pings == 0
        await time_.advance(0.2)
        assert redis.pings == 1
        source.fail = True
        for _ in range(20):
            assert health.is_down()
            with pytest.raises(IntakeQueueError):
                await _enqueue(queue)
            assert await catalog.active() == [ROADS]  # the in-process copy
        await settle()
        assert (redis.commands, redis.pings, redis.most_pings_at_once) == (1, 1, 1)
        redis.ping_gate.set()
        await settle()
        assert health.is_down()  # the probe failed
    finally:
        await health.aclose()


async def test_probe_success_lets_the_next_intake_reach_redis(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger="civic.redis")
    time_, redis = FakeTime(), FakeRedis()
    health = _health(time_, redis)
    queue = RedisIntakeQueue(redis, health=health)  # type: ignore[arg-type]
    with pytest.raises(IntakeQueueError):
        await _enqueue(queue)
    redis.down = False
    with pytest.raises(IntakeQueueError):  # Redis is back, but nobody knows yet
        await _enqueue(queue)
    assert redis.commands == 1
    await time_.advance(5)
    assert not health.is_down()
    await _enqueue(queue)
    assert redis.commands == 2
    await time_.advance(60)
    assert redis.pings == 1  # no probe while Redis is up
    assert [r.getMessage() for r in caplog.records] == ["redis marked down", "redis is back"]
    await health.aclose()


async def test_after_a_failed_probe_the_next_one_runs_one_second_later() -> None:
    time_, redis = FakeTime(), FakeRedis()
    health = _health(time_, redis)
    health.mark_down()
    await time_.advance(5)
    assert (redis.pings, health.is_down()) == (1, True)
    redis.down = False
    await time_.advance(0.9)
    assert (redis.pings, health.is_down()) == (1, True)
    await time_.advance(0.1)
    assert (redis.pings, health.is_down()) == (2, False)
    await health.aclose()


async def test_a_second_outage_starts_a_new_memo_and_a_new_probe() -> None:
    time_, redis = FakeTime(), FakeRedis()
    health = _health(time_, redis)
    health.mark_down()
    redis.down = False
    await time_.advance(5)
    assert not health.is_down()
    health.mark_down(health.attempt())
    assert health.is_down()
    await time_.advance(4.9)
    assert redis.pings == 1
    await time_.advance(0.1)
    assert (redis.pings, health.is_down()) == (2, False)
    await health.aclose()


async def test_an_unexpected_probe_error_is_a_failed_probe() -> None:
    time_, redis = FakeTime(), FakeRedis()
    redis.ping_error = ValueError("not a Redis error")
    health = _health(time_, redis)
    health.mark_down()
    await time_.advance(5)
    assert (redis.pings, health.is_down()) == (1, True)
    redis.ping_error, redis.down = None, False
    await time_.advance(1)
    assert (redis.pings, health.is_down()) == (2, False)
    await health.aclose()


async def test_a_probe_that_never_answers_is_cut_off() -> None:
    time_, redis = FakeTime(), FakeRedis()
    redis.ping_gate = asyncio.Event()
    health = _health(time_, redis, probe_timeout_s=0.02)
    health.mark_down()
    await time_.advance(5)
    assert redis.running_pings == 1
    await asyncio.sleep(0.1)  # real time: the cut-off is an asyncio timeout
    assert (redis.running_pings, health.is_down()) == (0, True)
    redis.ping_gate, redis.down = None, False
    await time_.advance(1)
    assert not health.is_down()
    await health.aclose()


# ---------------------------------------------------------------- R4 (d), R3
async def test_late_failures_do_not_move_the_probe() -> None:
    time_, redis = FakeTime(), FakeRedis()
    health = _health(time_, redis)
    early = health.attempt()  # two requests start while Redis still looks fine
    health.mark_down(early)
    await time_.advance(4)
    health.mark_down(early)  # the second one fails late
    health.mark_down()
    redis.down = False
    await time_.advance(1)
    assert (redis.pings, health.is_down()) == (1, False)  # 5 s after the first failure
    health.mark_down(early)  # even later: Redis is back since
    assert not health.is_down()
    await health.aclose()


async def test_a_slow_intake_from_before_the_outage_cannot_reopen_it() -> None:
    time_, redis = FakeTime(), FakeRedis()
    health = _health(time_, redis)
    gate = asyncio.Event()

    class SlowRedis(FakeRedis):
        async def eval(self, *_: Any) -> Any:
            await gate.wait()
            raise RedisConnectionError("down")

        async def get(self, _key: str) -> Any:
            await gate.wait()
            raise RedisConnectionError("down")

    slow = SlowRedis()
    slow.down = False  # only the two calls that hang on the gate fail
    queue = RedisIntakeQueue(slow, health=health)  # type: ignore[arg-type]
    catalog = CachedCategoryCatalog(slow, Source(), health=health, clock=time_.clock)  # type: ignore[arg-type]
    intake = asyncio.create_task(_enqueue(queue))
    read = asyncio.create_task(catalog.active())
    await settle()
    health.mark_down()  # another request failed first
    redis.down = False
    await time_.advance(5)
    assert not health.is_down()
    gate.set()
    with pytest.raises(IntakeQueueError):  # this request still gets its 503
        await intake
    await read
    assert not health.is_down()
    await health.aclose()


# ---------------------------------------------------------------- R4 (e)
async def _loop_errors_after(action: Any) -> list[dict[str, Any]]:
    loop = asyncio.get_running_loop()
    contexts: list[dict[str, Any]] = []
    previous = loop.get_exception_handler()
    loop.set_exception_handler(lambda _loop, context: contexts.append(context))
    try:
        await action()
        gc.collect()
        await settle()
    finally:
        loop.set_exception_handler(previous)
    return contexts


@pytest.mark.parametrize("probing", [False, True], ids=["waiting", "probing"])
async def test_shutdown_stops_the_probe_without_a_warning(probing: bool) -> None:
    time_, redis = FakeTime(), FakeRedis()
    redis.ping_gate = asyncio.Event()

    async def action() -> None:
        health = _health(time_, redis)
        health.mark_down()
        await time_.advance(5 if probing else 1)
        assert redis.running_pings == int(probing)
        await health.aclose()
        assert redis.running_pings == 0
        health.mark_down()  # a request that fails during shutdown starts no new task
        await health.aclose()  # twice is fine

    before = asyncio.all_tasks()
    assert await _loop_errors_after(action) == []
    assert asyncio.all_tasks() == before


async def test_shutdown_during_a_slow_dns_lookup_leaves_no_unread_future(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Any
) -> None:
    looked_up = asyncio.Event()
    loop = asyncio.get_running_loop()

    def slow_fail(*_: Any) -> Any:  # a stopped compose container
        loop.call_soon_threadsafe(looked_up.set)
        time.sleep(0.3)
        raise socket.gaierror(-2, "Name or service not known")

    monkeypatch.setattr(redis_connection.socket, "getaddrinfo", slow_fail)
    settings = Settings(secrets_dir=str(tmp_path), redis_host="redis")

    async def action() -> None:
        health = RedisHealth(0.0, probe=lambda: main.ping_redis(settings))
        health.mark_down()
        await asyncio.wait_for(looked_up.wait(), 5)
        await health.aclose()
        await asyncio.sleep(0.5)  # the lookup thread fails meanwhile

    assert await _loop_errors_after(action) == []


# ---------------------------------------------------------------- R1 and the wiring
async def test_request_client_has_a_one_second_connect_and_one_retry(tmp_path: Any) -> None:
    client = main.create_redis(Settings(secrets_dir=str(tmp_path)))
    options = client.connection_pool.connection_kwargs
    assert options["socket_connect_timeout"] == 1.0
    assert options["socket_timeout"] == 2.0
    assert options["retry"].get_retries() == 1
    await client.aclose()


async def test_stopped_redis_fails_the_request_client_within_the_bound(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Any
) -> None:
    """The F3 finding: 2 tries x connect timeout + pause. DNS hangs longer than both tries."""

    def hang(*_: Any) -> Any:
        time.sleep(3)
        raise socket.gaierror(-2, "Name or service not known")

    monkeypatch.setattr(redis_connection.socket, "getaddrinfo", hang)
    client = main.create_redis(Settings(secrets_dir=str(tmp_path)))
    health = RedisHealth(5.0)
    queue = RedisIntakeQueue(client, health=health)
    catalog = CachedCategoryCatalog(client, Source(), health=health)
    started = time.perf_counter()
    await catalog.active()
    with pytest.raises(IntakeQueueError):
        await _enqueue(queue)
    assert time.perf_counter() - started < 2.5  # 2 x 1 s + pause; the cache read included
    await client.aclose()


async def test_ping_redis_answers_and_fails(
    redis_server: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Any
) -> None:
    up = Settings(
        secrets_dir=str(tmp_path), redis_host=redis_server.host, redis_port=redis_server.port
    )
    await main.ping_redis(up)
    with pytest.raises(RedisError):  # refused, or a timeout on Windows
        await main.ping_redis(up.model_copy(update={"redis_host": "127.0.0.1", "redis_port": 1}))


async def test_services_share_one_probe_and_stop_it_before_the_client(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Any
) -> None:
    events: list[str] = []

    class Client(FakeRedis):
        async def script_load(self, _script: str) -> str:
            raise RedisConnectionError("down")

        async def aclose(self) -> None:
            events.append("client closed")

    async def probe(_settings: Settings) -> None:
        events.append("probe started")
        try:
            await asyncio.Event().wait()
        finally:
            events.append("probe stopped")

    class Engine:
        def connect(self) -> Any:
            raise OSError("no database in this test")

        async def dispose(self) -> None:
            events.append("engine closed")

    client = Client()
    monkeypatch.setattr(main, "create_redis", lambda _settings: client)
    monkeypatch.setattr(main, "create_async_engine", lambda *_, **__: Engine())
    monkeypatch.setattr(main, "ping_redis", probe)
    (tmp_path / "civic_svc_password").write_text("unused", encoding="utf-8")
    settings = Settings(secrets_dir=str(tmp_path), redis_down_memo_s=0.01)
    services = await main.build_services(settings)
    catalog = services.categories._catalog
    with pytest.raises(CategoryCatalogUnavailableError):
        await catalog.active()
    for _ in range(100):
        if events:
            break
        await asyncio.sleep(0.01)
    assert events == ["probe started"]
    assert client.commands == 1
    assert services.close is not None
    await services.close()
    assert events == ["probe started", "probe stopped", "client closed", "engine closed"]
