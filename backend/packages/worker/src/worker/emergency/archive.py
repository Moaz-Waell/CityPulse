"""``emergency.archive`` consumer (group ``archive-workers``): every durable alert change becomes
PostgreSQL rows (architecture.md §3.B, §19.6, §19.9; D4-3, D4-6, D6-7).

Per event:

1. parse ``data = {emergency_id, seq, snapshot, detail}`` (v1) → :class:`PermanentError` if
   anything is malformed or the type is unknown (dead-lettered at once);
2. ``ALERT_CLOSED`` only: ``LRANGE emergency:trail:{id}``, points sorted by ``seq`` then ``ts``;
3. :meth:`ArchiveRepository.apply`: parent upsert + the child write in **one** transaction;
4. ``ALERT_CLOSED`` only, after ``COMMIT``: ``DEL emergency:trail:{id}``;
5. the runtime ``XACK``\\ s when the handler returns.

A redelivered event changes nothing (every statement is idempotent; a trail already deleted gives
no points and the track insert is ``DO NOTHING``). The dead-letter copy loses
``snapshot.reporter_phone`` (``scrub``); a dead letter is only logged (SAD Table 4.11: nothing is
user-visible). One log line per event (``emergency archive done``): id, type, seq, duration and
lag from ``occurred_at`` — never the phone, the location or a note.
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any, Protocol
from uuid import UUID

from redis.asyncio import Redis

from citypulse_common.streams import EMERGENCY_ARCHIVE, GROUPS, Envelope
from emergency.adapters.archive_repository import (
    ArchiveWrite,
    AuditRow,
    CallRow,
    HistoryRow,
    SnapshotRow,
    SqlArchiveRepository,
    TrackRow,
    track_points,
)
from emergency.adapters.realtime.codec import decode_point
from emergency.adapters.realtime.keys import trail_key
from emergency.domain.alerts import AlertStatus, Branch, CallStatus, Priority, TrailPoint
from emergency.domain.events import ActorRole, ArchiveType
from worker.runtime import Consumer, HandlerContext, PermanentError

STREAM = EMERGENCY_ARCHIVE
GROUP = GROUPS[EMERGENCY_ARCHIVE]
DEFAULT_CONCURRENCY = 4

logger = logging.getLogger("worker.emergency")

KYC_STATUSES = frozenset({"UNVERIFIED", "PENDING", "VERIFIED", "REJECTED"})
#: Dispatcher status changes → ``audit_log.action`` (R3).
AUDIT_ACTIONS: Mapping[AlertStatus, str] = {
    AlertStatus.ACKNOWLEDGED: "EMERGENCY_ACKNOWLEDGE",
    AlertStatus.DISPATCHED: "EMERGENCY_DISPATCH",
    AlertStatus.ON_SCENE: "EMERGENCY_ON_SCENE",
    AlertStatus.CLOSED: "EMERGENCY_CLOSE",
    AlertStatus.FALSE_ALARM: "EMERGENCY_FALSE_ALARM",
}
CALL_AUDIT_ACTION = "EMERGENCY_CALL"


# ---------------------------------------------------------------- ports
class ArchiveRepository(Protocol):
    async def apply(self, write: ArchiveWrite) -> None:
        """One transaction; returns after ``COMMIT``."""
        ...


class TrailStore(Protocol):
    async def read(self, alert_id: str) -> list[TrailPoint]: ...

    async def delete(self, alert_id: str) -> None: ...


class RedisTrail:
    """``emergency:trail:{id}`` (§19.3). Unreadable points are skipped, never logged."""

    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def read(self, alert_id: str) -> list[TrailPoint]:
        raw: Any = await self._redis.lrange(trail_key(alert_id), 0, -1)
        points: list[TrailPoint] = []
        for item in raw or []:
            try:
                points.append(decode_point(item))
            except ValueError:
                continue
        return points

    async def delete(self, alert_id: str) -> None:
        await self._redis.delete(trail_key(alert_id))


# ---------------------------------------------------------------- parsing (all failures permanent)
def _req(data: Mapping[str, Any], key: str) -> Any:
    if key not in data or data[key] is None:
        raise PermanentError(f"missing {key}")
    return data[key]


def _uuid(value: Any, key: str) -> UUID:
    try:
        return UUID(str(value))
    except ValueError:
        raise PermanentError(f"{key} is not a UUID") from None


def _uuid_or_none(value: Any, key: str) -> UUID | None:
    return None if value is None else _uuid(value, key)


def _time(value: Any, key: str) -> datetime:
    if not isinstance(value, str):
        raise PermanentError(f"{key} is not a timestamp")
    try:
        moment = datetime.fromisoformat(value)
    except ValueError:
        raise PermanentError(f"{key} is not a timestamp") from None
    if moment.utcoffset() is None:
        raise PermanentError(f"{key} has no UTC offset")
    return moment


def _time_or_none(value: Any, key: str) -> datetime | None:
    return None if value is None else _time(value, key)


def _enum[E: (AlertStatus, Branch, Priority, CallStatus)](kind: type[E], value: Any, key: str) -> E:
    try:
        return kind(value)
    except ValueError:
        raise PermanentError(f"{key} is not a known value") from None


def _number(value: Any, key: str) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise PermanentError(f"{key} is not a number")
    return float(value)


def parse_snapshot(snap: Any) -> SnapshotRow:
    if not isinstance(snap, dict):
        raise PermanentError("snapshot is not an object")
    location = _req(snap, "initial_location")
    if not isinstance(location, dict):
        raise PermanentError("initial_location is not an object")
    kyc = _req(snap, "reporter_kyc_status")
    if kyc not in KYC_STATUSES:
        raise PermanentError("reporter_kyc_status is not a known value")
    phone = snap.get("reporter_phone")
    sub_type = snap.get("sub_type")
    audio_key = snap.get("audio_key")
    for value, key in ((phone, "reporter_phone"), (sub_type, "sub_type"), (audio_key, "audio_key")):
        if value is not None and not isinstance(value, str):
            raise PermanentError(f"{key} is not a string")
    return SnapshotRow(
        id=_uuid(_req(snap, "id"), "snapshot.id"),
        reporter_id=_uuid(_req(snap, "reporter_id"), "reporter_id"),
        reporter_phone=phone,
        reporter_kyc_status=kyc,
        branch=_enum(Branch, _req(snap, "branch"), "branch").value,
        sub_type=sub_type,
        priority=_enum(Priority, _req(snap, "priority"), "priority").value,
        status=_enum(AlertStatus, _req(snap, "status"), "status").value,
        lat=_number(_req(location, "lat"), "lat"),
        lng=_number(_req(location, "lng"), "lng"),
        audio_key=audio_key,
        handled_by=_uuid_or_none(snap.get("handled_by"), "handled_by"),
        created_at=_time(_req(snap, "created_at"), "created_at"),
        acknowledged_at=_time_or_none(snap.get("acknowledged_at"), "acknowledged_at"),
        dispatched_at=_time_or_none(snap.get("dispatched_at"), "dispatched_at"),
        on_scene_at=_time_or_none(snap.get("on_scene_at"), "on_scene_at"),
        closed_at=_time_or_none(snap.get("closed_at"), "closed_at"),
    )


def _call_row(detail: Mapping[str, Any], *, insert_only: bool) -> CallRow:
    call = _req(detail, "call")
    if not isinstance(call, dict):
        raise PermanentError("call is not an object")
    duration = call.get("duration_sec")
    if duration is not None and (isinstance(duration, bool) or not isinstance(duration, int)):
        raise PermanentError("duration_sec is not an integer")
    status = "QUEUED" if insert_only else _enum(CallStatus, _req(call, "status"), "status").value
    return CallRow(
        id=_uuid(_req(call, "call_id"), "call_id"),
        dispatcher_id=_uuid(_req(call, "dispatcher_id"), "dispatcher_id"),
        status=status,
        requested_at=_time(_req(call, "requested_at"), "requested_at"),
        answered_at=_time_or_none(call.get("answered_at"), "answered_at"),
        ended_at=_time_or_none(call.get("ended_at"), "ended_at"),
        duration_sec=duration,
        insert_only=insert_only,
    )


def _trail_row(points: Sequence[TrailPoint]) -> TrackRow | None:
    if not points:
        return None
    ordered = sorted(points, key=lambda p: (p.seq, p.ts))
    return TrackRow(
        points=track_points([(p.lng, p.lat) for p in ordered]),
        point_count=len(ordered),
        started_at=min(p.ts for p in ordered),
        ended_at=max(p.ts for p in ordered),
    )


def plan(
    envelope: Envelope, entry_id: str, trail: Sequence[TrailPoint] | None = None
) -> ArchiveWrite:
    """The rows one event writes (R2, R3). Pure; raises :class:`PermanentError`."""
    try:
        kind = ArchiveType(envelope.type)
    except ValueError:
        raise PermanentError("unknown archive event type") from None
    data = envelope.data
    seq = _req(data, "seq")
    if isinstance(seq, bool) or not isinstance(seq, int) or seq < 1:
        raise PermanentError("seq is not a positive integer")
    snapshot = parse_snapshot(_req(data, "snapshot"))
    if _uuid(_req(data, "emergency_id"), "emergency_id") != snapshot.id:
        raise PermanentError("emergency_id differs from snapshot.id")
    detail = data.get("detail")
    if not isinstance(detail, dict):
        raise PermanentError("detail is not an object")
    write = ArchiveWrite(seq=seq, source_event_id=entry_id, snapshot=snapshot)
    at = envelope.occurred_at
    target = str(snapshot.id)

    if kind in (ArchiveType.ALERT_RECEIVED, ArchiveType.STATUS_CHANGED):
        to_status = _enum(AlertStatus, _req(detail, "to_status"), "to_status")
        from_raw = detail.get("from_status")
        if kind is ArchiveType.STATUS_CHANGED and from_raw is None:
            raise PermanentError("missing from_status")
        from_status = None if from_raw is None else _enum(AlertStatus, from_raw, "from_status")
        actor = _uuid_or_none(detail.get("actor_id"), "actor_id")
        history = HistoryRow(
            from_status.value if from_status else None, to_status.value, actor, changed_at=at
        )
        audit = None
        action = AUDIT_ACTIONS.get(to_status)
        if detail.get("actor_role") == ActorRole.DISPATCHER.value and action is not None:
            audit = AuditRow(
                actor_id=actor,
                action=action,
                target_id=target,
                details={
                    "from_status": from_status.value if from_status else None,
                    "to_status": to_status.value,
                },
                created_at=at,
            )
        return _with(write, history=history, audit=audit)
    if kind is ArchiveType.CALL_REQUESTED:
        call = _call_row(detail, insert_only=True)
        audit = AuditRow(
            actor_id=call.dispatcher_id,
            action=CALL_AUDIT_ACTION,
            target_id=target,
            details={"call_id": str(call.id)},
            created_at=at,
        )
        return _with(write, call=call, audit=audit)
    if kind is ArchiveType.CALL_STATUS:
        return _with(write, call=_call_row(detail, insert_only=False))
    if kind is ArchiveType.ALERT_CLOSED:
        return _with(write, track=_trail_row(trail or ()))
    return write  # AUDIO_ATTACHED: parent only


def _with(write: ArchiveWrite, **rows: Any) -> ArchiveWrite:
    return replace(write, **rows)


# ---------------------------------------------------------------- handler
async def handle_archive(
    envelope: Envelope,
    ctx: HandlerContext,
    *,
    repository: ArchiveRepository | None = None,
    trails: TrailStore | None = None,
) -> ArchiveWrite:
    """Steps 1-4 of the module doc. Returns what was written (tests, logs)."""
    started = time.perf_counter()
    trail_store = trails or RedisTrail(ctx.redis)
    repo = repository or SqlArchiveRepository(ctx.engine)
    closing = envelope.type == ArchiveType.ALERT_CLOSED.value
    alert_id = str(envelope.data.get("emergency_id", ""))
    points = await trail_store.read(alert_id) if closing else None
    write = plan(envelope, ctx.entry_id, points)
    await repo.apply(write)
    if closing:
        await trail_store.delete(alert_id)
    lag_ms = (datetime.now(UTC) - envelope.occurred_at).total_seconds() * 1000
    ctx.logger.info(
        "emergency archive done",
        extra={
            "emergency_id": str(write.snapshot.id),
            "type": envelope.type,
            "seq": write.seq,
            "entry_id": ctx.entry_id,
            "duration_ms": round((time.perf_counter() - started) * 1000, 1),
            "lag_ms": round(lag_ms, 1),
            "track_points": write.track.point_count if write.track else None,
        },
    )
    return write


def scrub(fields: Mapping[str, str]) -> tuple[Mapping[str, str], bool]:
    """Dead-letter copy without ``snapshot.reporter_phone``. ``data`` that is not a JSON object
    is dropped entirely (fail closed: it might hold a phone we cannot locate)."""
    kept = {k: v for k, v in fields.items() if k != "data"}
    raw = fields.get("data")
    if raw is None:
        return kept, False
    try:
        data = json.loads(raw)
    except ValueError:
        return kept, False
    if not isinstance(data, dict):
        return kept, False
    snapshot = data.get("snapshot")
    if isinstance(snapshot, dict):
        snapshot.pop("reporter_phone", None)
    elif "snapshot" in data:
        data.pop("snapshot")
    kept["data"] = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return kept, False


async def log_dead(envelope: Envelope) -> None:
    """Table 4.11: an archive failure is invisible to users; only ids are logged."""
    data = envelope.data if isinstance(envelope.data, dict) else {}
    seq = data.get("seq")
    logger.error(
        "emergency archive dead-lettered",
        extra={
            "emergency_id": str(data.get("emergency_id"))[:36],
            "type": envelope.type[:40],
            "seq": seq if isinstance(seq, int) else None,
        },
    )


def build_archive_consumer(
    *,
    concurrency: int = DEFAULT_CONCURRENCY,
    repository: ArchiveRepository | None = None,
    trails: TrailStore | None = None,
) -> Consumer:
    """``emergency.archive`` / ``archive-workers``. Read-ahead = concurrency (a killed worker
    costs at most that many extra deliveries). Without ``repository`` the handler uses SQL on
    ``ctx.engine`` (the ``emergency_archive`` pool)."""

    async def handle(envelope: Envelope, ctx: HandlerContext) -> None:
        await handle_archive(envelope, ctx, repository=repository, trails=trails)

    return Consumer(
        STREAM,
        GROUP,
        handle,
        concurrency=concurrency,
        batch=concurrency,
        on_dead=log_dead,
        scrub=scrub,
    )


__all__ = [
    "AUDIT_ACTIONS",
    "CALL_AUDIT_ACTION",
    "DEFAULT_CONCURRENCY",
    "GROUP",
    "STREAM",
    "ArchiveRepository",
    "RedisTrail",
    "TrailStore",
    "build_archive_consumer",
    "handle_archive",
    "log_dead",
    "parse_snapshot",
    "plan",
    "scrub",
]
