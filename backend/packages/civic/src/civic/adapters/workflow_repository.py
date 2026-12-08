"""PostgreSQL side of the workflow kernel (architecture.md §20.1).

:class:`SqlUnitOfWork` opens **one** connection per transaction at **READ COMMITTED** (set
explicitly, as the intake worker does), begins, and yields a :class:`SqlTicketTx`. The block
commits when it ends normally and rolls back when it raises.

:class:`SqlTicketTx` is the only code that writes ``civic.tickets.status``:

* :meth:`~SqlTicketTx.lock`: ``SELECT … FOR UPDATE`` (serialises with the intake merge guard, §18).
* :meth:`~SqlTicketTx.move`: one guarded ``UPDATE … WHERE id = :id AND status = :expected
  RETURNING …``; 0 rows → :class:`~civic.domain.ticket_state_machine.InvalidTransition` with the
  status actually stored; then one ``ticket_status_history`` row.
* :meth:`~SqlTicketTx.subscribers`, :meth:`~SqlTicketTx.audit` (``civic.audit_log``).

Extension (§20.1): subclass :class:`SqlTicketTx` in your own module, use :attr:`SqlTicketTx.conn`
for extra statements in the same transaction, and wire ``SqlUnitOfWork(engine, YourTx)``.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator, Callable, Mapping
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from civic.domain.geo import LatLng
from civic.domain.ticket_state_machine import InvalidTransition, Transition
from civic.domain.tickets import TicketSource, TicketStatus
from civic.domain.workflow import Actor, LockedTicket, Subscriber

ISOLATION_LEVEL = "READ COMMITTED"

_RETURNING = """
    id, status::text AS status, reporter_id, category_id, zone_id,
    ST_Y(location::geometry) AS lat, ST_X(location::geometry) AS lng, resolved_at
"""

LOCK_SQL = text(
    f"SELECT {_RETURNING} FROM civic.tickets WHERE id = :id FOR UPDATE"  # noqa: S608 - constant
)

STATUS_SQL = text("SELECT status::text AS status FROM civic.tickets WHERE id = :id")

HISTORY_SQL = text(
    """
    INSERT INTO civic.ticket_status_history (ticket_id, from_status, to_status, actor_id,
                                             actor_role, reason)
    VALUES (:ticket_id, CAST(:from_status AS civic.ticket_status),
            CAST(:to_status AS civic.ticket_status), :actor_id, :actor_role, :reason)
    """
)

SUBSCRIBERS_SQL = text(
    """
    SELECT user_id, source::text AS source FROM civic.ticket_subscribers
    WHERE ticket_id = :ticket_id ORDER BY created_at, user_id
    """
)

AUDIT_SQL = text(
    """
    INSERT INTO civic.audit_log (actor_id, action, target_type, target_id, details)
    VALUES (:actor_id, :action, :target_type, :target_id, CAST(:details AS jsonb))
    """
)


def _move_sql(transition: Transition) -> Any:
    """The guarded ``UPDATE``; the optional ``SET`` parts come from the transition's flags."""
    sets = ["status = CAST(:to_status AS civic.ticket_status)", "updated_at = now()"]
    if transition.sets_resolved_at:
        sets.append("resolved_at = now()")
    if transition.clears_resolved_at:
        sets.append("resolved_at = NULL")
    if transition.sets_closed_at:
        sets.append("closed_at = now()")
    # SET parts are constants and every value is bound.
    sql = f"UPDATE civic.tickets SET {', '.join(sets)} WHERE id = :id"  # noqa: S608
    sql += " AND status = CAST(:expected AS civic.ticket_status)"
    return text(sql + f" RETURNING {_RETURNING}")


def _ticket(row: Any) -> LockedTicket:
    return LockedTicket(
        id=_uuid(row.id),
        status=TicketStatus(row.status),
        reporter_id=_uuid(row.reporter_id),
        category_id=int(row.category_id),
        zone_id=None if row.zone_id is None else int(row.zone_id),
        location=LatLng(lat=float(row.lat), lng=float(row.lng)),
        resolved_at=row.resolved_at,
    )


def _uuid(value: Any) -> UUID:
    return value if isinstance(value, UUID) else UUID(str(value))


class SqlTicketTx:
    """:class:`civic.domain.workflow.TicketTx` on one open connection (inside a transaction)."""

    def __init__(self, conn: AsyncConnection) -> None:
        self._conn = conn

    @property
    def conn(self) -> AsyncConnection:
        """The transaction's connection, for statements a subclass adds."""
        return self._conn

    async def lock(self, ticket_id: UUID) -> LockedTicket | None:
        row = (await self._conn.execute(LOCK_SQL, {"id": ticket_id})).first()
        return None if row is None else _ticket(row)

    async def move(
        self, ticket: LockedTicket, transition: Transition, actor: Actor, reason: str | None
    ) -> LockedTicket:
        row = (
            await self._conn.execute(
                _move_sql(transition),
                {
                    "id": ticket.id,
                    "to_status": transition.to_status.value,
                    "expected": transition.from_status.value,
                },
            )
        ).first()
        if row is None:
            actual = (await self._conn.execute(STATUS_SQL, {"id": ticket.id})).first()
            raise InvalidTransition(
                transition.from_status if actual is None else TicketStatus(actual.status)
            )
        await self._conn.execute(
            HISTORY_SQL,
            {
                "ticket_id": ticket.id,
                "from_status": transition.from_status.value,
                "to_status": transition.to_status.value,
                "actor_id": actor.user_id,
                "actor_role": actor.role,
                "reason": reason,
            },
        )
        return _ticket(row)

    async def subscribers(self, ticket_id: UUID) -> list[Subscriber]:
        rows = (await self._conn.execute(SUBSCRIBERS_SQL, {"ticket_id": ticket_id})).all()
        return [Subscriber(_uuid(r.user_id), TicketSource(r.source)) for r in rows]

    async def audit(
        self,
        actor: Actor,
        action: str,
        target_type: str,
        target_id: str,
        details: Mapping[str, Any] | None,
    ) -> None:
        await self._conn.execute(
            AUDIT_SQL,
            {
                "actor_id": actor.user_id,
                "action": action,
                "target_type": target_type,
                "target_id": target_id,
                "details": None if details is None else json.dumps(dict(details), default=str),
            },
        )


class SqlUnitOfWork[TxT: SqlTicketTx = SqlTicketTx]:
    """:class:`civic.domain.workflow.UnitOfWork`: one connection + transaction per ``begin()``."""

    def __init__(
        self,
        engine: AsyncEngine,
        tx_factory: Callable[[AsyncConnection], TxT] = SqlTicketTx,  # type: ignore[assignment]
    ) -> None:
        self._engine = engine
        self._tx_factory = tx_factory

    def begin(self) -> AbstractAsyncContextManager[TxT]:
        return self._transaction()

    @asynccontextmanager
    async def _transaction(self) -> AsyncIterator[TxT]:
        """COMMIT when the block ends normally, ROLLBACK when it raises."""
        async with self._engine.connect() as conn:
            await conn.execution_options(isolation_level=ISOLATION_LEVEL)
            async with conn.begin():
                yield self._tx_factory(conn)


__all__ = ["ISOLATION_LEVEL", "SqlTicketTx", "SqlUnitOfWork"]
