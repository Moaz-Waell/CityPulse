"""P5-01 R5: ``SqlTicketTx`` / ``SqlUnitOfWork`` on real PostGIS, as ``civic_svc``.

Fixture rows go in with the admin login; the code under test runs as the service login.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool

from civic.adapters.workflow_repository import SqlTicketTx, SqlUnitOfWork
from civic.domain.access import DISPATCHER, MANAGER, WORKER
from civic.domain.ticket_state_machine import SYSTEM, Action, InvalidTransition, plan
from civic.domain.tickets import TicketSource, TicketStatus
from civic.domain.workflow import Actor, LockedTicket, Subscriber, TicketTx, UnitOfWork

ADMIN = "postgres"
LAT, LNG = 30.0444, 31.2357


@pytest.fixture
async def engines(seeded: Any) -> AsyncIterator[tuple[AsyncEngine, AsyncEngine]]:
    admin = create_async_engine(seeded.url(ADMIN), poolclass=NullPool)
    civic = create_async_engine(seeded.url("civic_svc"), poolclass=NullPool, hide_parameters=True)
    yield admin, civic
    await admin.dispose()
    await civic.dispose()


@pytest.fixture
def admin(engines: tuple[AsyncEngine, AsyncEngine]) -> AsyncEngine:
    return engines[0]


@pytest.fixture
def uow(engines: tuple[AsyncEngine, AsyncEngine]) -> SqlUnitOfWork[SqlTicketTx]:
    return SqlUnitOfWork(engines[1])


async def _sql(engine: AsyncEngine, sql: str, params: dict[str, Any] | None = None) -> list[Any]:
    async with engine.begin() as conn:
        result = await conn.execute(text(sql), params or {})
        return list(result.all()) if result.returns_rows else []


async def _ticket(
    admin: AsyncEngine, status: str = "SUBMITTED", *, reporter: UUID | None = None
) -> UUID:
    reporter = reporter or uuid4()
    rows = await _sql(
        admin,
        """
        INSERT INTO civic.tickets (intake_receipt_id, reporter_id, category_id, zone_id, status,
                                   location, resolved_at)
        VALUES (gen_random_uuid(), :reporter, 1, NULL, CAST(:status AS civic.ticket_status),
                ST_SetSRID(ST_MakePoint(:lng, :lat), 4326)::geography,
                CASE WHEN :status IN ('RESOLVED', 'DISPUTED_ESCALATED') THEN now() END)
        RETURNING id
        """,
        {"reporter": reporter, "status": status, "lat": LAT, "lng": LNG},
    )
    ticket_id: UUID = rows[0].id
    await _sql(
        admin,
        "INSERT INTO civic.ticket_subscribers (ticket_id, user_id, source)"
        " VALUES (:t, :u, 'REPORTER')",
        {"t": ticket_id, "u": reporter},
    )
    return ticket_id


async def _row(admin: AsyncEngine, ticket_id: UUID) -> Any:
    return (
        await _sql(
            admin,
            "SELECT status::text AS status, resolved_at, closed_at, updated_at, created_at"
            " FROM civic.tickets WHERE id = :t",
            {"t": ticket_id},
        )
    )[0]


async def _history(admin: AsyncEngine, ticket_id: UUID) -> list[Any]:
    return await _sql(
        admin,
        "SELECT from_status::text AS f, to_status::text AS t, actor_id, actor_role, reason"
        " FROM civic.ticket_status_history WHERE ticket_id = :t ORDER BY id",
        {"t": ticket_id},
    )


async def test_lock_reads_the_ticket_and_none_for_unknown(
    admin: AsyncEngine, uow: SqlUnitOfWork[SqlTicketTx]
) -> None:
    reporter = uuid4()
    ticket_id = await _ticket(admin, reporter=reporter)
    async with uow.begin() as tx:
        ticket = await tx.lock(ticket_id)
        assert await tx.lock(uuid4()) is None
    assert ticket is not None
    assert ticket.id == ticket_id
    assert ticket.status is TicketStatus.SUBMITTED
    assert ticket.reporter_id == reporter
    assert ticket.category_id == 1
    assert ticket.zone_id is None
    assert ticket.location.lat == pytest.approx(LAT)
    assert ticket.location.lng == pytest.approx(LNG)
    assert ticket.resolved_at is None


async def test_legal_move_updates_and_writes_one_history_row(
    admin: AsyncEngine, uow: SqlUnitOfWork[SqlTicketTx]
) -> None:
    ticket_id = await _ticket(admin)
    staff = uuid4()
    async with uow.begin() as tx:
        ticket = await tx.lock(ticket_id)
        assert ticket is not None
        moved = await tx.move(
            ticket, plan(Action.TRIAGE, ticket.status, MANAGER), Actor(staff, MANAGER), "pothole"
        )
    assert moved.status is TicketStatus.TRIAGED
    row = await _row(admin, ticket_id)
    assert row.status == "TRIAGED"
    assert row.updated_at > row.created_at
    assert row.resolved_at is None
    assert row.closed_at is None
    assert [tuple(h) for h in await _history(admin, ticket_id)] == [
        ("SUBMITTED", "TRIAGED", staff, MANAGER, "pothole")
    ]


@pytest.mark.parametrize(
    ("start", "action", "role", "resolved", "closed"),
    [
        ("IN_PROGRESS", Action.COMPLETE, WORKER, True, False),
        ("TRIAGED", Action.REJECT, DISPATCHER, False, True),
        ("DISPUTED_ESCALATED", Action.ACCEPT_DISPUTE, MANAGER, False, False),
        ("DISPUTED_ESCALATED", Action.REJECT_DISPUTE, MANAGER, True, True),
    ],
)
async def test_move_sets_and_clears_timestamps(
    admin: AsyncEngine,
    uow: SqlUnitOfWork[SqlTicketTx],
    start: str,
    action: Action,
    role: str,
    resolved: bool,
    closed: bool,
) -> None:
    ticket_id = await _ticket(admin, start)
    async with uow.begin() as tx:
        ticket = await tx.lock(ticket_id)
        assert ticket is not None
        moved = await tx.move(ticket, plan(action, ticket.status, role), Actor(uuid4(), role), None)
    row = await _row(admin, ticket_id)
    assert (row.resolved_at is not None) is resolved  # ACCEPT_DISPUTE clears it
    assert (row.closed_at is not None) is closed
    assert moved.resolved_at == row.resolved_at


async def test_system_move_has_null_actor(
    admin: AsyncEngine, uow: SqlUnitOfWork[SqlTicketTx]
) -> None:
    ticket_id = await _ticket(admin, "RESOLVED")
    async with uow.begin() as tx:
        ticket = await tx.lock(ticket_id)
        assert ticket is not None
        await tx.move(
            ticket, plan(Action.AUTO_CLOSE, ticket.status, SYSTEM), Actor(None, SYSTEM), None
        )
        await tx.audit(Actor(None, SYSTEM), "TICKET_AUTO_CLOSED", "ticket", str(ticket_id), None)
    assert [tuple(h) for h in await _history(admin, ticket_id)] == [
        ("RESOLVED", "CLOSED_AUTO", None, "SYSTEM", None)
    ]
    audit = await _sql(
        admin,
        "SELECT actor_id, details FROM civic.audit_log WHERE target_id = :t",
        {"t": str(ticket_id)},
    )
    assert [tuple(a) for a in audit] == [(None, None)]


async def test_stale_expected_status_raises_with_the_actual_status(
    admin: AsyncEngine, uow: SqlUnitOfWork[SqlTicketTx]
) -> None:
    ticket_id = await _ticket(admin, "TRIAGED")
    async with uow.begin() as tx:
        ticket = await tx.lock(ticket_id)
        assert ticket is not None
        stale = LockedTicket(**{**_fields(ticket), "status": TicketStatus.SUBMITTED})
        with pytest.raises(InvalidTransition) as info:
            await tx.move(
                stale, plan(Action.TRIAGE, stale.status, MANAGER), Actor(uuid4(), MANAGER), None
            )
    assert info.value.current is TicketStatus.TRIAGED
    assert info.value.extensions == {"current_status": "TRIAGED"}
    assert (await _row(admin, ticket_id)).status == "TRIAGED"
    assert await _history(admin, ticket_id) == []


def _fields(ticket: LockedTicket) -> dict[str, Any]:
    return {name: getattr(ticket, name) for name in LockedTicket.__slots__}


async def test_exception_in_block_rolls_back(
    admin: AsyncEngine, uow: SqlUnitOfWork[SqlTicketTx]
) -> None:
    ticket_id = await _ticket(admin)
    with pytest.raises(RuntimeError):
        await _move_then_fail(uow, ticket_id)
    assert (await _row(admin, ticket_id)).status == "SUBMITTED"
    assert await _history(admin, ticket_id) == []


async def _move_then_fail(uow: SqlUnitOfWork[SqlTicketTx], ticket_id: UUID) -> None:
    async with uow.begin() as tx:
        ticket = await tx.lock(ticket_id)
        assert ticket is not None
        await tx.move(
            ticket, plan(Action.TRIAGE, ticket.status, MANAGER), Actor(uuid4(), MANAGER), None
        )
        raise RuntimeError("a later statement failed")


async def _triage(uow: SqlUnitOfWork[SqlTicketTx], ticket_id: UUID) -> LockedTicket:
    """The use-case pattern: lock → plan → move."""
    async with uow.begin() as tx:
        ticket = await tx.lock(ticket_id)
        assert ticket is not None
        transition = plan(Action.TRIAGE, ticket.status, MANAGER)
        await asyncio.sleep(0.05)  # widen the window
        return await tx.move(ticket, transition, Actor(uuid4(), MANAGER), None)


async def test_two_concurrent_moves_exactly_one_wins(
    admin: AsyncEngine, uow: SqlUnitOfWork[SqlTicketTx]
) -> None:
    ticket_id = await _ticket(admin)
    results = await asyncio.gather(
        _triage(uow, ticket_id), _triage(uow, ticket_id), return_exceptions=True
    )
    wins = [r for r in results if isinstance(r, LockedTicket)]
    losses = [r for r in results if isinstance(r, InvalidTransition)]
    assert len(wins) == 1, results
    assert len(losses) == 1, results
    assert losses[0].current is TicketStatus.TRIAGED
    assert len(await _history(admin, ticket_id)) == 1


async def test_guarded_update_alone_serialises_a_racing_move(
    admin: AsyncEngine, uow: SqlUnitOfWork[SqlTicketTx]
) -> None:
    """B moves from a stale read without locking: it waits for A's row lock, then 0 rows."""
    ticket_id = await _ticket(admin)
    a_moved = asyncio.Event()

    async def a() -> LockedTicket:
        async with uow.begin() as tx:
            ticket = await tx.lock(ticket_id)
            assert ticket is not None
            moved = await tx.move(
                ticket, plan(Action.TRIAGE, ticket.status, MANAGER), Actor(uuid4(), MANAGER), None
            )
            a_moved.set()
            await asyncio.sleep(0.3)  # B is now blocked on the row lock
            return moved

    async def b(stale: LockedTicket) -> LockedTicket:
        await a_moved.wait()
        async with uow.begin() as tx:
            return await tx.move(
                stale, plan(Action.REJECT, stale.status, MANAGER), Actor(uuid4(), MANAGER), "dup"
            )

    async with uow.begin() as tx:
        snapshot = await tx.lock(ticket_id)
    assert snapshot is not None
    results = await asyncio.gather(a(), b(snapshot), return_exceptions=True)
    assert isinstance(results[0], LockedTicket)
    assert isinstance(results[1], InvalidTransition)
    assert results[1].current is TicketStatus.TRIAGED
    assert (await _row(admin, ticket_id)).status == "TRIAGED"
    assert len(await _history(admin, ticket_id)) == 1


async def test_subscribers_in_join_order(
    admin: AsyncEngine, uow: SqlUnitOfWork[SqlTicketTx]
) -> None:
    reporter, upvoter = uuid4(), uuid4()
    ticket_id = await _ticket(admin, reporter=reporter)
    await _sql(
        admin,
        "INSERT INTO civic.ticket_subscribers (ticket_id, user_id, source, created_at)"
        " VALUES (:t, :u, 'UPVOTE', now() + interval '1 second')",
        {"t": ticket_id, "u": upvoter},
    )
    async with uow.begin() as tx:
        subs = await tx.subscribers(ticket_id)
        assert await tx.subscribers(uuid4()) == []
    assert subs == [
        Subscriber(reporter, TicketSource.REPORTER),
        Subscriber(upvoter, TicketSource.UPVOTE),
    ]


async def test_audit_writes_jsonb_details(
    admin: AsyncEngine, uow: SqlUnitOfWork[SqlTicketTx]
) -> None:
    staff, target = uuid4(), uuid4()
    async with uow.begin() as tx:
        await tx.audit(
            Actor(staff, MANAGER),
            "TICKET_REASSIGNED",
            "ticket",
            str(target),
            {"from_crew_id": 1, "to_crew_id": 5},
        )
    rows = await _sql(
        admin,
        "SELECT actor_id, action, target_type, details FROM civic.audit_log WHERE target_id = :t",
        {"t": str(target)},
    )
    assert [tuple(r) for r in rows] == [
        (staff, "TICKET_REASSIGNED", "ticket", {"from_crew_id": 1, "to_crew_id": 5})
    ]


class CountingTx(SqlTicketTx):
    """A later task's extension (§20.1): more statements on the same connection."""

    async def open_work_orders(self, ticket_id: UUID) -> int:
        row = (
            await self.conn.execute(
                text("SELECT count(*) AS n FROM civic.work_orders WHERE ticket_id = :t"),
                {"t": ticket_id},
            )
        ).one()
        return int(row.n)


async def test_subclass_is_wired_through_the_tx_factory(
    admin: AsyncEngine, engines: tuple[AsyncEngine, AsyncEngine]
) -> None:
    ticket_id = await _ticket(admin)
    uow: UnitOfWork[CountingTx] = SqlUnitOfWork(engines[1], CountingTx)
    async with uow.begin() as tx:
        port: TicketTx = tx  # still the kernel port
        assert isinstance(tx, CountingTx)
        assert await tx.open_work_orders(ticket_id) == 0
        assert await port.lock(ticket_id) is not None
