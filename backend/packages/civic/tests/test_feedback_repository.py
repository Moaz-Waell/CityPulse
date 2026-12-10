"""P5-02: ``SqlFeedbackTx``, ``SqlDisputeQueries``, ``SqlAutoCloseQueries`` and ``SqlViewRefresher``
on real PostGIS, as ``civic_svc`` (fixture rows by the admin login)."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from datetime import timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool

from civic.adapters.feedback_repository import (
    VIEWS,
    SqlAutoCloseQueries,
    SqlDisputeQueries,
    SqlFeedbackTx,
    SqlViewRefresher,
)
from civic.adapters.workflow_repository import SqlUnitOfWork
from civic.domain.feedback_service import DisputeStatus
from civic.domain.media import new_media_key
from civic.domain.ticket_reads import CursorKey
from civic.domain.tickets import MediaType, TicketStatus

ADMIN = "postgres"


@pytest.fixture
async def engines(seeded: Any) -> AsyncIterator[tuple[AsyncEngine, AsyncEngine]]:
    admin = create_async_engine(seeded.url(ADMIN), poolclass=NullPool)
    civic = create_async_engine(seeded.url("civic_svc"), poolclass=NullPool, hide_parameters=True)
    async with admin.begin() as conn:
        await conn.execute(text("TRUNCATE civic.tickets CASCADE"))
    yield admin, civic
    async with admin.begin() as conn:
        await conn.execute(text("TRUNCATE civic.tickets CASCADE"))
    await admin.dispose()
    await civic.dispose()


@pytest.fixture
def admin(engines: tuple[AsyncEngine, AsyncEngine]) -> AsyncEngine:
    return engines[0]


@pytest.fixture
def civic(engines: tuple[AsyncEngine, AsyncEngine]) -> AsyncEngine:
    return engines[1]


@pytest.fixture
def uow(civic: AsyncEngine) -> SqlUnitOfWork[SqlFeedbackTx]:
    return SqlUnitOfWork(civic, SqlFeedbackTx)


async def sql(
    engine: AsyncEngine, statement: str, params: dict[str, Any] | None = None
) -> list[Any]:
    async with engine.begin() as conn:
        result = await conn.execute(text(statement), params or {})
        return list(result.all()) if result.returns_rows else []


async def ticket(
    admin: AsyncEngine,
    status: str = "RESOLVED",
    *,
    resolved_ago: timedelta | None = None,
    reporter: UUID | None = None,
) -> UUID:
    rows = await sql(
        admin,
        """
        INSERT INTO civic.tickets (intake_receipt_id, reporter_id, category_id, status, location,
                                   landmark_text, upvote_count, resolved_at)
        VALUES (gen_random_uuid(), :reporter, 1, CAST(:s AS civic.ticket_status),
                ST_SetSRID(ST_MakePoint(31.2357, 30.0444), 4326)::geography, 'gate 3', 2,
                now() - CAST(:ago AS interval))
        RETURNING id
        """,
        {
            "reporter": reporter or uuid4(),
            "s": status,
            "ago": None if resolved_ago is None else resolved_ago,
        },
    )
    return UUID(str(rows[0].id))


async def work_order(
    admin: AsyncEngine, ticket_id: UUID, status: str = "COMPLETED", *, done_ago_s: int = 60
) -> UUID:
    rows = await sql(
        admin,
        """
        INSERT INTO civic.work_orders (ticket_id, crew_id, assigned_by, status, assigned_at,
                                       completed_at)
        VALUES (:t, 1, gen_random_uuid(), CAST(:s AS civic.work_order_status),
                now() - interval '1 day',
                CASE WHEN :done THEN now() - make_interval(secs => CAST(:ago AS float8)) END)
        RETURNING id
        """,
        {"t": ticket_id, "s": status, "done": status == "COMPLETED", "ago": done_ago_s},
    )
    return UUID(str(rows[0].id))


async def media(
    admin: AsyncEngine, ticket_id: UUID, media_type: str, work_order_id: UUID | None = None
) -> UUID:
    rows = await sql(
        admin,
        "INSERT INTO civic.ticket_media (ticket_id, work_order_id, media_type, storage_key,"
        " uploaded_by) VALUES (:t, :w, CAST(:m AS civic.media_type), :k, gen_random_uuid())"
        " RETURNING id",
        {"t": ticket_id, "w": work_order_id, "m": media_type, "k": new_media_key(uuid4(), uuid4())},
    )
    return UUID(str(rows[0].id))


# ---------------------------------------------------------------- SqlFeedbackTx
async def test_resolving_work_order_is_the_latest_completed(
    admin: AsyncEngine, uow: SqlUnitOfWork[SqlFeedbackTx]
) -> None:
    t = await ticket(admin)
    await work_order(admin, t, done_ago_s=600)
    latest = await work_order(admin, t, done_ago_s=60)
    await work_order(admin, t, "CANCELLED")
    async with uow.begin() as tx:
        assert await tx.resolving_work_order(t) == latest
        assert await tx.resolving_work_order(uuid4()) is None


async def test_rating_once_per_work_order(
    admin: AsyncEngine, uow: SqlUnitOfWork[SqlFeedbackTx]
) -> None:
    t = await ticket(admin)
    wo = await work_order(admin, t)
    rater = uuid4()
    args: dict[str, Any] = {"work_order_id": wo, "rated_by": rater, "comment": "ok"}
    async with uow.begin() as tx:
        assert await tx.insert_rating(speed_rating=5, quality_rating=4, **args)
    async with uow.begin() as tx:
        assert not await tx.insert_rating(speed_rating=1, quality_rating=1, **args)
    rows = await sql(
        admin, "SELECT rated_by, speed_rating, quality_rating, comment FROM civic.ratings"
    )
    assert [(r.rated_by, r.speed_rating, r.quality_rating, r.comment) for r in rows] == [
        (rater, 5, 4, "ok")
    ]


async def test_dispute_photo_row_has_no_location_or_time_and_a_key_is_used_once(
    admin: AsyncEngine, uow: SqlUnitOfWork[SqlFeedbackTx]
) -> None:
    t = await ticket(admin)
    wo = await work_order(admin, t)
    who = uuid4()
    key = new_media_key(who, uuid4())
    args = {"ticket_id": t, "work_order_id": wo, "media_key": key, "uploaded_by": who}
    async with uow.begin() as tx:
        media_id = await tx.insert_dispute_photo(**args)  # type: ignore[arg-type]
    assert media_id is not None
    async with uow.begin() as tx:
        assert await tx.insert_dispute_photo(**args) is None  # type: ignore[arg-type]
    rows = await sql(
        admin,
        "SELECT id, work_order_id, media_type::text AS m, capture_location, captured_at,"
        " uploaded_by FROM civic.ticket_media WHERE storage_key = :k",
        {"k": key},
    )
    assert [
        (r.id, r.work_order_id, r.m, r.capture_location, r.captured_at, r.uploaded_by) for r in rows
    ] == [(media_id, wo, "DISPUTE", None, None, who)]


async def test_dispute_insert_lock_and_decide(
    admin: AsyncEngine, uow: SqlUnitOfWork[SqlFeedbackTx]
) -> None:
    t = await ticket(admin)
    wo = await work_order(admin, t)
    photo = await media(admin, t, "DISPUTE", wo)
    citizen, manager = uuid4(), uuid4()
    async with uow.begin() as tx:
        assert not await tx.dispute_exists(wo)
        d = await tx.insert_dispute(
            ticket_id=t, work_order_id=wo, photo_media_id=photo, raised_by=citizen, reason="bad"
        )
        assert d is not None
        assert await tx.dispute_exists(wo)
    assert (d.ticket_id, d.work_order_id, d.status, d.reason, d.decided_at) == (
        t,
        wo,
        DisputeStatus.OPEN,
        "bad",
        None,
    )
    async with uow.begin() as tx:  # the unique index: a second one is refused
        again = await tx.insert_dispute(
            ticket_id=t, work_order_id=wo, photo_media_id=photo, raised_by=citizen, reason="x"
        )
        assert again is None
    async with uow.begin() as tx:
        locked = await tx.lock_dispute(d.id)
        assert locked == d
        assert await tx.lock_dispute(uuid4()) is None
        decided = await tx.decide_dispute(d.id, DisputeStatus.REJECTED, manager, "fine")
    assert (decided.ticket_id, decided.status, decided.decision_reason) == (
        t,
        DisputeStatus.REJECTED,
        "fine",
    )
    assert decided.decided_at is not None
    rows = await sql(admin, "SELECT raised_by, decided_by FROM civic.disputes")
    assert [(r.raised_by, r.decided_by) for r in rows] == [(citizen, manager)]


async def test_lock_dispute_blocks_a_second_decider(
    admin: AsyncEngine, uow: SqlUnitOfWork[SqlFeedbackTx]
) -> None:
    t = await ticket(admin)
    wo = await work_order(admin, t)
    photo = await media(admin, t, "DISPUTE", wo)
    async with uow.begin() as tx:
        d = await tx.insert_dispute(
            ticket_id=t, work_order_id=wo, photo_media_id=photo, raised_by=uuid4(), reason="r"
        )
    assert d is not None
    entered = asyncio.Event()
    release = asyncio.Event()

    async def first() -> None:
        async with uow.begin() as tx:
            await tx.lock_dispute(d.id)
            entered.set()
            await release.wait()
            await tx.decide_dispute(d.id, DisputeStatus.ACCEPTED, uuid4(), "first")

    async def second() -> DisputeStatus:
        await entered.wait()
        async with uow.begin() as tx:
            locked = await tx.lock_dispute(d.id)  # waits for the first to commit
            assert locked is not None
            return locked.status

    task = asyncio.create_task(first())
    waiter = asyncio.create_task(second())
    await asyncio.sleep(0.3)
    assert not waiter.done()
    release.set()
    await task
    assert await waiter is DisputeStatus.ACCEPTED


# ---------------------------------------------------------------- SqlDisputeQueries
async def test_dispute_page_and_photos(admin: AsyncEngine, civic: AsyncEngine) -> None:
    ids = []
    for minutes in (3, 2, 1):  # created 3, 2, 1 minutes ago
        t = await ticket(admin, "DISPUTED_ESCALATED")
        wo = await work_order(admin, t)
        initial = await media(admin, t, "INITIAL")
        done = await media(admin, t, "COMPLETION", wo)
        photo = await media(admin, t, "DISPUTE", wo)
        rows = await sql(
            admin,
            "INSERT INTO civic.disputes (work_order_id, photo_media_id, raised_by, reason, status,"
            " created_at) VALUES (:w, :p, gen_random_uuid(), 'r', 'OPEN',"
            " now() - make_interval(mins => :m)) RETURNING id",
            {"w": wo, "p": photo, "m": minutes},
        )
        ids.append((UUID(str(rows[0].id)), t, wo, initial, done, photo))
    queries = SqlDisputeQueries(civic)

    first = await queries.page(DisputeStatus.OPEN, limit=2, after=None)
    assert [r.dispute.id for r in first] == [ids[2][0], ids[1][0]]  # newest first
    row = first[0]
    assert (row.ticket.id, row.dispute.work_order_id, row.crew_id, row.photo_media_id) == (
        ids[2][1],
        ids[2][2],
        1,
        ids[2][5],
    )
    assert row.ticket.status is TicketStatus.DISPUTED_ESCALATED
    assert (row.ticket.landmark_text, row.ticket.upvote_count) == ("gate 3", 2)
    assert row.ticket.location.lat == pytest.approx(30.0444)
    after = CursorKey(first[-1].dispute.created_at, first[-1].dispute.id)
    rest = await queries.page(DisputeStatus.OPEN, limit=2, after=after)
    assert [r.dispute.id for r in rest] == [ids[0][0]]
    assert await queries.page(DisputeStatus.ACCEPTED, limit=5, after=None) == []

    _, t, wo, initial, done, photo = ids[2]
    other_wo = ids[1][2]
    photos = await queries.photos(ticket_ids=[t], work_order_ids=[wo], photo_ids=[photo])
    assert {(p.id, p.media_type) for p in photos} == {
        (initial, MediaType.INITIAL),
        (done, MediaType.COMPLETION),
        (photo, MediaType.DISPUTE),
    }
    assert other_wo not in {p.work_order_id for p in photos}
    assert await queries.photos(ticket_ids=[], work_order_ids=[], photo_ids=[]) == []


# ---------------------------------------------------------------- SqlAutoCloseQueries
AFTER_S = 72 * 3600


async def test_auto_close_threshold_boundary(admin: AsyncEngine, civic: AsyncEngine) -> None:
    young = await ticket(admin, resolved_ago=timedelta(hours=71, minutes=59))
    old = await ticket(admin, resolved_ago=timedelta(hours=72, minutes=1))
    older = await ticket(admin, resolved_ago=timedelta(hours=80))
    await ticket(admin, "CLOSED_VERIFIED", resolved_ago=timedelta(hours=90))
    due = await SqlAutoCloseQueries(civic).due(after_s=AFTER_S, limit=200)
    assert due == [older, old]  # oldest first
    assert young not in due


async def test_auto_close_takes_at_most_limit(admin: AsyncEngine, civic: AsyncEngine) -> None:
    await sql(
        admin,
        """
        INSERT INTO civic.tickets (intake_receipt_id, reporter_id, category_id, status, location,
                                   resolved_at)
        SELECT gen_random_uuid(), gen_random_uuid(), 1, 'RESOLVED',
               ST_SetSRID(ST_MakePoint(31.2357, 30.0444), 4326)::geography,
               now() - interval '100 hours' + make_interval(secs => g)
        FROM generate_series(1, 201) AS g
        """,
    )
    due = await SqlAutoCloseQueries(civic).due(after_s=AFTER_S, limit=200)
    assert len(due) == 200


# ---------------------------------------------------------------- SqlViewRefresher
async def test_refresh_both_views_as_civic_svc(admin: AsyncEngine, civic: AsyncEngine) -> None:
    t = await ticket(admin)
    wo = await work_order(admin, t)
    await sql(
        admin,
        "INSERT INTO civic.ticket_status_history (ticket_id, from_status, to_status, actor_role)"
        " VALUES (:t, 'IN_PROGRESS', 'RESOLVED', 'WORKER')",
        {"t": t},
    )
    open_one = await ticket(admin, "SUBMITTED")
    refresher = SqlViewRefresher(civic)
    for view in VIEWS:
        await refresher.refresh(view)
    response = await sql(admin, "SELECT work_order_id FROM civic.mv_response_times")
    assert wo in [r.work_order_id for r in response]
    heat = await sql(admin, "SELECT sum(open_count) AS n FROM civic.mv_defect_heatmap")
    assert heat[0].n >= 2  # the RESOLVED and the SUBMITTED ticket are both "open" on the map
    assert open_one
    for view in VIEWS:  # a second CONCURRENTLY refresh (needs the unique indexes) also works
        await refresher.refresh(view)


async def test_refresh_refuses_an_unknown_view(civic: AsyncEngine) -> None:
    with pytest.raises(ValueError, match="unknown"):
        await SqlViewRefresher(civic).refresh("tickets; DROP TABLE x")
