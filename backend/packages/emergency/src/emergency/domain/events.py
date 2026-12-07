"""``emergency.archive`` events (SAD Table 4.8, architecture.md §19.6).

``data = {emergency_id, seq, snapshot, detail}``. The snapshot carries ``reporter_phone`` because
any event may be the first to reach the archive consumer (SAD note under Table 4.8). The ``detail``
shapes below are the contract the P4-03 consumer reads; do not rename a key.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from citypulse_common.streams import Envelope
from emergency.domain.alerts import Alert, AlertStatus, iso_z

PRODUCER = "emergency"
EVENT_VERSION = 1


class ArchiveType(StrEnum):
    ALERT_RECEIVED = "ALERT_RECEIVED"
    STATUS_CHANGED = "STATUS_CHANGED"
    AUDIO_ATTACHED = "AUDIO_ATTACHED"
    CALL_REQUESTED = "CALL_REQUESTED"
    CALL_STATUS = "CALL_STATUS"
    ALERT_CLOSED = "ALERT_CLOSED"


class ActorRole(StrEnum):
    CITIZEN = "CITIZEN"
    DISPATCHER = "DISPATCHER"
    SYSTEM = "SYSTEM"


@dataclass(frozen=True, slots=True)
class PendingEvent:
    """An event a ``Change`` asks for; the store assigns its ``seq``."""

    type: ArchiveType
    detail: dict[str, Any] = field(repr=False)


def build_event(type: ArchiveType, alert: Alert, seq: int, detail: dict[str, Any]) -> Envelope:
    """The stream entry. ``alert`` is the alert **after** the change (its snapshot is sent)."""
    return Envelope(
        type=type.value,
        producer=PRODUCER,
        v=EVENT_VERSION,
        data={
            "emergency_id": alert.id,
            "seq": seq,
            "snapshot": alert.snapshot(),
            "detail": detail,
        },
    )


# ------------------------------------------------------------------ detail builders (§19.6)
def received(alert: Alert) -> PendingEvent:
    return PendingEvent(
        ArchiveType.ALERT_RECEIVED,
        {
            "to_status": AlertStatus.RECEIVED.value,
            "actor_id": alert.reporter_id,
            "actor_role": ActorRole.CITIZEN.value,
        },
    )


def status_changed(
    from_status: AlertStatus,
    to_status: AlertStatus,
    actor_id: str | None,
    actor_role: ActorRole,
    *,
    note: str | None = None,
    reason: str | None = None,
) -> PendingEvent:
    detail: dict[str, Any] = {
        "from_status": from_status.value,
        "to_status": to_status.value,
        "actor_id": actor_id,
        "actor_role": actor_role.value,
    }
    if note is not None:
        detail["note"] = note
    if reason is not None:
        detail["reason"] = reason
    return PendingEvent(ArchiveType.STATUS_CHANGED, detail)


def audio_attached(audio_key: str) -> PendingEvent:
    return PendingEvent(ArchiveType.AUDIO_ATTACHED, {"audio_key": audio_key})


def call_requested(alert: Alert) -> PendingEvent:
    """``alert`` already holds the new call fields."""
    return PendingEvent(
        ArchiveType.CALL_REQUESTED,
        {
            "call": {
                "call_id": alert.call_id,
                "dispatcher_id": alert.call_dispatcher_id,
                "status": "QUEUED",
                "requested_at": iso_z(alert.call_requested_at) if alert.call_requested_at else None,
            }
        },
    )


def call_status(alert: Alert, reason: str | None = None) -> PendingEvent:
    """``alert`` already holds the new call fields. ``reason`` only on NO_ANSWER / FAILED."""
    answered, ended = alert.call_answered_at, alert.call_ended_at
    duration = (
        max(0, int((ended - answered).total_seconds()))
        if answered is not None and ended is not None
        else None
    )
    detail: dict[str, Any] = {
        "call": {
            "call_id": alert.call_id,
            "dispatcher_id": alert.call_dispatcher_id,
            "status": alert.call_status.value if alert.call_status else None,
            "requested_at": iso_z(alert.call_requested_at) if alert.call_requested_at else None,
            "answered_at": iso_z(answered) if answered else None,
            "ended_at": iso_z(ended) if ended else None,
            "duration_sec": duration,
        }
    }
    if reason is not None:
        detail["reason"] = reason
    return PendingEvent(ArchiveType.CALL_STATUS, detail)


def alert_closed(final_status: AlertStatus) -> PendingEvent:
    return PendingEvent(ArchiveType.ALERT_CLOSED, {"final_status": final_status.value})


__all__ = [
    "EVENT_VERSION",
    "PRODUCER",
    "ActorRole",
    "ArchiveType",
    "PendingEvent",
    "alert_closed",
    "audio_attached",
    "build_event",
    "call_requested",
    "call_status",
    "received",
    "status_changed",
]
