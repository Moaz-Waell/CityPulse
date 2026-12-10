"""PostgreSQL side of citizen feedback, disputes and the two civic worker timers
(architecture.md §20.2, §20.4, §20.5).

* :class:`SqlFeedbackTx` extends the kernel's :class:`SqlTicketTx` (§20.1 extension rule) with the
  ratings / disputes / ``DISPUTE`` media statements; wire it with
  ``SqlUnitOfWork(engine, SqlFeedbackTx)``. Unique indexes answer races through
  ``ON CONFLICT … DO NOTHING RETURNING`` (no row → the use case's ``409`` / ``422``).
* :class:`SqlDisputeQueries` serves ``GET /disputes``: one query for the page, one for every
  photo of the page. ``raised_by`` / ``decided_by`` / ``reporter_id`` are never selected.
* :class:`SqlAutoCloseQueries` and :class:`SqlViewRefresher` are the worker timers' SQL
  (``civic.auto_close``, ``civic.refresh_views``) on the worker's ``civic_svc`` pool.
"""

from __future__ import annotations

from typing import Any, Final
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from civic.adapters.workflow_repository import SqlTicketTx
from civic.domain.feedback_service import (
    Dispute,
    DisputePhotoRow,
    DisputeRow,
    DisputeStatus,
    DisputeTicket,
)
from civic.domain.geo import LatLng
from civic.domain.ticket_reads import CursorKey
from civic.domain.tickets import MediaType, TicketStatus

_DISPUTE = (
    "d.id, d.work_order_id, d.status::text AS status, d.reason, d.created_at, d.decided_at,"
    " d.decision_reason"
)

RESOLVING_SQL = text(
    "SELECT id FROM civic.work_orders WHERE ticket_id = :ticket_id AND status = 'COMPLETED'"
    " ORDER BY completed_at DESC, id DESC LIMIT 1"
)
INSERT_RATING_SQL = text(
    """
    INSERT INTO civic.ratings (work_order_id, rated_by, speed_rating, quality_rating, comment)
    VALUES (:work_order_id, :rated_by, :speed, :quality, :comment)
    ON CONFLICT (work_order_id) DO NOTHING
    RETURNING id
    """
)
DISPUTE_EXISTS_SQL = text(
    "SELECT EXISTS (SELECT 1 FROM civic.disputes WHERE work_order_id = :work_order_id)"
)
INSERT_DISPUTE_PHOTO_SQL = text(
    """
    INSERT INTO civic.ticket_media (ticket_id, work_order_id, media_type, storage_key,
                                    uploaded_by)
    VALUES (:ticket_id, :work_order_id, 'DISPUTE', :key, :uploaded_by)
    ON CONFLICT (storage_key) DO NOTHING
    RETURNING id
    """
)
INSERT_DISPUTE_SQL = text(
    f"""
    INSERT INTO civic.disputes AS d (work_order_id, photo_media_id, raised_by, reason, status)
    VALUES (:work_order_id, :photo_media_id, :raised_by, :reason, 'OPEN')
    ON CONFLICT (work_order_id) DO NOTHING
    RETURNING {_DISPUTE}
    """  # noqa: S608 - column list constant
)
LOCK_DISPUTE_SQL = text(
    f"""
    SELECT {_DISPUTE}, w.ticket_id
    FROM civic.disputes d JOIN civic.work_orders w ON w.id = d.work_order_id
    WHERE d.id = :id
    FOR UPDATE OF d
    """  # noqa: S608 - column list constant
)
DECIDE_SQL = text(
    f"""
    UPDATE civic.disputes AS d
    SET status = CAST(:status AS civic.dispute_status), decided_by = :decided_by,
        decided_at = now(), decision_reason = :reason
    WHERE d.id = :id AND d.status = 'OPEN'
    RETURNING {_DISPUTE},
              (SELECT w.ticket_id FROM civic.work_orders w WHERE w.id = d.work_order_id)
              AS ticket_id
    """  # noqa: S608 - column list constant
)

_PAGE = f"""
    SELECT {_DISPUTE}, d.photo_media_id, w.crew_id, t.id AS ticket_id, t.category_id,
           t.status::text AS ticket_status, t.severity::text AS severity,
           ST_Y(t.location::geometry) AS lat, ST_X(t.location::geometry) AS lng,
           t.landmark_text, t.zone_id, t.upvote_count
    FROM civic.disputes d
    JOIN civic.work_orders w ON w.id = d.work_order_id
    JOIN civic.tickets t ON t.id = w.ticket_id
    WHERE d.status = CAST(:status AS civic.dispute_status) {{after}}
    ORDER BY d.created_at DESC, d.id DESC
    LIMIT :limit
"""  # noqa: S608 - fixed fragments only, every value is bound
PAGE_SQL = text(_PAGE.format(after=""))
PAGE_AFTER_SQL = text(_PAGE.format(after="AND (d.created_at, d.id) < (:after_at, :after_id)"))
PHOTOS_SQL = text(
    """
    SELECT id, ticket_id, work_order_id, media_type::text AS media_type, storage_key,
           captured_at, created_at
    FROM civic.ticket_media
    WHERE (media_type = 'INITIAL' AND ticket_id = ANY(CAST(:ticket_ids AS uuid[])))
       OR (media_type = 'COMPLETION' AND work_order_id = ANY(CAST(:work_order_ids AS uuid[])))
       OR id = ANY(CAST(:photo_ids AS uuid[]))
    ORDER BY created_at, id
    """
)

#: §20.5: RESOLVED longer than ``:after`` seconds, oldest first.
DUE_SQL = text(
    """
    SELECT id FROM civic.tickets
    WHERE status = 'RESOLVED'
      AND resolved_at < now() - make_interval(secs => CAST(:after AS float8))
    ORDER BY resolved_at, id
    LIMIT :limit
    """
)
#: The FR-14 views, refreshed in this order (§20.5).
VIEWS: Final = ("mv_defect_heatmap", "mv_response_times")
STATEMENT_TIMEOUT_SQL = text("SET LOCAL statement_timeout = '60s'")


def _uuid(value: Any) -> UUID:
    return value if isinstance(value, UUID) else UUID(str(value))


def _dispute(r: Any, ticket_id: UUID) -> Dispute:
    return Dispute(
        id=_uuid(r.id),
        ticket_id=ticket_id,
        work_order_id=_uuid(r.work_order_id),
        status=DisputeStatus(r.status),
        reason=str(r.reason),
        created_at=r.created_at,
        decided_at=r.decided_at,
        decision_reason=r.decision_reason,
    )


class SqlFeedbackTx(SqlTicketTx):
    """:class:`civic.domain.feedback_service.FeedbackTx` on the kernel transaction's connection."""

    async def resolving_work_order(self, ticket_id: UUID) -> UUID | None:
        row = (await self.conn.execute(RESOLVING_SQL, {"ticket_id": ticket_id})).first()
        return None if row is None else _uuid(row.id)

    async def insert_rating(
        self,
        *,
        work_order_id: UUID,
        rated_by: UUID,
        speed_rating: int,
        quality_rating: int,
        comment: str | None,
    ) -> bool:
        params = {
            "work_order_id": work_order_id,
            "rated_by": rated_by,
            "speed": speed_rating,
            "quality": quality_rating,
            "comment": comment,
        }
        return (await self.conn.execute(INSERT_RATING_SQL, params)).first() is not None

    async def dispute_exists(self, work_order_id: UUID) -> bool:
        params = {"work_order_id": work_order_id}
        return bool((await self.conn.execute(DISPUTE_EXISTS_SQL, params)).scalar())

    async def insert_dispute_photo(
        self, *, ticket_id: UUID, work_order_id: UUID, media_key: str, uploaded_by: UUID
    ) -> UUID | None:
        params = {
            "ticket_id": ticket_id,
            "work_order_id": work_order_id,
            "key": media_key,
            "uploaded_by": uploaded_by,
        }
        row = (await self.conn.execute(INSERT_DISPUTE_PHOTO_SQL, params)).first()
        return None if row is None else _uuid(row.id)

    async def insert_dispute(
        self,
        *,
        ticket_id: UUID,
        work_order_id: UUID,
        photo_media_id: UUID,
        raised_by: UUID,
        reason: str,
    ) -> Dispute | None:
        params = {
            "work_order_id": work_order_id,
            "photo_media_id": photo_media_id,
            "raised_by": raised_by,
            "reason": reason,
        }
        row = (await self.conn.execute(INSERT_DISPUTE_SQL, params)).first()
        return None if row is None else _dispute(row, ticket_id)

    async def lock_dispute(self, dispute_id: UUID) -> Dispute | None:
        row = (await self.conn.execute(LOCK_DISPUTE_SQL, {"id": dispute_id})).first()
        return None if row is None else _dispute(row, _uuid(row.ticket_id))

    async def decide_dispute(
        self, dispute_id: UUID, status: DisputeStatus, decided_by: UUID, reason: str
    ) -> Dispute:
        params = {
            "id": dispute_id,
            "status": status.value,
            "decided_by": decided_by,
            "reason": reason,
        }
        # Locked OPEN by the use case in this transaction, so exactly one row.
        row = (await self.conn.execute(DECIDE_SQL, params)).one()
        return _dispute(row, _uuid(row.ticket_id))


class SqlDisputeQueries:
    """``DisputeReader`` on the ``civic_svc`` pool (read-only, one connection per call)."""

    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def page(
        self, status: DisputeStatus, *, limit: int, after: CursorKey | None
    ) -> list[DisputeRow]:
        params: dict[str, Any] = {"status": status.value, "limit": limit}
        if after is not None:
            params |= {"after_at": after.created_at, "after_id": after.id}
        async with self._engine.connect() as conn:
            rows = (await conn.execute(PAGE_SQL if after is None else PAGE_AFTER_SQL, params)).all()
        return [
            DisputeRow(
                dispute=_dispute(r, _uuid(r.ticket_id)),
                crew_id=int(r.crew_id),
                ticket=DisputeTicket(
                    id=_uuid(r.ticket_id),
                    category_id=int(r.category_id),
                    status=TicketStatus(r.ticket_status),
                    severity=str(r.severity),
                    location=LatLng(lat=float(r.lat), lng=float(r.lng)),
                    landmark_text=r.landmark_text,
                    zone_id=None if r.zone_id is None else int(r.zone_id),
                    upvote_count=int(r.upvote_count),
                ),
                photo_media_id=_uuid(r.photo_media_id),
            )
            for r in rows
        ]

    async def photos(
        self,
        *,
        ticket_ids: list[UUID],
        work_order_ids: list[UUID],
        photo_ids: list[UUID],
    ) -> list[DisputePhotoRow]:
        params = {
            "ticket_ids": ticket_ids,
            "work_order_ids": work_order_ids,
            "photo_ids": photo_ids,
        }
        async with self._engine.connect() as conn:
            rows = (await conn.execute(PHOTOS_SQL, params)).all()
        return [
            DisputePhotoRow(
                id=_uuid(r.id),
                ticket_id=_uuid(r.ticket_id),
                work_order_id=None if r.work_order_id is None else _uuid(r.work_order_id),
                media_type=MediaType(r.media_type),
                storage_key=str(r.storage_key),
                captured_at=r.captured_at,
                created_at=r.created_at,
            )
            for r in rows
        ]


class SqlAutoCloseQueries:
    """The ``civic.auto_close`` selection (§20.5); the closing itself goes through the kernel."""

    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def due(self, *, after_s: float, limit: int) -> list[UUID]:
        async with self._engine.connect() as conn:
            rows = (await conn.execute(DUE_SQL, {"after": after_s, "limit": limit})).all()
        return [_uuid(r.id) for r in rows]


class SqlViewRefresher:
    """``REFRESH MATERIALIZED VIEW CONCURRENTLY civic.<view>``, one transaction per view, with a
    60 s statement timeout (§20.5). ``civic_svc`` owns both views (revision 0001)."""

    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def refresh(self, view: str) -> None:
        if view not in VIEWS:
            raise ValueError("unknown materialized view")
        async with self._engine.begin() as conn:
            await conn.execute(STATEMENT_TIMEOUT_SQL)
            # The view name comes from the constant allowlist above, never from input.
            await conn.execute(text(f"REFRESH MATERIALIZED VIEW CONCURRENTLY civic.{view}"))


__all__ = [
    "VIEWS",
    "SqlAutoCloseQueries",
    "SqlDisputeQueries",
    "SqlFeedbackTx",
    "SqlViewRefresher",
]
