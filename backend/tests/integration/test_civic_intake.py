"""P3-02 R9: ``civic.intake`` across Redis → worker → PostgreSQL (testcontainers PostGIS + Redis,
MinIO only for the missing-photo case).

The worker writes as ``civic_svc`` (its production login, production grants from
``infra/postgres/init``); setup and assertions use the admin login. Points are built with
PostGIS ``ST_Project`` (geodesic), never with degree arithmetic. Photos are checked by a fake
inspector except in (d). Cases cover: (a) API Lua path → stream → consumer → ticket + receipt;
(b) merge 10 m away; (c) other category; (d) object missing in MinIO; (e) 5 failed deliveries →
DLQ + ``INTAKE_FAILED``; (f) 10 concurrent reports ≤ 10 m → 1 ticket, 9 upvotes; (g) redelivery
of a committed entry; plus the reporter merging into their own ticket.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from citypulse_common.streams import CIVIC_INTAKE, GROUPS, NOTIFY_OUTBOUND, Envelope, dlq
from civic.adapters.intake_publisher import RedisIntakeQueue
from civic.adapters.intake_repository import SqlIntakeRepository
from civic.adapters.media_inspector import S3MediaInspector, StorageError
from civic.adapters.notify_publisher import RedisCivicNotifier
from civic.adapters.receipt_store import RedisReceiptStore, receipt_key
from civic.domain.geo import LatLng
from civic.domain.intake import MESSAGE_TYPE, IntakeMessage
from civic.domain.media import new_media_key
from civic.domain.receipts import INTAKE_FAILED, MEDIA_MISSING, ReceiptStatus
from worker.civic.intake import (
    IntakeDeps,
    IntakeOutcome,
    build_intake_consumer,
    handle_intake,
    mark_dead,
)
from worker.runtime import HandlerContext, Registry, RuntimeConfig, WorkerRuntime

TAHRIR = LatLng(30.0444, 31.2357)
FAST = RuntimeConfig(
    block_ms=100,
    reclaim_interval_s=0.1,
    min_idle_ms=400,
    heartbeat_interval_s=0.1,
    drain_timeout_s=5,
    error_backoff_s=0.1,
)


# ---------------------------------------------------------------- fixtures
@dataclass(frozen=True)
class Civic:
    admin: AsyncEngine
    worker: AsyncEngine  # civic_svc
    pothole: int
    light: int
    zone_id: int


@pytest.fixture
async def civic(migrations: Any, engines: dict[str, AsyncEngine]) -> AsyncIterator[Civic]:
    admin = engines["admin"]
    async with admin.begin() as conn:
        await conn.execute(text("TRUNCATE civic.tickets CASCADE"))
        await conn.execute(
            text(
                "INSERT INTO civic.departments (code, name) VALUES ('ROADS_P302', 'Roads') "
                "ON CONFLICT (code) DO NOTHING"
            )
        )
        dept = (
            await conn.execute(text("SELECT id FROM civic.departments WHERE code = 'ROADS_P302'"))
        ).scalar_one()
        ids = {}
        for code, order in (("POTHOLE_P302", 1), ("LIGHT_P302", 2)):
            await conn.execute(
                text(
                    "INSERT INTO civic.categories (department_id, code, name, sla_hours, "
                    "sort_order) VALUES (:d, :c, :c, 48, :o) ON CONFLICT (code) DO NOTHING"
                ),
                {"d": dept, "c": code, "o": order},
            )
            ids[code] = (
                await conn.execute(
                    text("SELECT id FROM civic.categories WHERE code = :c"), {"c": code}
                )
            ).scalar_one()
        await conn.execute(text("DELETE FROM civic.zones WHERE name = 'Tahrir P3-02'"))
        zone_id = (
            await conn.execute(
                text(
                    "INSERT INTO civic.zones (name, boundary) VALUES ('Tahrir P3-02', "
                    "ST_Buffer(ST_SetSRID(ST_MakePoint(:lng, :lat), 4326)::geography, 2000)) "
                    "RETURNING id"
                ),
                {"lat": TAHRIR.lat, "lng": TAHRIR.lng},
            )
        ).scalar_one()
    yield Civic(admin, engines["civic_svc"], ids["POTHOLE_P302"], ids["LIGHT_P302"], zone_id)
    # The server is shared by the session: leave civic.tickets empty and no test zone behind.
    async with admin.begin() as conn:
        await conn.execute(text("TRUNCATE civic.tickets CASCADE"))
        await conn.execute(text("DELETE FROM civic.zones WHERE id = :id"), {"id": zone_id})


class Ready:
    async def all_ready(self, keys: Sequence[str]) -> bool:
        return True


class StorageDown:
    async def all_ready(self, keys: Sequence[str]) -> bool:
        raise StorageError("InternalError")


def deps_for(redis: Redis, media: Any = None) -> IntakeDeps:
    return IntakeDeps(
        receipts=RedisReceiptStore(redis),
        media=media or Ready(),
        notifier=RedisCivicNotifier(redis),
    )


# ---------------------------------------------------------------- helpers
async def project(admin: AsyncEngine, origin: LatLng, metres: float, azimuth_deg: float) -> LatLng:
    """The point ``metres`` from ``origin`` on bearing ``azimuth_deg`` (geodesic, PostGIS)."""
    async with admin.connect() as conn:
        row = (
            await conn.execute(
                text(
                    "SELECT ST_Y(p::geometry) AS lat, ST_X(p::geometry) AS lng FROM (SELECT "
                    "ST_Project(ST_SetSRID(ST_MakePoint(:lng, :lat), 4326)::geography, "
                    "CAST(:m AS float8), radians(CAST(:az AS float8))) AS p) s"
                ),
                {"lat": origin.lat, "lng": origin.lng, "m": metres, "az": azimuth_deg},
            )
        ).one()
    return LatLng(float(row.lat), float(row.lng))


def report(user: UUID, category_id: int, at: LatLng = TAHRIR, *, photos: int = 1) -> IntakeMessage:
    return IntakeMessage(
        receipt_id=uuid4(),
        reporter_id=user,
        category_id=category_id,
        location=at,
        landmark_text=None,
        media_keys=tuple(new_media_key(user, uuid4()) for _ in range(photos)),
        upvote_ticket_id=None,
        submitted_at=datetime.now(UTC),
    )


def envelope(message: IntakeMessage) -> Envelope:
    return Envelope(type=MESSAGE_TYPE, producer="civic", data=message.to_data())


async def queue(redis: Redis, message: IntakeMessage) -> None:
    """The P3-01 API path: idempotency claim + QUEUED receipt + XADD in one Lua script."""
    result = await RedisIntakeQueue(redis).enqueue(
        user_id=message.reporter_id,
        idempotency_key=uuid4(),
        body_hash="0" * 64,
        message=message,
    )
    assert result.receipt_id == message.receipt_id


async def handle(civic: Civic, redis: Redis, message: IntakeMessage, **kw: Any) -> IntakeOutcome:
    ctx = HandlerContext(civic.worker, redis, logging.getLogger("worker.civic"), "0-1")
    return await handle_intake(envelope(message), ctx, deps_for(redis, **kw))


async def rows(admin: AsyncEngine) -> dict[str, int]:
    async with admin.connect() as conn:
        out = {}
        for table in ("tickets", "ticket_subscribers", "ticket_status_history", "ticket_media"):
            out[table] = (
                await conn.execute(text(f"SELECT count(*) FROM civic.{table}"))  # noqa: S608
            ).scalar_one()
    return out


async def ticket(admin: AsyncEngine, ticket_id: UUID) -> Any:
    async with admin.connect() as conn:
        return (
            await conn.execute(
                text(
                    "SELECT id, intake_receipt_id, reporter_id, category_id, zone_id, "
                    "status::text AS status, upvote_count FROM civic.tickets WHERE id = :id"
                ),
                {"id": ticket_id},
            )
        ).one()


async def eventually(check: Callable[[], Awaitable[bool]], timeout_s: float = 30) -> None:
    async with asyncio.timeout(timeout_s):
        while not await check():  # noqa: ASYNC110 - polls external state
            await asyncio.sleep(0.05)


@pytest.fixture
async def run_consumer(
    redis: Redis,
) -> AsyncIterator[Callable[[Any, Redis, int], Awaitable[None]]]:
    runtimes: list[WorkerRuntime] = []

    async def start(engine: Any, client: Redis, concurrency: int, media: Any = None) -> None:
        consumer = build_intake_consumer(deps_for(client, media), concurrency=concurrency)
        registry = Registry("civic", engine, client, consumers=[consumer])
        runtime = WorkerRuntime(client, [registry], config=FAST, consumer_name="test-civic")
        runtime.start()
        runtimes.append(runtime)

    yield start  # type: ignore[misc]
    for runtime in runtimes:
        await runtime.stop()


async def receipt_status(redis: Redis, receipt_id: UUID) -> ReceiptStatus | None:
    found = await RedisReceiptStore(redis).get(receipt_id)
    return None if found is None else found.status


# ---------------------------------------------------------------- (a) API → stream → worker
async def test_a_queued_report_becomes_a_ticket(
    civic: Civic, redis: Redis, run_consumer: Any
) -> None:
    sara = uuid4()
    msg = report(sara, civic.pothole)
    await queue(redis, msg)
    assert await receipt_status(redis, msg.receipt_id) is ReceiptStatus.QUEUED

    await run_consumer(civic.worker, redis, 4)
    await eventually(
        lambda: _is(redis, msg.receipt_id, ReceiptStatus.ACCEPTED)  # type: ignore[arg-type]
    )

    receipt = await RedisReceiptStore(redis).get(msg.receipt_id)
    assert receipt is not None
    assert receipt.ticket_id is not None
    row = await ticket(civic.admin, receipt.ticket_id)
    assert (row.intake_receipt_id, row.reporter_id, row.category_id) == (
        msg.receipt_id, sara, civic.pothole,
    )  # fmt: skip
    assert (row.status, row.upvote_count, row.zone_id) == ("SUBMITTED", 0, civic.zone_id)
    async with civic.admin.connect() as conn:
        sub = (
            await conn.execute(text("SELECT user_id, source::text FROM civic.ticket_subscribers"))
        ).one()
        hist = (
            await conn.execute(
                text(
                    "SELECT from_status::text, to_status::text, actor_id, actor_role "
                    "FROM civic.ticket_status_history"
                )
            )
        ).one()
        media = (
            await conn.execute(
                text("SELECT storage_key, media_type::text, uploaded_by FROM civic.ticket_media")
            )
        ).one()
    assert tuple(sub) == (sara, "REPORTER")
    assert tuple(hist) == (None, "SUBMITTED", sara, "CITIZEN")
    assert tuple(media) == (msg.media_keys[0], "INITIAL", sara)

    pushes: Any = await redis.xrange(NOTIFY_OUTBOUND)
    assert len(pushes) == 1
    push = Envelope.from_fields(pushes[0][1])
    assert (push.type, push.producer) == ("notify.push", "civic")
    assert push.data["template"] == "REPORT_ACCEPTED"
    assert push.data["dedupe_key"] == str(msg.receipt_id)
    assert push.data["deep_link"] == f"citypulse://tickets/{receipt.ticket_id}"
    summary: Any = await redis.xpending(CIVIC_INTAKE, GROUPS[CIVIC_INTAKE])
    assert summary["pending"] == 0


async def _is(redis: Redis, receipt_id: UUID, status: ReceiptStatus) -> bool:
    return await receipt_status(redis, receipt_id) is status


# ---------------------------------------------------------------- (b) (c) merge / new
async def test_b_second_report_10m_away_merges(civic: Civic, redis: Redis) -> None:
    first = await handle(civic, redis, report(uuid4(), civic.pothole))
    near = await project(civic.admin, TAHRIR, 10, 45)
    omar = uuid4()
    msg = report(omar, civic.pothole, near, photos=2)
    out = await handle(civic, redis, msg)

    assert out == IntakeOutcome.merged(first.ticket_id)  # type: ignore[arg-type]
    row = await ticket(civic.admin, first.ticket_id)  # type: ignore[arg-type]
    assert row.upvote_count == 1
    async with civic.admin.connect() as conn:
        linked = (
            await conn.execute(
                text(
                    "SELECT count(*) FROM civic.ticket_media WHERE ticket_id = :t "
                    "AND uploaded_by = :u AND media_type = 'INITIAL'"
                ),
                {"t": first.ticket_id, "u": omar},
            )
        ).scalar_one()
    assert linked == 2
    assert await receipt_status(redis, msg.receipt_id) is ReceiptStatus.MERGED
    assert (await rows(civic.admin))["tickets"] == 1


async def test_b_reporter_merging_into_own_ticket_keeps_upvote_count(
    civic: Civic, redis: Redis
) -> None:
    sara = uuid4()
    first = await handle(civic, redis, report(sara, civic.pothole))
    near = await project(civic.admin, TAHRIR, 10, 180)
    out = await handle(civic, redis, report(sara, civic.pothole, near))
    assert out.status is ReceiptStatus.MERGED
    assert out.ticket_id == first.ticket_id
    row = await ticket(civic.admin, first.ticket_id)  # type: ignore[arg-type]
    assert row.upvote_count == 0
    counts = await rows(civic.admin)
    assert (counts["ticket_subscribers"], counts["ticket_media"]) == (1, 2)


async def test_c_other_category_10m_away_opens_new_ticket(civic: Civic, redis: Redis) -> None:
    first = await handle(civic, redis, report(uuid4(), civic.pothole))
    near = await project(civic.admin, TAHRIR, 10, 90)
    out = await handle(civic, redis, report(uuid4(), civic.light, near))
    assert out.status is ReceiptStatus.ACCEPTED
    assert out.ticket_id != first.ticket_id
    assert (await rows(civic.admin))["tickets"] == 2


async def test_upvote_of_open_ticket_merges(civic: Civic, redis: Redis) -> None:
    first = await handle(civic, redis, report(uuid4(), civic.pothole))
    upvote = IntakeMessage(
        receipt_id=uuid4(),
        reporter_id=uuid4(),
        category_id=None,
        location=await project(civic.admin, TAHRIR, 300, 0),  # an upvote may come from afar
        landmark_text=None,
        media_keys=(),
        upvote_ticket_id=first.ticket_id,
        submitted_at=datetime.now(UTC),
    )
    assert await handle(civic, redis, upvote) == IntakeOutcome.merged(first.ticket_id)  # type: ignore[arg-type]
    assert (await ticket(civic.admin, first.ticket_id)).upvote_count == 1  # type: ignore[arg-type]


# ---------------------------------------------------------------- (d) MinIO
async def test_d_never_uploaded_photo_fails_media_missing(
    civic: Civic, redis: Redis, minio: Any
) -> None:
    user = uuid4()
    present = report(user, civic.pothole)
    from civic.domain.media import object_key

    minio.client.put_object(
        Bucket=minio.settings.media_bucket,
        Key=object_key(present.media_keys[0]),
        Body=b"\xff\xd8\xff" + b"0" * 100,
        ContentType="image/jpeg",
    )
    inspector = S3MediaInspector(minio.client, minio.settings.media_bucket, interval_s=0.05)
    assert (await handle(civic, redis, present, media=inspector)).status is ReceiptStatus.ACCEPTED

    missing = report(user, civic.light, await project(civic.admin, TAHRIR, 500, 0))
    out = await handle(civic, redis, missing, media=inspector)
    assert out == IntakeOutcome.failed(MEDIA_MISSING)
    assert (await rows(civic.admin))["tickets"] == 1
    receipt = await RedisReceiptStore(redis).get(missing.receipt_id)
    assert receipt is not None
    assert receipt.failure_code == MEDIA_MISSING


# ---------------------------------------------------------------- (e) dead letter
async def test_e_five_failed_deliveries_dead_letter_and_fail_receipt(
    civic: Civic, redis: Redis, run_consumer: Any
) -> None:
    msg = report(uuid4(), civic.pothole)
    await queue(redis, msg)
    await run_consumer(civic.worker, redis, 4, StorageDown())

    await eventually(
        lambda: _is(redis, msg.receipt_id, ReceiptStatus.FAILED)  # type: ignore[arg-type]
    )
    receipt = await RedisReceiptStore(redis).get(msg.receipt_id)
    assert receipt is not None
    assert receipt.failure_code == INTAKE_FAILED
    dead: Any = await redis.xrange(dlq(CIVIC_INTAKE))
    assert len(dead) == 1
    assert dead[0][1]["deliveries"] == "5"
    pushes: Any = await redis.xrange(NOTIFY_OUTBOUND)
    assert Envelope.from_fields(pushes[-1][1]).data["params"] == {"failure_code": INTAKE_FAILED}
    assert (await rows(civic.admin))["tickets"] == 0


# ---------------------------------------------------------------- (f) concurrency
async def test_f_ten_concurrent_reports_within_10m_make_one_ticket(
    civic: Civic, redis: Redis, run_consumer: Any
) -> None:
    messages = []
    for i in range(10):
        at = await project(civic.admin, TAHRIR, 4.5, i * 36)  # all pairs ≤ 9 m apart
        messages.append(report(uuid4(), civic.pothole, at))
    for msg in messages:
        await queue(redis, msg)

    await run_consumer(civic.worker, redis, 4)

    async def all_final() -> bool:
        statuses = [await receipt_status(redis, m.receipt_id) for m in messages]
        return all(s in (ReceiptStatus.ACCEPTED, ReceiptStatus.MERGED) for s in statuses)

    await eventually(all_final)
    statuses = [await receipt_status(redis, m.receipt_id) for m in messages]
    assert statuses.count(ReceiptStatus.ACCEPTED) == 1
    assert statuses.count(ReceiptStatus.MERGED) == 9
    async with civic.admin.connect() as conn:
        tickets = (
            (await conn.execute(text("SELECT upvote_count FROM civic.tickets"))).scalars().all()
        )
    assert tickets == [9]
    counts = await rows(civic.admin)
    assert (counts["ticket_subscribers"], counts["ticket_media"]) == (10, 10)


# ---------------------------------------------------------------- (g) redelivery
async def test_g_redelivery_of_committed_entry_adds_nothing(civic: Civic, redis: Redis) -> None:
    first_msg = report(uuid4(), civic.pothole)
    first = await handle(civic, redis, first_msg)
    merged_msg = report(uuid4(), civic.pothole, await project(civic.admin, TAHRIR, 8, 300))
    await handle(civic, redis, merged_msg)
    before = await rows(civic.admin)

    assert await handle(civic, redis, first_msg) == first
    assert (await handle(civic, redis, merged_msg)).status is ReceiptStatus.MERGED
    assert await rows(civic.admin) == before
    assert (await ticket(civic.admin, first.ticket_id)).upvote_count == 1  # type: ignore[arg-type]


# ---------------------------------------------------------------- on_dead after a commit
async def test_on_dead_finds_committed_merges_without_schema_change(
    civic: Civic, redis: Redis
) -> None:
    """The last delivery committed, then died before the receipt: on_dead must not say FAILED."""
    first = await handle(civic, redis, report(uuid4(), civic.pothole))
    tid = first.ticket_id
    assert tid is not None
    merged_report = report(uuid4(), civic.pothole, await project(civic.admin, TAHRIR, 10, 0))
    photo_less_upvote = IntakeMessage(
        receipt_id=uuid4(),
        reporter_id=uuid4(),
        category_id=None,
        location=TAHRIR,
        landmark_text=None,
        media_keys=(),
        upvote_ticket_id=tid,
        submitted_at=datetime.now(UTC),
    )
    never_handled = report(uuid4(), civic.light, await project(civic.admin, TAHRIR, 900, 0))
    for msg in (merged_report, photo_less_upvote):
        assert (await handle(civic, redis, msg)).status is ReceiptStatus.MERGED
    for msg in (merged_report, photo_less_upvote, never_handled):  # receipt write "lost"
        await redis.hset(receipt_key(msg.receipt_id), mapping={"status": "QUEUED"})
        await redis.hdel(receipt_key(msg.receipt_id), "ticket_id")
    before = await rows(civic.admin)

    deps = deps_for(redis)
    repo = SqlIntakeRepository(civic.worker)
    for msg in (merged_report, photo_less_upvote, never_handled):
        await mark_dead(envelope(msg), deps, repo)

    store = RedisReceiptStore(redis)
    a = await store.get(merged_report.receipt_id)  # (a) its photo is linked
    b = await store.get(photo_less_upvote.receipt_id)  # (b) subscribed to the target
    c = await store.get(never_handled.receipt_id)  # nothing committed
    assert a is not None
    assert (a.status, a.ticket_id) == (ReceiptStatus.MERGED, tid)
    assert b is not None
    assert (b.status, b.ticket_id) == (ReceiptStatus.MERGED, tid)
    assert c is not None
    assert (c.status, c.failure_code) == (ReceiptStatus.FAILED, INTAKE_FAILED)
    assert await rows(civic.admin) == before
    assert (await ticket(civic.admin, tid)).upvote_count == 2


async def test_on_dead_finds_a_committed_new_ticket(civic: Civic, redis: Redis) -> None:
    msg = report(uuid4(), civic.pothole)
    out = await handle(civic, redis, msg)
    await redis.hset(receipt_key(msg.receipt_id), mapping={"status": "QUEUED"})
    await mark_dead(envelope(msg), deps_for(redis), SqlIntakeRepository(civic.worker))
    found = await RedisReceiptStore(redis).get(msg.receipt_id)
    assert found is not None
    assert (found.status, found.ticket_id) == (ReceiptStatus.ACCEPTED, out.ticket_id)
