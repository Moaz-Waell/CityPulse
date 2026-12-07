"""P3-05 R6: the 30 m dedup rule at its exact edges and under concurrency (ASR-02, FR-03/05).

testcontainers PostGIS + Redis (``conftest.py`` fixtures, unchanged). The worker writes as
``civic_svc``; setup and assertions use the admin login. Photos are "present" (fake inspector);
pushes are recorded (fake notifier). Every point is built with PostGIS ``ST_Project`` (geodesic);
the only coordinates not from ``ST_Project`` are geohash cell borders/corners, which are used as
*origins* for it. Each case asserts database rows **and** receipt state.

1. 29 m → MERGED / 31 m → new at 0°, 90°, 225°; 29.9 m → MERGED / 30.1 m → new (the spheroid
   distance PostGIS measures is asserted next to the requested one).
2. other category → new; existing CLOSED_VERIFIED / REJECTED → new; RESOLVED /
   DISPUTED_ESCALATED / REOPENED → MERGED.
3. 20 users within 10 m, concurrently (gather x5, and the real consumer at concurrency 8).
4. geohash-7 border (2 cells) and corner (4 cells), concurrently → 1 ticket.
5. chain A 0 m / B 25 m / C 50 m: sequential A new, B → A, C new; concurrent never 3 tickets and
   never two open tickets within 30 m.
6. upvotes: twice by one user, by the reporter, closed target without / with a photo.
7. redelivery, also after a Redis error that follows the commit.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
from redis.asyncio import Redis
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from citypulse_common.streams import Envelope
from civic.adapters.intake_publisher import RedisIntakeQueue
from civic.adapters.receipt_store import RedisReceiptStore
from civic.domain.geo import DEDUP_RADIUS_M, LOCK_PRECISION, LatLng, cell_bounds, geohash
from civic.domain.intake import MESSAGE_TYPE, IntakeMessage
from civic.domain.media import new_media_key
from civic.domain.receipts import UPVOTE_TARGET_CLOSED, Receipt, ReceiptStatus
from worker.civic.intake import IntakeDeps, IntakeOutcome, build_intake_consumer, handle_intake
from worker.runtime import HandlerContext, Registry, RuntimeConfig, WorkerRuntime

ORIGIN = LatLng(30.0444, 31.2357)  # Tahrir
FAST = RuntimeConfig(
    block_ms=100,
    reclaim_interval_s=0.1,
    min_idle_ms=400,
    heartbeat_interval_s=0.1,
    drain_timeout_s=5,
    error_backoff_s=0.1,
)
ACCEPTED, MERGED, FAILED = ReceiptStatus.ACCEPTED, ReceiptStatus.MERGED, ReceiptStatus.FAILED


# ---------------------------------------------------------------- fixtures and fakes
@dataclass(frozen=True)
class Civic:
    admin: AsyncEngine
    worker: AsyncEngine  # civic_svc, the worker's production login
    pothole: int
    light: int


async def _truncate(admin: AsyncEngine) -> None:
    async with admin.begin() as conn:
        await conn.execute(text("TRUNCATE civic.tickets CASCADE"))


@pytest.fixture
async def civic(migrations: Any, engines: dict[str, AsyncEngine]) -> AsyncIterator[Civic]:
    admin = engines["admin"]
    await _truncate(admin)
    async with admin.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO civic.departments (code, name) VALUES ('ROADS_P305', 'Roads') "
                "ON CONFLICT (code) DO NOTHING"
            )
        )
        dept = (
            await conn.execute(text("SELECT id FROM civic.departments WHERE code = 'ROADS_P305'"))
        ).scalar_one()
        ids = {}
        for code, order in (("POTHOLE_P305", 1), ("LIGHT_P305", 2)):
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
    yield Civic(admin, engines["civic_svc"], ids["POTHOLE_P305"], ids["LIGHT_P305"])
    await _truncate(admin)  # the server is shared by the session


class Present:
    """Every photo is in storage (the MinIO path is P3-02's test (d))."""

    async def all_ready(self, keys: Sequence[str]) -> bool:
        return True


@dataclass
class RecordingNotifier:
    pushes: list[dict[str, Any]] = field(default_factory=list)

    async def push(
        self,
        *,
        user_id: UUID,
        template: str,
        params: Mapping[str, str],
        deep_link: str,
        dedupe_key: str,
    ) -> None:
        self.pushes.append({"user_id": user_id, "template": template, "dedupe_key": dedupe_key})


class RedisDownAfterCommit(RedisReceiptStore):
    """The first receipt write fails as if Redis dropped right after the PostgreSQL COMMIT."""

    def __init__(self, redis: Redis) -> None:
        super().__init__(redis)
        self.failed_once = False

    async def _boom(self) -> None:
        if not self.failed_once:
            self.failed_once = True
            raise RedisConnectionError("simulated: Redis gone after COMMIT")

    async def mark_accepted(self, receipt_id: UUID, ticket_id: UUID) -> None:
        await self._boom()
        await super().mark_accepted(receipt_id, ticket_id)

    async def mark_merged(self, receipt_id: UUID, ticket_id: UUID) -> None:
        await self._boom()
        await super().mark_merged(receipt_id, ticket_id)


def deps_for(redis: Redis, receipts: Any = None, notifier: Any = None) -> IntakeDeps:
    return IntakeDeps(
        receipts=receipts or RedisReceiptStore(redis),
        media=Present(),
        notifier=notifier or RecordingNotifier(),
    )


# ---------------------------------------------------------------- helpers
async def project(admin: AsyncEngine, origin: LatLng, metres: float, azimuth_deg: float) -> LatLng:
    """The point ``metres`` from ``origin`` on bearing ``azimuth_deg`` (PostGIS ``ST_Project``)."""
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


async def distance_m(admin: AsyncEngine, a: LatLng, b: LatLng) -> float:
    """PostGIS geography distance (spheroid, the same measure ``ST_DWithin`` uses)."""
    async with admin.connect() as conn:
        return float(
            (
                await conn.execute(
                    text(
                        "SELECT ST_Distance("
                        "ST_SetSRID(ST_MakePoint(:alng, :alat), 4326)::geography, "
                        "ST_SetSRID(ST_MakePoint(:blng, :blat), 4326)::geography)"
                    ),
                    {"alat": a.lat, "alng": a.lng, "blat": b.lat, "blng": b.lng},
                )
            ).scalar_one()
        )


def report(user: UUID, category_id: int, at: LatLng = ORIGIN, *, photos: int = 1) -> IntakeMessage:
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


def upvote(user: UUID, target: UUID, at: LatLng = ORIGIN, *, photos: int = 0) -> IntakeMessage:
    return IntakeMessage(
        receipt_id=uuid4(),
        reporter_id=user,
        category_id=None,
        location=at,
        landmark_text=None,
        media_keys=tuple(new_media_key(user, uuid4()) for _ in range(photos)),
        upvote_ticket_id=target,
        submitted_at=datetime.now(UTC),
    )


def envelope(message: IntakeMessage) -> Envelope:
    return Envelope(type=MESSAGE_TYPE, producer="civic", data=message.to_data())


async def handle(
    civic: Civic, redis: Redis, message: IntakeMessage, deps: IntakeDeps | None = None
) -> IntakeOutcome:
    ctx = HandlerContext(civic.worker, redis, logging.getLogger("worker.civic"), "0-1")
    return await handle_intake(envelope(message), ctx, deps or deps_for(redis))


async def handle_all(civic: Civic, redis: Redis, messages: list[IntakeMessage]) -> list[Any]:
    """Run handlers concurrently; each opens its own connection/transaction from the pool."""
    return await asyncio.gather(*(handle(civic, redis, m) for m in messages))


async def receipt(redis: Redis, receipt_id: UUID) -> Receipt:
    found = await RedisReceiptStore(redis).get(receipt_id)
    assert found is not None, "receipt missing"
    return found


async def set_status(admin: AsyncEngine, ticket_id: UUID, status: str) -> None:
    async with admin.begin() as conn:
        await conn.execute(
            text(
                "UPDATE civic.tickets SET status = CAST(:s AS civic.ticket_status) WHERE id = :id"
            ),
            {"s": status, "id": ticket_id},
        )


async def tickets(admin: AsyncEngine) -> list[Any]:
    async with admin.connect() as conn:
        return list(
            (
                await conn.execute(
                    text(
                        "SELECT id, intake_receipt_id, category_id, status::text AS status, "
                        "upvote_count FROM civic.tickets ORDER BY created_at, id"
                    )
                )
            ).all()
        )


async def count(admin: AsyncEngine, table: str, ticket_id: UUID | None = None) -> int:
    where = "" if ticket_id is None else " WHERE ticket_id = :t"
    async with admin.connect() as conn:
        return int(
            (
                await conn.execute(
                    text(f"SELECT count(*) FROM civic.{table}{where}"),  # noqa: S608 - fixed names
                    {"t": ticket_id},
                )
            ).scalar_one()
        )


async def open_pairs_within_30m(admin: AsyncEngine) -> int:
    async with admin.connect() as conn:
        return int(
            (
                await conn.execute(
                    text(
                        "SELECT count(*) FROM civic.tickets a JOIN civic.tickets b "
                        "ON a.id < b.id AND a.category_id = b.category_id "
                        "AND ST_DWithin(a.location, b.location, :r)"
                    ),
                    {"r": DEDUP_RADIUS_M},
                )
            ).scalar_one()
        )


async def eventually(check: Callable[[], Awaitable[bool]], timeout_s: float = 60) -> None:
    async with asyncio.timeout(timeout_s):
        while not await check():  # noqa: ASYNC110 - polls external state
            await asyncio.sleep(0.05)


def assert_one_ticket_outcomes(outcomes: Sequence[IntakeOutcome], n: int) -> UUID:
    statuses = [o.status for o in outcomes]
    assert statuses.count(ACCEPTED) == 1, statuses
    assert statuses.count(MERGED) == n - 1, statuses
    ids = {o.ticket_id for o in outcomes}
    assert len(ids) == 1, ids
    (tid,) = ids
    assert tid is not None
    return tid


# ---------------------------------------------------------------- 1. the 30 m edge
@pytest.mark.parametrize("azimuth", [0, 90, 225])
@pytest.mark.parametrize(("metres", "expected"), [(29.0, MERGED), (31.0, ACCEPTED)])
async def test_1_edge_29m_merges_31m_opens(
    civic: Civic, redis: Redis, azimuth: int, metres: float, expected: ReceiptStatus
) -> None:
    first_msg = report(uuid4(), civic.pothole)
    first = await handle(civic, redis, first_msg)
    at = await project(civic.admin, ORIGIN, metres, azimuth)
    assert abs(await distance_m(civic.admin, ORIGIN, at) - metres) < 0.01  # spheroid == request

    msg = report(uuid4(), civic.pothole, at)
    out = await handle(civic, redis, msg)

    assert out.status is expected
    assert (await receipt(redis, msg.receipt_id)).status is expected
    rows = await tickets(civic.admin)
    if expected is MERGED:
        assert out.ticket_id == first.ticket_id
        assert [(r.id, r.upvote_count) for r in rows] == [(first.ticket_id, 1)]
    else:
        assert out.ticket_id != first.ticket_id
        assert [r.upvote_count for r in rows] == [0, 0]
        assert rows[1].intake_receipt_id == msg.receipt_id


@pytest.mark.parametrize(("metres", "expected"), [(29.9, MERGED), (30.1, ACCEPTED)])
async def test_1_edge_10cm_either_side_of_30m(
    civic: Civic, redis: Redis, metres: float, expected: ReceiptStatus
) -> None:
    first = await handle(civic, redis, report(uuid4(), civic.pothole))
    at = await project(civic.admin, ORIGIN, metres, 135)
    measured = await distance_m(civic.admin, ORIGIN, at)
    # The case is 10 cm from the edge; PostGIS must measure it on the same side (spheroid).
    assert abs(measured - metres) < 0.01, measured
    assert (measured < DEDUP_RADIUS_M) is (expected is MERGED), measured

    msg = report(uuid4(), civic.pothole, at)
    out = await handle(civic, redis, msg)
    assert out.status is expected
    assert (await receipt(redis, msg.receipt_id)).status is expected
    assert (out.ticket_id == first.ticket_id) is (expected is MERGED)
    assert len(await tickets(civic.admin)) == (1 if expected is MERGED else 2)


# ---------------------------------------------------------------- 2. category and status
async def test_2_same_point_other_category_opens_new_ticket(civic: Civic, redis: Redis) -> None:
    first = await handle(civic, redis, report(uuid4(), civic.pothole))
    msg = report(uuid4(), civic.light)
    out = await handle(civic, redis, msg)
    assert out.status is ACCEPTED
    assert out.ticket_id != first.ticket_id
    assert (await receipt(redis, msg.receipt_id)).status is ACCEPTED
    assert {r.category_id for r in await tickets(civic.admin)} == {civic.pothole, civic.light}


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        ("CLOSED_VERIFIED", ACCEPTED),
        ("REJECTED", ACCEPTED),
        ("RESOLVED", MERGED),
        ("DISPUTED_ESCALATED", MERGED),
        ("REOPENED", MERGED),
    ],
)
async def test_2_existing_ticket_status_decides_merge(
    civic: Civic, redis: Redis, status: str, expected: ReceiptStatus
) -> None:
    first = await handle(civic, redis, report(uuid4(), civic.pothole))
    assert first.ticket_id is not None
    await set_status(civic.admin, first.ticket_id, status)

    msg = report(uuid4(), civic.pothole)  # the very same point
    out = await handle(civic, redis, msg)

    assert out.status is expected
    assert (await receipt(redis, msg.receipt_id)).status is expected
    rows = {r.id: r for r in await tickets(civic.admin)}
    if expected is MERGED:
        assert out.ticket_id == first.ticket_id
        assert len(rows) == 1
        assert rows[first.ticket_id].upvote_count == 1
        assert rows[first.ticket_id].status == status  # a merge never changes the state
    else:
        assert out.ticket_id != first.ticket_id
        assert len(rows) == 2
        assert rows[out.ticket_id].status == "SUBMITTED"  # type: ignore[index]
        assert rows[first.ticket_id].upvote_count == 0


# ---------------------------------------------------------------- 3. parallel duplicates
async def _twenty_within_10m(admin: AsyncEngine, category_id: int) -> list[IntakeMessage]:
    points = [await project(admin, ORIGIN, 5, i * 18) for i in range(20)]  # pairs ≤ 10 m apart
    return [report(uuid4(), category_id, at) for at in points]


async def _assert_one_ticket_19_upvotes(
    civic: Civic, redis: Redis, messages: list[IntakeMessage]
) -> None:
    receipts = [await receipt(redis, m.receipt_id) for m in messages]
    statuses = [r.status for r in receipts]
    assert statuses.count(ACCEPTED) == 1, statuses
    assert statuses.count(MERGED) == 19, statuses
    rows = await tickets(civic.admin)
    assert len(rows) == 1
    assert rows[0].upvote_count == 19
    assert {r.ticket_id for r in receipts} == {rows[0].id}
    accepted = next(m for m, r in zip(messages, receipts, strict=True) if r.status is ACCEPTED)
    assert rows[0].intake_receipt_id == accepted.receipt_id
    assert await count(civic.admin, "ticket_subscribers") == 20
    assert await count(civic.admin, "ticket_media") == 20


@pytest.mark.parametrize("round_no", range(5))
async def test_3_twenty_parallel_reports_within_10m_make_one_ticket(
    civic: Civic, redis: Redis, round_no: int
) -> None:
    messages = await _twenty_within_10m(civic.admin, civic.pothole)
    outcomes = await handle_all(civic, redis, messages)
    assert_one_ticket_outcomes(outcomes, 20)
    await _assert_one_ticket_19_upvotes(civic, redis, messages)


@pytest.fixture
async def run_consumer(redis: Redis) -> AsyncIterator[Callable[..., Awaitable[None]]]:
    runtimes: list[WorkerRuntime] = []

    async def start(engine: AsyncEngine, concurrency: int) -> None:
        consumer = build_intake_consumer(deps_for(redis), concurrency=concurrency)
        registry = Registry("civic", engine, redis, consumers=[consumer])
        runtime = WorkerRuntime(redis, [registry], config=FAST, consumer_name="test-p305")
        runtime.start()
        runtimes.append(runtime)

    yield start
    for runtime in runtimes:
        await runtime.stop()


async def test_3_twenty_reports_through_consumer_concurrency_8(
    civic: Civic, redis: Redis, run_consumer: Any
) -> None:
    messages = await _twenty_within_10m(civic.admin, civic.pothole)
    queue = RedisIntakeQueue(redis)
    for msg in messages:  # the P3-01 API path: idempotency + QUEUED receipt + XADD (Lua)
        await queue.enqueue(
            user_id=msg.reporter_id, idempotency_key=uuid4(), body_hash="0" * 64, message=msg
        )
    assert {(await receipt(redis, m.receipt_id)).status for m in messages} == {ReceiptStatus.QUEUED}

    await run_consumer(civic.worker, 8)

    async def all_final() -> bool:
        found = [await RedisReceiptStore(redis).get(m.receipt_id) for m in messages]
        return all(r is not None and r.status in (ACCEPTED, MERGED) for r in found)

    await eventually(all_final)
    await _assert_one_ticket_19_upvotes(civic, redis, messages)


# ---------------------------------------------------------------- 4. geohash cell edges
async def test_4_reports_across_a_cell_border_make_one_ticket(civic: Civic, redis: Redis) -> None:
    box = cell_bounds(geohash(ORIGIN.lat, ORIGIN.lng, LOCK_PRECISION))
    on_border = LatLng(box.lat_max, (box.lng_min + box.lng_max) / 2)  # the cell's north edge
    north = await project(civic.admin, on_border, 3, 0)
    south = await project(civic.admin, on_border, 3, 180)
    assert geohash(north.lat, north.lng) != geohash(south.lat, south.lng)
    assert abs(await distance_m(civic.admin, north, south) - 6) < 0.01

    for round_no in range(5):
        await _truncate(civic.admin)
        messages = [report(uuid4(), civic.pothole, at) for at in (north, south)]
        outcomes = await handle_all(civic, redis, messages)
        tid = assert_one_ticket_outcomes(outcomes, 2)
        rows = await tickets(civic.admin)
        assert [(r.id, r.upvote_count) for r in rows] == [(tid, 1)], round_no
        assert {(await receipt(redis, m.receipt_id)).status for m in messages} == {
            ACCEPTED,
            MERGED,
        }


async def test_4_reports_around_a_cell_corner_make_one_ticket(civic: Civic, redis: Redis) -> None:
    box = cell_bounds(geohash(ORIGIN.lat, ORIGIN.lng, LOCK_PRECISION))
    corner = LatLng(box.lat_max, box.lng_max)  # 4 cells meet here
    points = [await project(civic.admin, corner, 3, az) for az in (45, 135, 225, 315)]
    assert len({geohash(p.lat, p.lng) for p in points}) == 4

    for round_no in range(5):
        await _truncate(civic.admin)
        messages = [report(uuid4(), civic.pothole, at) for at in points]
        outcomes = await handle_all(civic, redis, messages)
        tid = assert_one_ticket_outcomes(outcomes, 4)
        rows = await tickets(civic.admin)
        assert [(r.id, r.upvote_count) for r in rows] == [(tid, 3)], round_no
        statuses = [(await receipt(redis, m.receipt_id)).status for m in messages]
        assert sorted(statuses) == sorted([ACCEPTED, MERGED, MERGED, MERGED])


# ---------------------------------------------------------------- 5. chain A / B / C
async def _chain(civic: Civic) -> tuple[LatLng, LatLng, LatLng]:
    return (
        ORIGIN,
        await project(civic.admin, ORIGIN, 25, 60),
        await project(civic.admin, ORIGIN, 50, 60),
    )


async def test_5_chain_sequential_dedups_against_tickets_not_reports(
    civic: Civic, redis: Redis
) -> None:
    a_at, b_at, c_at = await _chain(civic)
    a, b, c = (report(uuid4(), civic.pothole, at) for at in (a_at, b_at, c_at))
    out_a = await handle(civic, redis, a)
    out_b = await handle(civic, redis, b)
    out_c = await handle(civic, redis, c)

    assert (out_a.status, out_b.status, out_c.status) == (ACCEPTED, MERGED, ACCEPTED)
    assert out_b.ticket_id == out_a.ticket_id
    assert out_c.ticket_id != out_a.ticket_id  # C is 25 m from B's *report*, 50 m from ticket A
    assert [(await receipt(redis, m.receipt_id)).status for m in (a, b, c)] == [
        ACCEPTED,
        MERGED,
        ACCEPTED,
    ]
    rows = {r.id: r for r in await tickets(civic.admin)}
    assert len(rows) == 2
    assert rows[out_a.ticket_id].upvote_count == 1  # type: ignore[index]


async def test_5_chain_concurrent_never_three_tickets(civic: Civic, redis: Redis) -> None:
    a_at, b_at, c_at = await _chain(civic)
    for round_no in range(5):
        await _truncate(civic.admin)
        a, b, c = (report(uuid4(), civic.pothole, at) for at in (a_at, b_at, c_at))
        outcomes = await handle_all(civic, redis, [a, b, c])
        rows = await tickets(civic.admin)
        # B first → 1 ticket; A or C first → 2. Never 3, never two open within 30 m.
        assert 1 <= len(rows) <= 2, round_no
        assert await open_pairs_within_30m(civic.admin) == 0, round_no
        assert [o.status for o in outcomes].count(ACCEPTED) == len(rows)
        assert outcomes[0].ticket_id is not None
        assert outcomes[1].ticket_id is not None
        if outcomes[0].ticket_id != outcomes[1].ticket_id:  # A and B on different tickets:
            assert outcomes[1].status is MERGED  # B merged into C's ticket, never opened its own
        for msg, out in zip((a, b, c), outcomes, strict=True):
            stored = await receipt(redis, msg.receipt_id)
            assert (stored.status, stored.ticket_id) == (out.status, out.ticket_id)


# ---------------------------------------------------------------- 6. upvotes
async def test_6_same_user_upvoting_twice_counts_once(civic: Civic, redis: Redis) -> None:
    first = await handle(civic, redis, report(uuid4(), civic.pothole))
    assert first.ticket_id is not None
    omar = uuid4()
    one, two = upvote(omar, first.ticket_id), upvote(omar, first.ticket_id)
    assert await handle(civic, redis, one) == IntakeOutcome.merged(first.ticket_id)
    assert await handle(civic, redis, two) == IntakeOutcome.merged(first.ticket_id)
    assert (await tickets(civic.admin))[0].upvote_count == 1
    assert await count(civic.admin, "ticket_subscribers", first.ticket_id) == 2
    for msg in (one, two):
        assert (await receipt(redis, msg.receipt_id)).status is MERGED


async def test_6_reporter_upvoting_own_ticket_changes_nothing(civic: Civic, redis: Redis) -> None:
    sara = uuid4()
    first = await handle(civic, redis, report(sara, civic.pothole))
    assert first.ticket_id is not None
    msg = upvote(sara, first.ticket_id)
    assert await handle(civic, redis, msg) == IntakeOutcome.merged(first.ticket_id)
    assert (await receipt(redis, msg.receipt_id)).status is MERGED
    assert (await tickets(civic.admin))[0].upvote_count == 0
    assert await count(civic.admin, "ticket_subscribers", first.ticket_id) == 1


async def test_6_upvote_of_closed_ticket_without_photo_fails(civic: Civic, redis: Redis) -> None:
    first = await handle(civic, redis, report(uuid4(), civic.pothole))
    assert first.ticket_id is not None
    await set_status(civic.admin, first.ticket_id, "CLOSED_VERIFIED")
    notifier = RecordingNotifier()
    msg = upvote(uuid4(), first.ticket_id)

    out = await handle(civic, redis, msg, deps_for(redis, notifier=notifier))

    assert out == IntakeOutcome.failed(UPVOTE_TARGET_CLOSED)
    stored = await receipt(redis, msg.receipt_id)
    assert (stored.status, stored.failure_code) == (FAILED, UPVOTE_TARGET_CLOSED)
    assert (await tickets(civic.admin))[0].upvote_count == 0
    assert await count(civic.admin, "ticket_subscribers") == 1
    assert [p["dedupe_key"] for p in notifier.pushes] == [str(msg.receipt_id)]


async def test_6_upvote_of_closed_ticket_with_photo_is_a_new_report(
    civic: Civic, redis: Redis
) -> None:
    first = await handle(civic, redis, report(uuid4(), civic.pothole))
    assert first.ticket_id is not None
    await set_status(civic.admin, first.ticket_id, "CLOSED_VERIFIED")
    msg = upvote(uuid4(), first.ticket_id, photos=1)  # at the closed ticket's own location

    out = await handle(civic, redis, msg)

    assert out.status is ACCEPTED
    assert out.ticket_id != first.ticket_id
    assert (await receipt(redis, msg.receipt_id)).status is ACCEPTED
    rows = {r.id: r for r in await tickets(civic.admin)}
    new = rows[out.ticket_id]  # type: ignore[index]
    assert (new.category_id, new.status, new.intake_receipt_id) == (
        civic.pothole,  # the target's category
        "SUBMITTED",
        msg.receipt_id,
    )
    assert rows[first.ticket_id].upvote_count == 0


async def test_6_upvote_of_closed_ticket_with_photo_merges_by_30m_rule(
    civic: Civic, redis: Redis
) -> None:
    closed = await handle(civic, redis, report(uuid4(), civic.pothole))
    assert closed.ticket_id is not None
    await set_status(civic.admin, closed.ticket_id, "CLOSED_VERIFIED")
    open_at = await project(civic.admin, ORIGIN, 200, 0)
    still_open = await handle(civic, redis, report(uuid4(), civic.pothole, open_at))
    near_open = await project(civic.admin, open_at, 10, 90)
    msg = upvote(uuid4(), closed.ticket_id, near_open, photos=1)  # upvoter stands by the open one

    out = await handle(civic, redis, msg)

    assert out == IntakeOutcome.merged(still_open.ticket_id)  # type: ignore[arg-type]
    assert (await receipt(redis, msg.receipt_id)).status is MERGED
    rows = {r.id: r for r in await tickets(civic.admin)}
    assert len(rows) == 2
    assert rows[still_open.ticket_id].upvote_count == 1  # type: ignore[index]
    assert rows[closed.ticket_id].upvote_count == 0


# ---------------------------------------------------------------- 7. redelivery
async def test_7_same_envelope_twice_is_one_ticket(civic: Civic, redis: Redis) -> None:
    msg = report(uuid4(), civic.pothole)
    first = await handle(civic, redis, msg)
    again = await handle(civic, redis, msg)
    assert again == first == IntakeOutcome.accepted(first.ticket_id)  # type: ignore[arg-type]
    assert len(await tickets(civic.admin)) == 1
    assert await count(civic.admin, "ticket_subscribers") == 1
    assert await count(civic.admin, "ticket_status_history") == 1
    stored = await receipt(redis, msg.receipt_id)
    assert (stored.status, stored.ticket_id) == (ACCEPTED, first.ticket_id)


async def test_7_redis_error_after_commit_then_redelivery_new_ticket(
    civic: Civic, redis: Redis
) -> None:
    msg = report(uuid4(), civic.pothole)
    flaky = deps_for(redis, receipts=RedisDownAfterCommit(redis))
    with pytest.raises(RedisConnectionError):
        await handle(civic, redis, msg, flaky)  # committed, receipt not written, not ACKed
    assert len(await tickets(civic.admin)) == 1  # the commit happened

    out = await handle(civic, redis, msg)  # the redelivery

    rows = await tickets(civic.admin)
    assert out == IntakeOutcome.accepted(rows[0].id)
    assert len(rows) == 1
    assert rows[0].intake_receipt_id == msg.receipt_id
    assert await count(civic.admin, "ticket_subscribers") == 1
    stored = await receipt(redis, msg.receipt_id)
    assert (stored.status, stored.ticket_id) == (ACCEPTED, rows[0].id)


async def test_7_redis_error_after_commit_then_redelivery_merge(civic: Civic, redis: Redis) -> None:
    first = await handle(civic, redis, report(uuid4(), civic.pothole))
    msg = report(uuid4(), civic.pothole, await project(civic.admin, ORIGIN, 12, 300))
    flaky = deps_for(redis, receipts=RedisDownAfterCommit(redis))
    with pytest.raises(RedisConnectionError):
        await handle(civic, redis, msg, flaky)

    out = await handle(civic, redis, msg)

    assert out == IntakeOutcome.merged(first.ticket_id)  # type: ignore[arg-type]
    rows = await tickets(civic.admin)
    assert [(r.id, r.upvote_count) for r in rows] == [(first.ticket_id, 1)]
    assert await count(civic.admin, "ticket_subscribers") == 2  # reporter + one upvote row
    assert await count(civic.admin, "ticket_media") == 2  # the photo linked once
    stored = await receipt(redis, msg.receipt_id)
    assert (stored.status, stored.ticket_id) == (MERGED, first.ticket_id)
