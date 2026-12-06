"""R5 (b)-(e) and the retry rules, against real Redis and PostgreSQL with short timings."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import replace
from typing import Any

import pytest
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from citypulse_common.settings import BaseServiceSettings
from citypulse_common.streams import GROUPS, Envelope, dlq, publish
from worker.runtime import Consumer, HandlerContext, Registry, RuntimeConfig, WorkerRuntime
from worker.runtime.dlq import DLQ_RETENTION_S, list_dead, replay, trim_expired
from worker.runtime.pools import create_module_engine

STREAM = "test.runtime"
GROUP = "test-workers"
FAST = RuntimeConfig(
    block_ms=100,
    reclaim_interval_s=0.1,
    min_idle_ms=400,
    heartbeat_interval_s=0.1,
    drain_timeout_s=5,
    error_backoff_s=0.1,
)
Handler = Callable[[Envelope, HandlerContext], Awaitable[None]]
StartWorker = Callable[..., WorkerRuntime]


def message(n: int) -> Envelope:
    return Envelope(type="test.message", producer="civic", data={"n": n})


async def insert(envelope: Envelope, ctx: HandlerContext) -> None:
    """Idempotent handler: the entry id is the key, like ``source_event_id`` in the SAD."""
    async with ctx.engine.begin() as conn:
        await conn.execute(
            text("INSERT INTO test_runtime VALUES (:id, :n) ON CONFLICT DO NOTHING"),
            {"id": ctx.entry_id, "n": envelope.data["n"]},
        )


async def eventually(check: Callable[[], Awaitable[bool]], timeout_s: float = 15) -> None:
    async with asyncio.timeout(timeout_s):
        while not await check():  # noqa: ASYNC110 - polls external state (Redis, PostgreSQL)
            await asyncio.sleep(0.05)


async def pending(redis: Redis) -> int:
    summary: Any = await redis.xpending(STREAM, GROUP)
    return int(summary["pending"])


async def kill(runtime: WorkerRuntime) -> None:
    """Die like a crashed process: no drain, no ACK, no hand-back."""
    tasks: list[asyncio.Task[None]] = []
    for runner in runtime._consumers:
        tasks += [*runner._loops, *(h.task for h in runner._held.values() if h.task)]
        if runner._heartbeat:
            tasks.append(runner._heartbeat)
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)


@pytest.fixture
async def rows(engines: dict[str, AsyncEngine]) -> AsyncIterator[Callable[[], Awaitable[int]]]:
    """Scratch table in schema civic, reachable by civic_svc through the default privileges."""
    admin = engines["admin"]
    async with admin.begin() as conn:
        await conn.execute(text("DROP TABLE IF EXISTS civic.test_runtime"))
        await conn.execute(text("CREATE TABLE civic.test_runtime (id text PRIMARY KEY, n int)"))

    async def count() -> int:
        async with admin.connect() as conn:
            return int(await conn.scalar(text("SELECT count(*) FROM civic.test_runtime")) or 0)

    yield count
    async with admin.begin() as conn:
        await conn.execute(text("DROP TABLE civic.test_runtime"))


@pytest.fixture
async def start_worker(settings: BaseServiceSettings, redis: Redis) -> AsyncIterator[StartWorker]:
    engine = create_module_engine("civic", settings)
    started: list[WorkerRuntime] = []

    def start(
        handler: Handler, *, name: str = "worker-a", config: RuntimeConfig = FAST, **options: Any
    ) -> WorkerRuntime:
        registry = Registry("civic", engine, redis)
        registry.add_consumer(Consumer(STREAM, GROUP, handler, **options))
        runtime = WorkerRuntime(redis, [registry], config=config, consumer_name=name)
        runtime.start()
        started.append(runtime)
        return runtime

    yield start
    for runtime in started:
        await kill(runtime)
    await engine.dispose()


async def test_fifty_messages_give_fifty_rows_and_nothing_pending(
    redis: Redis, start_worker: StartWorker, rows: Callable[[], Awaitable[int]]
) -> None:
    for n in range(25):  # before the group exists: it starts at 0, so these are not lost
        await publish(redis, STREAM, message(n))
    start_worker(insert, concurrency=4)
    for n in range(25, 50):
        await publish(redis, STREAM, message(n))

    async def done() -> bool:
        return await rows() == 50 and await pending(redis) == 0

    await eventually(done)
    assert await redis.xlen(dlq(STREAM)) == 0


async def test_five_failures_end_in_the_dead_letter_stream(
    redis: Redis, start_worker: StartWorker
) -> None:
    attempts: list[str] = []
    dead: list[Envelope] = []

    async def fail(_envelope: Envelope, ctx: HandlerContext) -> None:
        attempts.append(ctx.entry_id)
        raise RuntimeError("phone +201012345678")

    async def on_dead(envelope: Envelope) -> None:
        dead.append(envelope)

    start_worker(fail, on_dead=on_dead)
    entry_id = await publish(redis, STREAM, message(7))

    async def buried() -> bool:
        return bool(dead)

    await eventually(buried)
    await asyncio.sleep(1)  # more than two reclaim rounds: nothing may run again
    assert attempts == [entry_id] * 5
    assert len(dead) == 1
    assert dead[0].data == {"n": 7}
    assert await pending(redis) == 0

    entries: Any = await redis.xrange(dlq(STREAM))
    assert len(entries) == 1
    fields = entries[0][1]
    assert fields["deliveries"] == "5"
    assert fields["error"] == "RuntimeError"  # class only, never the message
    assert fields["source_id"] == entry_id
    assert fields["failed_at"].endswith("Z")
    assert Envelope.from_fields(fields).data == {"n": 7}


async def test_an_entry_of_a_dead_worker_is_reclaimed_and_stored_once(
    redis: Redis, start_worker: StartWorker, rows: Callable[[], Awaitable[int]]
) -> None:
    committed = asyncio.Event()

    async def commit_then_hang(envelope: Envelope, ctx: HandlerContext) -> None:
        await insert(envelope, ctx)
        committed.set()
        await asyncio.Event().wait()

    handled_by_b: list[str] = []

    async def insert_b(envelope: Envelope, ctx: HandlerContext) -> None:
        handled_by_b.append(ctx.entry_id)
        await insert(envelope, ctx)

    worker_a = start_worker(commit_then_hang, name="worker-a")
    entry_id = await publish(redis, STREAM, message(1))
    await asyncio.wait_for(committed.wait(), timeout=10)
    await kill(worker_a)
    assert await pending(redis) == 1

    start_worker(insert_b, name="worker-b")

    async def settled() -> bool:
        return await pending(redis) == 0

    await eventually(settled)
    assert handled_by_b == [entry_id]
    assert await rows() == 1


async def test_graceful_stop_finishes_the_running_handler_and_hands_back_the_rest(
    redis: Redis, start_worker: StartWorker, rows: Callable[[], Awaitable[int]]
) -> None:
    started = asyncio.Event()

    async def slow_insert(envelope: Envelope, ctx: HandlerContext) -> None:
        started.set()
        await asyncio.sleep(0.8)  # longer than min_idle: the heartbeat must outlive the read loop
        await insert(envelope, ctx)

    for n in range(3):
        await publish(redis, STREAM, message(n))
    worker = start_worker(slow_insert)
    await asyncio.wait_for(started.wait(), timeout=10)
    await worker.stop()

    assert await rows() == 1
    left: Any = await redis.xpending_range(STREAM, GROUP, min="-", max="+", count=10)
    # Read but never run: their delivery is undone, so it does not count towards the five.
    assert [entry["times_delivered"] for entry in left] == [0, 0]

    start_worker(insert, name="worker-b")

    async def done() -> bool:
        return await rows() == 3 and await pending(redis) == 0

    await eventually(done)


async def test_stop_cancels_a_handler_that_exceeds_the_drain_time(
    redis: Redis, start_worker: StartWorker
) -> None:
    started = asyncio.Event()

    async def hang(_envelope: Envelope, _ctx: HandlerContext) -> None:
        started.set()
        await asyncio.Event().wait()

    worker = start_worker(hang, config=replace(FAST, drain_timeout_s=0.2))
    await publish(redis, STREAM, message(1))
    await asyncio.wait_for(started.wait(), timeout=10)
    await asyncio.wait_for(worker.stop(), timeout=3)
    assert await pending(redis) == 1  # not ACKed, so another worker will run it


async def test_a_handler_slower_than_the_idle_limit_runs_once(
    redis: Redis, start_worker: StartWorker
) -> None:
    runs: list[str] = []
    finished = asyncio.Event()

    async def slow(_envelope: Envelope, ctx: HandlerContext) -> None:
        runs.append(ctx.entry_id)
        await asyncio.sleep(FAST.min_idle_ms / 1000 * 5)
        finished.set()

    # Two workers: neither its own reclaimer nor a second worker may take the entry.
    start_worker(slow, name="worker-a")
    start_worker(slow, name="worker-b")
    entry_id = await publish(redis, STREAM, message(1))

    async def running() -> bool:
        return bool(runs)

    await eventually(running)
    while not finished.is_set():
        held: Any = await redis.xpending_range(STREAM, GROUP, min="-", max="+", count=10)
        # JUSTID heartbeats must not raise the delivery count (empty only right after the ACK).
        assert [entry["times_delivered"] for entry in held] in ([1], [])
        await asyncio.sleep(0.05)

    async def settled() -> bool:
        return await pending(redis) == 0

    await eventually(settled)
    await asyncio.sleep(1)
    assert runs == [entry_id]
    assert await redis.xlen(dlq(STREAM)) == 0


async def test_malformed_and_unknown_version_entries_do_not_block_the_stream(
    redis: Redis, start_worker: StartWorker, rows: Callable[[], Awaitable[int]]
) -> None:
    dead: list[int] = []

    async def on_dead(envelope: Envelope) -> None:
        dead.append(envelope.v)

    good = message(1).to_fields()
    binary: dict[Any, Any] = {**good, "data": b"\xff\xfe"}
    unknown_version: dict[Any, Any] = {**good, "v": "9"}
    await redis.xadd(STREAM, {"garbage": "1"})
    await redis.xadd(STREAM, binary)
    await redis.xadd(STREAM, unknown_version)
    start_worker(insert, on_dead=on_dead)
    await publish(redis, STREAM, message(2))

    async def done() -> bool:
        return await rows() == 1 and await pending(redis) == 0

    await eventually(done)
    letters = await list_dead(redis, STREAM)
    assert [(d.error, d.deliveries) for d in letters] == [
        ("EnvelopeError", "1"),
        ("EnvelopeError", "1"),
        ("UnsupportedVersionError", "1"),
    ]
    assert dead == [9]  # on_dead only where the envelope parsed
    raw: Any = await redis.xrange(dlq(STREAM))
    assert raw[1][1]["data"].encode("utf-8", "surrogateescape") == b"\xff\xfe"  # byte for byte


async def test_consumer_recovers_when_redis_loses_its_data(
    redis: Redis, start_worker: StartWorker, rows: Callable[[], Awaitable[int]]
) -> None:
    start_worker(insert)
    await publish(redis, STREAM, message(1))

    async def first() -> bool:
        return await rows() == 1

    await eventually(first)
    await redis.flushdb()
    await publish(redis, STREAM, message(2))

    async def second() -> bool:
        return await rows() == 2

    await eventually(second)


async def test_replay_and_seven_day_trim(redis: Redis) -> None:
    stream = next(iter(GROUPS))
    dead: dict[Any, Any] = {
        **message(3).to_fields(),
        "failed_at": "x",
        "error": "E",
        "deliveries": "5",
        "source_id": "1-0",
    }
    old_ms = 1_000
    await redis.xadd(dlq(stream), dead, id=f"{old_ms}-0")
    recent_id = await redis.xadd(dlq(stream), dead)

    assert await trim_expired(redis, GROUPS) == 1
    letters = await list_dead(redis, stream)
    assert [d.id for d in letters] == [recent_id]
    assert await trim_expired(redis, GROUPS, now=old_ms / 1000 + DLQ_RETENTION_S) == 0

    new_id = await replay(redis, stream, letters[0].id)
    assert new_id is not None
    back: Any = await redis.xrange(stream)
    envelope = Envelope.from_fields(back[0][1])
    assert envelope.data == {"n": 3}
    assert envelope.extra == {}  # the dead-letter fields are gone
    assert await redis.xlen(dlq(stream)) == 0
    assert await replay(redis, stream, letters[0].id) is None
