"""PostgreSQL side of the ``civic.intake`` worker (architecture.md §17 "Worker", §3.A, ADR-003).

:meth:`SqlIntakeRepository.transaction` opens one connection at **READ COMMITTED** (set
explicitly), begins, and takes ``pg_advisory_xact_lock`` on every key, one statement each, in
the given order, **before** any read: under READ COMMITTED every later statement gets a fresh
snapshot, so the 30 m query sees what the previous lock holder committed. The locks are released
at COMMIT or ROLLBACK.

Inside the transaction:

* :meth:`merge`: ``UPDATE tickets … WHERE status IN (open) RETURNING`` first (0 rows → False,
  nothing written); subscriber ``UPVOTE`` ``ON CONFLICT (ticket_id, user_id) DO NOTHING`` and
  ``upvote_count + 1`` only when a row was inserted; photos ``INITIAL`` ``ON CONFLICT
  (storage_key) DO NOTHING``.
* dead-letter checks (``on_dead``, no schema change): :meth:`SqlIntakeRepository.ticket_with_media`
  and :meth:`SqlIntakeRepository.is_subscribed` find a committed merge.
* :meth:`insert_ticket`: ``tickets`` ``ON CONFLICT (intake_receipt_id) DO NOTHING RETURNING id``
  (no row → None, nothing else written); else ``REPORTER`` subscriber, history
  ``NULL → SUBMITTED`` (actor = reporter, ``CITIZEN``), photos.

Bound values never reach logs (the worker pool uses ``hide_parameters``).
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from civic.adapters.geo_queries import find_open_nearby
from civic.domain.dedup import LinkedMedia, NewTicket, UpvoteTarget
from civic.domain.geo import NearbyRow
from civic.domain.tickets import OPEN_STATUSES, MediaType, TicketSource, TicketStatus

ISOLATION_LEVEL = "READ COMMITTED"
#: ``actor_role`` of the history row a citizen's report creates.
CITIZEN = "CITIZEN"

# Constants of the domain (never user input), inlined like geo_queries; every value is bound.
_OPEN = ", ".join(f"'{s.value}'" for s in OPEN_STATUSES)
_POINT = "ST_SetSRID(ST_MakePoint(:lng, :lat), 4326)::geography"

LOCK_SQL = text("SELECT pg_advisory_xact_lock(CAST(:key AS bigint))")

TICKET_FOR_RECEIPT_SQL = text("SELECT id FROM civic.tickets WHERE intake_receipt_id = :receipt_id")

TICKET_WITH_MEDIA_SQL = text(
    """
    SELECT m.ticket_id, t.intake_receipt_id
    FROM civic.ticket_media m JOIN civic.tickets t ON t.id = m.ticket_id
    WHERE m.storage_key = ANY(CAST(:keys AS text[]))
    ORDER BY m.created_at, m.ticket_id
    LIMIT 1
    """
)

IS_SUBSCRIBED_SQL = text(
    "SELECT 1 FROM civic.ticket_subscribers WHERE ticket_id = :ticket_id AND user_id = :user_id"
)

CATEGORY_ACTIVE_SQL = text(
    """
    SELECT c.is_active AND d.is_active AS active
    FROM civic.categories c JOIN civic.departments d ON d.id = c.department_id
    WHERE c.id = :category_id
    """
)

_TARGET = "SELECT id, category_id, status::text AS status FROM civic.tickets WHERE id = :ticket_id"
TARGET_SQL = text(_TARGET)
TARGET_FOR_UPDATE_SQL = text(_TARGET + " FOR UPDATE")

TOUCH_OPEN_SQL = text(
    f"""
    UPDATE civic.tickets SET updated_at = now()
    WHERE id = :ticket_id AND status IN ({_OPEN})
    RETURNING id
    """  # noqa: S608 - _OPEN is built from an enum
)

INSERT_SUBSCRIBER_SQL = text(
    """
    INSERT INTO civic.ticket_subscribers (ticket_id, user_id, source)
    VALUES (:ticket_id, :user_id, CAST(:source AS civic.subscriber_source))
    ON CONFLICT (ticket_id, user_id) DO NOTHING
    RETURNING 1
    """
)

COUNT_UPVOTE_SQL = text(
    "UPDATE civic.tickets SET upvote_count = upvote_count + 1 WHERE id = :ticket_id"
)

INSERT_MEDIA_SQL = text(
    f"""
    INSERT INTO civic.ticket_media (ticket_id, media_type, storage_key, uploaded_by)
    VALUES (:ticket_id, '{MediaType.INITIAL.value}', :storage_key, :uploaded_by)
    ON CONFLICT (storage_key) DO NOTHING
    """  # noqa: S608 - enum constant
)

INSERT_TICKET_SQL = text(
    f"""
    INSERT INTO civic.tickets
      (intake_receipt_id, reporter_id, category_id, zone_id, status, location,
       landmark_text, upvote_count)
    VALUES (
      :receipt_id, :reporter_id, :category_id,
      (SELECT z.id FROM civic.zones z
        WHERE z.is_active AND ST_Covers(z.boundary, {_POINT})
        ORDER BY z.id LIMIT 1),
      '{TicketStatus.SUBMITTED.value}', {_POINT}, :landmark_text, 0
    )
    ON CONFLICT (intake_receipt_id) DO NOTHING
    RETURNING id
    """  # noqa: S608 - enum constant; every value is bound
)

INSERT_HISTORY_SQL = text(
    f"""
    INSERT INTO civic.ticket_status_history
      (ticket_id, from_status, to_status, actor_id, actor_role)
    VALUES (:ticket_id, NULL, '{TicketStatus.SUBMITTED.value}', :actor_id, :actor_role)
    """  # noqa: S608 - enum constant
)


def _uuid(value: Any) -> UUID:
    return value if isinstance(value, UUID) else UUID(str(value))


async def _ticket_for_receipt(conn: AsyncConnection, receipt_id: UUID) -> UUID | None:
    value = (await conn.execute(TICKET_FOR_RECEIPT_SQL, {"receipt_id": receipt_id})).scalar()
    return None if value is None else _uuid(value)


async def _target(
    conn: AsyncConnection, ticket_id: UUID, *, for_update: bool
) -> UpvoteTarget | None:
    sql = TARGET_FOR_UPDATE_SQL if for_update else TARGET_SQL
    row = (await conn.execute(sql, {"ticket_id": ticket_id})).first()
    if row is None:
        return None
    return UpvoteTarget(
        ticket_id=_uuid(row.id), category_id=int(row.category_id), status=row.status
    )


class SqlIntakeTransaction:
    """:class:`civic.domain.dedup.IntakeTransaction` on one connection inside ``BEGIN``."""

    def __init__(self, conn: AsyncConnection) -> None:
        self._conn = conn

    async def ticket_for_receipt(self, receipt_id: UUID) -> UUID | None:
        return await _ticket_for_receipt(self._conn, receipt_id)

    async def lock_target(self, ticket_id: UUID) -> UpvoteTarget | None:
        return await _target(self._conn, ticket_id, for_update=True)

    async def find_open_nearby(
        self, *, lat: float, lng: float, category_id: int
    ) -> NearbyRow | None:
        return await find_open_nearby(self._conn, lat=lat, lng=lng, category_id=category_id)

    async def merge(self, ticket_id: UUID, *, user_id: UUID, media_keys: Sequence[str]) -> bool:
        touched = (await self._conn.execute(TOUCH_OPEN_SQL, {"ticket_id": ticket_id})).first()
        if touched is None:
            return False
        inserted = (
            await self._conn.execute(
                INSERT_SUBSCRIBER_SQL,
                {"ticket_id": ticket_id, "user_id": user_id, "source": TicketSource.UPVOTE.value},
            )
        ).first()
        if inserted is not None:
            await self._conn.execute(COUNT_UPVOTE_SQL, {"ticket_id": ticket_id})
        await self._link_media(ticket_id, user_id, media_keys)
        return True

    async def insert_ticket(self, ticket: NewTicket) -> UUID | None:
        new_id = (
            await self._conn.execute(
                INSERT_TICKET_SQL,
                {
                    "receipt_id": ticket.receipt_id,
                    "reporter_id": ticket.reporter_id,
                    "category_id": ticket.category_id,
                    "lat": ticket.lat,
                    "lng": ticket.lng,
                    "landmark_text": ticket.landmark_text,
                },
            )
        ).scalar()
        if new_id is None:
            return None
        ticket_id = _uuid(new_id)
        await self._conn.execute(
            INSERT_SUBSCRIBER_SQL,
            {
                "ticket_id": ticket_id,
                "user_id": ticket.reporter_id,
                "source": TicketSource.REPORTER.value,
            },
        )
        await self._conn.execute(
            INSERT_HISTORY_SQL,
            {"ticket_id": ticket_id, "actor_id": ticket.reporter_id, "actor_role": CITIZEN},
        )
        await self._link_media(ticket_id, ticket.reporter_id, ticket.media_keys)
        return ticket_id

    async def _link_media(self, ticket_id: UUID, user_id: UUID, keys: Sequence[str]) -> None:
        if keys:
            await self._conn.execute(
                INSERT_MEDIA_SQL,
                [{"ticket_id": ticket_id, "storage_key": k, "uploaded_by": user_id} for k in keys],
            )


class SqlIntakeRepository:
    """:class:`civic.domain.dedup.IntakeRepository` on the worker's ``civic_svc`` pool."""

    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def ticket_for_receipt(self, receipt_id: UUID) -> UUID | None:
        async with self._engine.connect() as conn:
            return await _ticket_for_receipt(conn, receipt_id)

    async def ticket_with_media(self, media_keys: Sequence[str]) -> LinkedMedia | None:
        if not media_keys:
            return None
        async with self._engine.connect() as conn:
            row = (await conn.execute(TICKET_WITH_MEDIA_SQL, {"keys": list(media_keys)})).first()
        if row is None:
            return None
        return LinkedMedia(_uuid(row.ticket_id), _uuid(row.intake_receipt_id))

    async def is_subscribed(self, ticket_id: UUID, user_id: UUID) -> bool:
        async with self._engine.connect() as conn:
            row = (
                await conn.execute(IS_SUBSCRIBED_SQL, {"ticket_id": ticket_id, "user_id": user_id})
            ).first()
        return row is not None

    async def category_active(self, category_id: int) -> bool:
        """Category and its department active. An unknown category counts as inactive."""
        async with self._engine.connect() as conn:
            row = (await conn.execute(CATEGORY_ACTIVE_SQL, {"category_id": category_id})).first()
        return bool(row is not None and row.active)

    async def upvote_target(self, ticket_id: UUID) -> UpvoteTarget | None:
        async with self._engine.connect() as conn:
            return await _target(conn, ticket_id, for_update=False)

    @asynccontextmanager
    async def transaction(self, lock_keys: Sequence[int]) -> AsyncIterator[SqlIntakeTransaction]:
        """COMMIT when the block ends normally, ROLLBACK when it raises."""
        async with self._engine.connect() as conn:
            await conn.execution_options(isolation_level=ISOLATION_LEVEL)
            async with conn.begin():
                for key in lock_keys:
                    await conn.execute(LOCK_SQL, {"key": key})
                yield SqlIntakeTransaction(conn)


__all__ = ["ISOLATION_LEVEL", "SqlIntakeRepository", "SqlIntakeTransaction"]
