"""SQL of the ``emergency.archive`` consumer (worker, login ``emergency_archive``, D4-6/D8-5) and
the 90-day phone purge (D4-7). Architecture.md §3.B, §19.6, §19.9.

The worker turns one stream event into one :class:`ArchiveWrite`; :meth:`SqlArchiveRepository.
apply` runs it in **one** READ COMMITTED transaction:

1. parent upsert ``INSERT … ON CONFLICT (id) DO UPDATE … WHERE emergencies.last_event_seq <
   :seq`` — so the parent exists before any child and an older event never overwrites newer state.
   The conflicting row is locked even when the ``WHERE`` is false, so events of one alert
   handled by several workers run one after the other from here on;
2. the child write: history (``ON CONFLICT (source_event_id) DO NOTHING``), call (insert-only
   for ``CALL_REQUESTED``, upsert guarded by its own ``last_event_seq`` for ``CALL_STATUS``),
   ``audit_log`` (only if no row has the same ``details->>'source_event_id'``; serialized by the
   lock of step 1), track (``ON CONFLICT (emergency_id) DO NOTHING``).

Every statement is idempotent, so a redelivered event changes nothing. Bound values never reach
logs or exception text (the worker's pool uses ``hide_parameters``).
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

#: D4-7: ``reporter_phone`` is kept this long after ``closed_at``.
PHONE_RETENTION_DAYS = 90


@dataclass(frozen=True, slots=True)
class SnapshotRow:
    """The ``emergencies`` columns of one event's snapshot (SAD Table 4.8)."""

    id: UUID
    reporter_id: UUID
    reporter_phone: str | None = field(repr=False)
    reporter_kyc_status: str
    branch: str
    sub_type: str | None
    priority: str
    status: str
    lat: float = field(repr=False)
    lng: float = field(repr=False)
    audio_key: str | None
    handled_by: UUID | None
    created_at: datetime
    acknowledged_at: datetime | None = None
    dispatched_at: datetime | None = None
    on_scene_at: datetime | None = None
    closed_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class HistoryRow:
    from_status: str | None
    to_status: str
    actor_id: UUID | None
    changed_at: datetime


@dataclass(frozen=True, slots=True)
class AuditRow:
    """``details`` must hold ``source_event_id`` (the idempotency key) and no personal data."""

    actor_id: UUID | None
    action: str
    target_id: str
    details: dict[str, Any]
    created_at: datetime


@dataclass(frozen=True, slots=True)
class CallRow:
    id: UUID
    dispatcher_id: UUID
    status: str
    requested_at: datetime
    answered_at: datetime | None = None
    ended_at: datetime | None = None
    duration_sec: int | None = None
    #: ``CALL_REQUESTED``: insert only (a newer ``CALL_STATUS`` may already be there).
    insert_only: bool = False


@dataclass(frozen=True, slots=True)
class TrackRow:
    """``points`` = ``(lng, lat)`` in trail order, at least 2 (a single point is used twice)."""

    points: tuple[tuple[float, float], ...] = field(repr=False)
    point_count: int
    started_at: datetime
    ended_at: datetime

    def __post_init__(self) -> None:
        if len(self.points) < 2:
            raise ValueError("a LineString needs at least 2 points")

    def ewkt(self) -> str:
        coords = ", ".join(f"{lng!r} {lat!r}" for lng, lat in self.points)
        return f"SRID=4326;LINESTRING({coords})"


@dataclass(frozen=True, slots=True)
class ArchiveWrite:
    """Everything one archive event writes, in one transaction."""

    seq: int
    source_event_id: str  # the stream entry id
    snapshot: SnapshotRow
    history: HistoryRow | None = None
    call: CallRow | None = None
    audit: AuditRow | None = None
    track: TrackRow | None = None


_UPSERT_PARENT = text(
    """
    INSERT INTO emergency.emergencies (
        id, reporter_id, reporter_phone, reporter_kyc_status, branch, sub_type, priority, status,
        initial_location, audio_key, handled_by, last_event_seq,
        created_at, acknowledged_at, dispatched_at, on_scene_at, closed_at
    ) VALUES (
        :id, :reporter_id, :reporter_phone,
        CAST(:reporter_kyc_status AS emergency.kyc_status),
        CAST(:branch AS emergency.emergency_branch), :sub_type,
        CAST(:priority AS emergency.emergency_priority),
        CAST(:status AS emergency.emergency_status),
        ST_SetSRID(ST_MakePoint(CAST(:lng AS float8), CAST(:lat AS float8)), 4326)::geography,
        :audio_key, :handled_by, :seq,
        :created_at, :acknowledged_at, :dispatched_at, :on_scene_at, :closed_at
    )
    ON CONFLICT (id) DO UPDATE SET
        reporter_id = EXCLUDED.reporter_id,
        reporter_phone = EXCLUDED.reporter_phone,
        reporter_kyc_status = EXCLUDED.reporter_kyc_status,
        branch = EXCLUDED.branch,
        sub_type = EXCLUDED.sub_type,
        priority = EXCLUDED.priority,
        status = EXCLUDED.status,
        initial_location = EXCLUDED.initial_location,
        audio_key = EXCLUDED.audio_key,
        handled_by = EXCLUDED.handled_by,
        last_event_seq = EXCLUDED.last_event_seq,
        created_at = EXCLUDED.created_at,
        acknowledged_at = EXCLUDED.acknowledged_at,
        dispatched_at = EXCLUDED.dispatched_at,
        on_scene_at = EXCLUDED.on_scene_at,
        closed_at = EXCLUDED.closed_at
    WHERE emergencies.last_event_seq < EXCLUDED.last_event_seq
    """
)

_INSERT_HISTORY = text(
    """
    INSERT INTO emergency.emergency_status_history (
        emergency_id, source_event_id, from_status, to_status, actor_id, changed_at
    ) VALUES (
        :emergency_id, :source_event_id,
        CAST(:from_status AS emergency.emergency_status),
        CAST(:to_status AS emergency.emergency_status),
        :actor_id, :changed_at
    )
    ON CONFLICT (source_event_id) DO NOTHING
    """
)

_CALL_COLUMNS = """
    INSERT INTO emergency.emergency_calls (
        id, emergency_id, dispatcher_id, status, last_event_seq,
        requested_at, answered_at, ended_at, duration_sec
    ) VALUES (
        :id, :emergency_id, :dispatcher_id, CAST(:status AS emergency.call_status), :seq,
        :requested_at, :answered_at, :ended_at, :duration_sec
    )
"""
_INSERT_CALL = text(_CALL_COLUMNS + " ON CONFLICT (id) DO NOTHING")
_UPSERT_CALL = text(
    _CALL_COLUMNS
    + """
    ON CONFLICT (id) DO UPDATE SET
        status = EXCLUDED.status,
        last_event_seq = EXCLUDED.last_event_seq,
        answered_at = EXCLUDED.answered_at,
        ended_at = EXCLUDED.ended_at,
        duration_sec = EXCLUDED.duration_sec
    WHERE emergency_calls.last_event_seq < EXCLUDED.last_event_seq
    """
)

_INSERT_AUDIT = text(
    """
    INSERT INTO emergency.audit_log (actor_id, action, target_type, target_id, details, created_at)
    SELECT CAST(:actor_id AS uuid), CAST(:action AS varchar(60)), 'emergency',
           CAST(:target_id AS text), CAST(:details AS jsonb), CAST(:created_at AS timestamptz)
    WHERE NOT EXISTS (
        SELECT 1 FROM emergency.audit_log
        WHERE target_id = CAST(:target_id AS text)
          AND details->>'source_event_id' = CAST(:source_event_id AS text)
    )
    """
)

_INSERT_TRACK = text(
    """
    INSERT INTO emergency.emergency_tracks (
        emergency_id, trail, point_count, started_at, ended_at
    ) VALUES (
        :emergency_id, ST_GeogFromText(:ewkt), :point_count, :started_at, :ended_at
    )
    ON CONFLICT (emergency_id) DO NOTHING
    """
)

_PURGE_PHONES = text(
    """
    UPDATE emergency.emergencies SET reporter_phone = NULL
    WHERE closed_at < now() - make_interval(days => :days) AND reporter_phone IS NOT NULL
    """
)


class SqlArchiveRepository:
    """Implements ``worker.emergency.archive.ArchiveRepository`` on the ``emergency_archive``
    pool."""

    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def apply(self, write: ArchiveWrite) -> None:
        """One transaction; returns after ``COMMIT``."""
        async with self._engine.begin() as conn:
            await self._apply(conn, write)

    async def purge_phones(self, *, days: int = PHONE_RETENTION_DAYS) -> int:
        """D4-7: ``reporter_phone = NULL`` on alerts closed more than ``days`` ago. Row count."""
        async with self._engine.begin() as conn:
            result = await conn.execute(_PURGE_PHONES, {"days": days})
        return int(getattr(result, "rowcount", 0) or 0)

    @staticmethod
    async def _apply(conn: AsyncConnection, write: ArchiveWrite) -> None:
        snap = write.snapshot
        emergency_id = snap.id
        await conn.execute(
            _UPSERT_PARENT,
            {
                "id": snap.id,
                "reporter_id": snap.reporter_id,
                "reporter_phone": snap.reporter_phone,
                "reporter_kyc_status": snap.reporter_kyc_status,
                "branch": snap.branch,
                "sub_type": snap.sub_type,
                "priority": snap.priority,
                "status": snap.status,
                "lat": snap.lat,
                "lng": snap.lng,
                "audio_key": snap.audio_key,
                "handled_by": snap.handled_by,
                "seq": write.seq,
                "created_at": snap.created_at,
                "acknowledged_at": snap.acknowledged_at,
                "dispatched_at": snap.dispatched_at,
                "on_scene_at": snap.on_scene_at,
                "closed_at": snap.closed_at,
            },
        )
        if write.history is not None:
            h = write.history
            await conn.execute(
                _INSERT_HISTORY,
                {
                    "emergency_id": emergency_id,
                    "source_event_id": write.source_event_id,
                    "from_status": h.from_status,
                    "to_status": h.to_status,
                    "actor_id": h.actor_id,
                    "changed_at": h.changed_at,
                },
            )
        if write.call is not None:
            c = write.call
            await conn.execute(
                _INSERT_CALL if c.insert_only else _UPSERT_CALL,
                {
                    "id": c.id,
                    "emergency_id": emergency_id,
                    "dispatcher_id": c.dispatcher_id,
                    "status": c.status,
                    "seq": write.seq,
                    "requested_at": c.requested_at,
                    "answered_at": c.answered_at,
                    "ended_at": c.ended_at,
                    "duration_sec": c.duration_sec,
                },
            )
        if write.audit is not None:
            a = write.audit
            details = {**a.details, "source_event_id": write.source_event_id}
            await conn.execute(
                _INSERT_AUDIT,
                {
                    "actor_id": str(a.actor_id) if a.actor_id is not None else None,
                    "action": a.action,
                    "target_id": a.target_id,
                    "details": json.dumps(details, separators=(",", ":")),
                    "created_at": a.created_at,
                    "source_event_id": write.source_event_id,
                },
            )
        if write.track is not None:
            t = write.track
            await conn.execute(
                _INSERT_TRACK,
                {
                    "emergency_id": emergency_id,
                    "ewkt": t.ewkt(),
                    "point_count": t.point_count,
                    "started_at": t.started_at,
                    "ended_at": t.ended_at,
                },
            )


def track_points(points: Sequence[tuple[float, float]]) -> tuple[tuple[float, float], ...]:
    """A single point is used twice (a LineString needs 2); else unchanged."""
    return (points[0], points[0]) if len(points) == 1 else tuple(points)


__all__ = [
    "PHONE_RETENTION_DAYS",
    "ArchiveWrite",
    "AuditRow",
    "CallRow",
    "HistoryRow",
    "SnapshotRow",
    "SqlArchiveRepository",
    "TrackRow",
    "track_points",
]
