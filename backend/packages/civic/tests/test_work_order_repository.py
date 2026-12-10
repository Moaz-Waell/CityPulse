"""P5-01: ``SqlAssignmentTx`` / ``SqlWorkOrderQueries`` on real PostGIS, as ``civic_svc``.

Points are built with ``ST_Project`` (geodesic), never with degree arithmetic (CLAUDE.md §13).
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool

from civic.adapters.work_order_repository import SqlAssignmentTx, SqlWorkOrderQueries
from civic.adapters.workflow_repository import SqlUnitOfWork
from civic.domain.access import ACTIVE_WORK_ORDER_EXISTS, MANAGER, ConflictError
from civic.domain.assignment_service import AssignmentService
from civic.domain.geo import LatLng
from civic.domain.media import new_media_key
from civic.domain.tickets import TicketStatus
from civic.domain.work_orders import (
    ActiveWorkOrderConflict,
    Severity,
    WorkOrderStatus,
    WorkOrderView,
)
from civic_workflow_fakes import RecordingNotifier, caller

ADMIN = "postgres"
PIN = LatLng(30.0444, 31.2357)
OMAR = UUID("7c1a0000-0000-4000-8000-000000000004")  # crew 1 (seed)
TAREK = UUID("7c1a0000-0000-4000-8000-000000000008")  # crew 5 (seed)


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
def uow(engines: tuple[AsyncEngine, AsyncEngine]) -> SqlUnitOfWork[SqlAssignmentTx]:
    return SqlUnitOfWork(engines[1], SqlAssignmentTx)


@pytest.fixture
def queries(engines: tuple[AsyncEngine, AsyncEngine]) -> SqlWorkOrderQueries:
    return SqlWorkOrderQueries(engines[1])


async def _sql(engine: AsyncEngine, sql: str, params: dict[str, Any] | None = None) -> list[Any]:
    async with engine.begin() as conn:
        result = await conn.execute(text(sql), params or {})
        return list(result.all()) if result.returns_rows else []


async def _ticket(
    admin: AsyncEngine, status: str = "SUBMITTED", *, at: LatLng = PIN, landmark: str | None = None
) -> UUID:
    rows = await _sql(
        admin,
        """
        INSERT INTO civic.tickets (intake_receipt_id, reporter_id, category_id, status, location,
                                   landmark_text)
        VALUES (gen_random_uuid(), gen_random_uuid(), 1, CAST(:s AS civic.ticket_status),
                ST_SetSRID(ST_MakePoint(:lng, :lat), 4326)::geography, :landmark)
        RETURNING id
        """,
        {"s": status, "lat": at.lat, "lng": at.lng, "landmark": landmark},
    )
    return UUID(str(rows[0].id))


async def _work_order(
    admin: AsyncEngine, ticket_id: UUID, crew_id: int, status: str = "ACTIVE"
) -> UUID:
    rows = await _sql(
        admin,
        "INSERT INTO civic.work_orders (ticket_id, crew_id, assigned_by, status)"
        " VALUES (:t, :c, gen_random_uuid(), CAST(:s AS civic.work_order_status)) RETURNING id",
        {"t": ticket_id, "c": crew_id, "s": status},
    )
    return UUID(str(rows[0].id))


async def _projected(admin: AsyncEngine, metres: float, azimuth: float = 90.0) -> LatLng:
    """A point ``metres`` from PIN, made by PostGIS (geodesic)."""
    row = (
        await _sql(
            admin,
            """
            SELECT ST_Y(p::geometry) AS lat, ST_X(p::geometry) AS lng FROM (
              SELECT ST_Project(ST_SetSRID(ST_MakePoint(:lng, :lat), 4326)::geography,
                                CAST(:m AS float8), radians(CAST(:az AS float8))) AS p) q
            """,
            {"lat": PIN.lat, "lng": PIN.lng, "m": metres, "az": azimuth},
        )
    )[0]
    return LatLng(float(row.lat), float(row.lng))


# ---------------------------------------------------------------- SqlAssignmentTx
@pytest.mark.parametrize("metres", [49.0, 51.0])
async def test_distance_is_geodesic(
    admin: AsyncEngine, uow: SqlUnitOfWork[SqlAssignmentTx], metres: float
) -> None:
    ticket_id = await _ticket(admin)
    point = await _projected(admin, metres)
    async with uow.begin() as tx:
        d = await tx.distance_m(ticket_id, point)
    assert d == pytest.approx(metres, abs=0.05)


async def test_crew_members_and_set_severity(
    admin: AsyncEngine, uow: SqlUnitOfWork[SqlAssignmentTx]
) -> None:
    ticket_id = await _ticket(admin)
    async with uow.begin() as tx:
        crew = await tx.crew(1)
        assert await tx.crew(404) is None
        assert await tx.crew_members(1) == [OMAR]
        assert await tx.is_crew_member(1, OMAR)
        assert not await tx.is_crew_member(5, OMAR)
        await tx.set_severity(ticket_id, Severity.HIGH)
    assert crew is not None
    assert (crew.id, crew.zone_id, crew.department_id, crew.is_active) == (1, 1, 1, True)
    rows = await _sql(
        admin, "SELECT severity::text AS s FROM civic.tickets WHERE id = :t", {"t": ticket_id}
    )
    assert rows[0].s == "HIGH"


async def test_second_active_insert_hits_the_partial_unique_index(
    admin: AsyncEngine, uow: SqlUnitOfWork[SqlAssignmentTx]
) -> None:
    ticket_id = await _ticket(admin)
    await _work_order(admin, ticket_id, 1)
    with pytest.raises(ActiveWorkOrderConflict):
        async with uow.begin() as tx:
            await tx.insert_work_order(ticket_id, 5, uuid4())


async def test_cancel_then_insert_reassigns(
    admin: AsyncEngine, uow: SqlUnitOfWork[SqlAssignmentTx]
) -> None:
    ticket_id = await _ticket(admin, "ASSIGNED")
    old = await _work_order(admin, ticket_id, 1)
    by = uuid4()
    async with uow.begin() as tx:
        assert await tx.lock(ticket_id) is not None
        current = await tx.active_work_order(ticket_id)
        assert current is not None
        assert current.id == old
        await tx.cancel_work_order(old)
        new = await tx.insert_work_order(ticket_id, 5, by)
    assert (new.crew_id, new.status, new.completed_at) == (5, WorkOrderStatus.ACTIVE, None)
    rows = await _sql(
        admin,
        "SELECT crew_id, status::text AS s, assigned_by FROM civic.work_orders"
        " WHERE ticket_id = :t ORDER BY assigned_at, status",
        {"t": ticket_id},
    )
    assert sorted((r.crew_id, r.s) for r in rows) == [(1, "CANCELLED"), (5, "ACTIVE")]


async def test_completion_photo_row_and_duplicate(
    admin: AsyncEngine, uow: SqlUnitOfWork[SqlAssignmentTx]
) -> None:
    ticket_id = await _ticket(admin, "IN_PROGRESS")
    wo = await _work_order(admin, ticket_id, 1)
    key = new_media_key(OMAR, uuid4())
    shot = datetime(2026, 12, 9, 9, 59, tzinfo=UTC)
    near = await _projected(admin, 10)
    async with uow.begin() as tx:
        assert await tx.insert_completion_photo(
            ticket_id=ticket_id,
            work_order_id=wo,
            media_key=key,
            location=near,
            captured_at=shot,
            uploaded_by=OMAR,
        )
        assert not await tx.insert_completion_photo(
            ticket_id=ticket_id,
            work_order_id=wo,
            media_key=key,
            location=near,
            captured_at=shot,
            uploaded_by=OMAR,
        )
        done = await tx.complete_work_order(wo)
    assert done.status is WorkOrderStatus.COMPLETED
    assert done.completed_at is not None
    rows = await _sql(
        admin,
        "SELECT media_type::text AS m, work_order_id, captured_at, uploaded_by,"
        " ST_Distance(capture_location, (SELECT location FROM civic.tickets WHERE id = :t)) AS d"
        " FROM civic.ticket_media WHERE ticket_id = :t",
        {"t": ticket_id},
    )
    assert len(rows) == 1
    assert (rows[0].m, rows[0].work_order_id, rows[0].captured_at, rows[0].uploaded_by) == (
        "COMPLETION",
        wo,
        shot,
        OMAR,
    )
    assert rows[0].d == pytest.approx(10, abs=0.05)


# ---------------------------------------------------------------- SqlWorkOrderQueries
async def test_mine_orders_by_distance_or_assigned_at(
    admin: AsyncEngine, queries: SqlWorkOrderQueries
) -> None:
    far = await _ticket(admin, "ASSIGNED", at=await _projected(admin, 900), landmark="far")
    near = await _ticket(admin, "EN_ROUTE", at=await _projected(admin, 100), landmark="near")
    other_crew = await _ticket(admin, "ASSIGNED")
    cancelled = await _ticket(admin, "ASSIGNED")
    await _work_order(admin, far, 1)
    await asyncio.sleep(0.01)
    await _work_order(admin, near, 1)
    await _work_order(admin, other_crew, 5)
    await _work_order(admin, cancelled, 1, "CANCELLED")

    by_distance = await queries.mine(OMAR, PIN, limit=100)
    assert [i.work_order.ticket_id for i in by_distance] == [near, far]
    assert [i.landmark_text for i in by_distance] == ["near", "far"]
    assert by_distance[0].distance_m == pytest.approx(100, abs=0.1)
    assert by_distance[0].ticket_status is TicketStatus.EN_ROUTE

    by_time = await queries.mine(OMAR, None, limit=100)
    assert [i.work_order.ticket_id for i in by_time] == [far, near]
    assert [i.distance_m for i in by_time] == [None, None]
    assert await queries.mine(OMAR, None, limit=1) == by_time[:1]
    assert await queries.mine(uuid4(), PIN, limit=100) == []


async def test_list_crews_by_id(queries: SqlWorkOrderQueries) -> None:
    crews = await queries.list_crews()
    assert [c.id for c in crews] == [1, 2, 3, 4, 5]
    assert crews[0].name == "Downtown Roads Crew"


# ---------------------------------------------------------------- races through the use case
async def test_parallel_assignment_of_the_same_crew_one_wins(
    admin: AsyncEngine, uow: SqlUnitOfWork[SqlAssignmentTx]
) -> None:
    ticket_id = await _ticket(admin)
    service = AssignmentService(uow, None, RecordingNotifier())  # type: ignore[arg-type]
    results = await asyncio.gather(
        service.assign(caller(MANAGER), ticket_id, 1),
        service.assign(caller(MANAGER), ticket_id, 1),
        return_exceptions=True,
    )
    wins = [r for r in results if isinstance(r, WorkOrderView)]
    losses = [r for r in results if isinstance(r, ConflictError)]
    assert len(wins) == 1, results
    assert len(losses) == 1, results
    assert losses[0].code == ACTIVE_WORK_ORDER_EXISTS
    rows = await _sql(
        admin, "SELECT count(*) AS n FROM civic.work_orders WHERE ticket_id = :t", {"t": ticket_id}
    )
    assert rows[0].n == 1


async def test_unique_violation_maps_to_409_through_the_use_case(
    admin: AsyncEngine, uow: SqlUnitOfWork[SqlAssignmentTx]
) -> None:
    """A SUBMITTED ticket that already has an ACTIVE work order (inconsistent row): the INSERT
    hits ``uq_work_orders_ticket_id_active`` and the whole transaction rolls back."""
    ticket_id = await _ticket(admin)
    await _work_order(admin, ticket_id, 5)
    service = AssignmentService(uow, None, RecordingNotifier())  # type: ignore[arg-type]
    with pytest.raises(ConflictError) as info:
        await service.assign(caller(MANAGER), ticket_id, 1)
    assert info.value.code == ACTIVE_WORK_ORDER_EXISTS
    rows = await _sql(
        admin, "SELECT status::text AS s FROM civic.tickets WHERE id = :t", {"t": ticket_id}
    )
    assert rows[0].s == "SUBMITTED"
