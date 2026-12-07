"""The SOS alert: branches, priorities, states, sub-types, the alert record and its views.

Contract: SAD Table 1.4 (states), Table 4.8 (archive snapshot), architecture.md §19.2 (sub-types
and default priority), §19.3 (alert-hash fields) and §19.5 (``AlertView``). Pure Python.

``reporter_phone`` lives only in :class:`Alert` and :meth:`Alert.snapshot` (the archive needs it,
D4-7). :class:`AlertView` and every dispatch frame never carry it, nor ``reporter_id`` (QA 5.3).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from enum import StrEnum
from types import MappingProxyType
from typing import Any, ClassVar


class Branch(StrEnum):
    POLICE = "POLICE"
    AMBULANCE = "AMBULANCE"
    FIRE = "FIRE"
    UNCLASSIFIED = "UNCLASSIFIED"


class Priority(StrEnum):
    P1 = "P1"
    P2 = "P2"
    P3 = "P3"


class AlertStatus(StrEnum):
    """SAD Table 1.4."""

    RECEIVED = "RECEIVED"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    DISPATCHED = "DISPATCHED"
    ON_SCENE = "ON_SCENE"
    CLOSED = "CLOSED"
    CANCELLED = "CANCELLED"
    FALSE_ALARM = "FALSE_ALARM"


class CallStatus(StrEnum):
    """FR-13 call states (``call_status`` enum, ADR-011). Re-exported by ``call_state``."""

    QUEUED = "QUEUED"
    RINGING = "RINGING"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    NO_ANSWER = "NO_ANSWER"


ACTIVE_CALL_STATUSES: frozenset[CallStatus] = frozenset(
    {CallStatus.QUEUED, CallStatus.RINGING, CallStatus.IN_PROGRESS}
)

FINAL_STATUSES: frozenset[AlertStatus] = frozenset(
    {AlertStatus.CLOSED, AlertStatus.CANCELLED, AlertStatus.FALSE_ALARM}
)

#: §19.2: sub-type code → default priority, per branch. UNCLASSIFIED has no sub-type.
SUB_TYPES: Mapping[Branch, Mapping[str, Priority]] = MappingProxyType(
    {
        Branch.POLICE: MappingProxyType(
            {
                "TRAFFIC_ACCIDENT": Priority.P2,
                "VIOLENT_CRIME": Priority.P1,
                "ROBBERY_THEFT": Priority.P2,
                "PUBLIC_DISTURBANCE": Priority.P3,
            }
        ),
        Branch.AMBULANCE: MappingProxyType(
            {
                "SEVERE_BLEEDING": Priority.P1,
                "UNCONSCIOUS": Priority.P1,
                "HEART_BREATHING": Priority.P1,
                "BURNS_POISONING": Priority.P1,
            }
        ),
        Branch.FIRE: MappingProxyType(
            {
                "BUILDING_FIRE": Priority.P1,
                "VEHICLE_FIRE": Priority.P2,
                "GAS_LEAK": Priority.P1,
                "TRAPPED_COLLAPSE": Priority.P1,
            }
        ),
        Branch.UNCLASSIFIED: MappingProxyType({}),
    }
)


def sub_type_fits(branch: Branch, sub_type: str | None) -> bool:
    """``sub_type`` is in ``branch``; ``None`` fits every branch (the only fit for UNCLASSIFIED)."""
    return sub_type is None or sub_type in SUB_TYPES[branch]


def default_priority(branch: Branch, sub_type: str | None) -> Priority:
    """§19.2 default. UNCLASSIFIED and a branch without a sub-type → P1 (treated as panic).

    Raises :class:`ValueError` if ``sub_type`` does not belong to ``branch``.
    """
    if not sub_type_fits(branch, sub_type):
        raise ValueError("sub_type does not belong to branch")
    if sub_type is None:
        return Priority.P1
    return SUB_TYPES[branch][sub_type]


def iso_z(moment: datetime) -> str:
    """UTC ISO 8601 with ``Z`` (CLAUDE.md §5)."""
    return moment.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _iso_or_none(moment: datetime | None) -> str | None:
    return iso_z(moment) if moment is not None else None


@dataclass(frozen=True, slots=True)
class TrailPoint:
    """One point of ``emergency:trail:{id}`` / ``emergency:pos:{id}`` (§19.3)."""

    seq: int
    lat: float
    lng: float
    acc: float | None
    ts: datetime

    def to_dict(self) -> dict[str, Any]:
        return {
            "seq": self.seq,
            "lat": self.lat,
            "lng": self.lng,
            "acc": self.acc,
            "ts": iso_z(self.ts),
        }


@dataclass(frozen=True, slots=True)
class Alert:
    """Every field of the ``emergency:alert:{id}`` hash (§19.3). Ids are UUID strings."""

    id: str
    reporter_id: str
    reporter_phone: str | None
    reporter_kyc_status: str
    branch: Branch
    sub_type: str | None
    priority: Priority
    status: AlertStatus
    lat: float
    lng: float
    accuracy_m: float | None
    created_at: datetime
    seq: int = 1
    audio_key: str | None = None
    handled_by: str | None = None
    acknowledged_at: datetime | None = None
    dispatched_at: datetime | None = None
    on_scene_at: datetime | None = None
    closed_at: datetime | None = None
    signal_lost: bool = False
    call_id: str | None = None
    call_status: CallStatus | None = None
    call_dispatcher_id: str | None = None
    call_requested_at: datetime | None = None
    call_answered_at: datetime | None = None
    call_ended_at: datetime | None = None

    #: Hash field order (§19.3); the codec writes every one of them.
    FIELDS: ClassVar[tuple[str, ...]] = (
        "id",
        "reporter_id",
        "reporter_phone",
        "reporter_kyc_status",
        "branch",
        "sub_type",
        "priority",
        "status",
        "lat",
        "lng",
        "accuracy_m",
        "audio_key",
        "handled_by",
        "seq",
        "created_at",
        "acknowledged_at",
        "dispatched_at",
        "on_scene_at",
        "closed_at",
        "signal_lost",
        "call_id",
        "call_status",
        "call_dispatcher_id",
        "call_requested_at",
        "call_answered_at",
        "call_ended_at",
    )

    def __repr__(self) -> str:  # never print the phone or the position
        return f"Alert(id={self.id!r}, status={self.status.value}, seq={self.seq})"

    @property
    def is_final(self) -> bool:
        return self.status in FINAL_STATUSES

    @property
    def has_active_call(self) -> bool:
        return self.call_status in ACTIVE_CALL_STATUSES

    def with_fields(self, fields: Mapping[str, Any]) -> Alert:
        """A copy with ``fields`` applied (attribute names of this class)."""
        return replace(self, **dict(fields))

    def snapshot(self) -> dict[str, Any]:
        """Archive snapshot (SAD Table 4.8, §19.6). Contains ``reporter_phone`` on purpose."""
        return {
            "id": self.id,
            "reporter_id": self.reporter_id,
            "reporter_phone": self.reporter_phone,
            "reporter_kyc_status": self.reporter_kyc_status,
            "branch": self.branch.value,
            "sub_type": self.sub_type,
            "priority": self.priority.value,
            "status": self.status.value,
            "initial_location": {"lat": self.lat, "lng": self.lng},
            "audio_key": self.audio_key,
            "handled_by": self.handled_by,
            "created_at": iso_z(self.created_at),
            "acknowledged_at": _iso_or_none(self.acknowledged_at),
            "dispatched_at": _iso_or_none(self.dispatched_at),
            "on_scene_at": _iso_or_none(self.on_scene_at),
            "closed_at": _iso_or_none(self.closed_at),
        }

    def to_view(self) -> AlertView:
        return AlertView(
            id=self.id,
            branch=self.branch,
            sub_type=self.sub_type,
            priority=self.priority,
            status=self.status,
            lat=self.lat,
            lng=self.lng,
            accuracy_m=self.accuracy_m,
            reporter_kyc_status=self.reporter_kyc_status,
            handled_by=self.handled_by,
            audio_available=self.audio_key is not None,
            seq=self.seq,
            created_at=self.created_at,
            acknowledged_at=self.acknowledged_at,
            dispatched_at=self.dispatched_at,
            on_scene_at=self.on_scene_at,
            closed_at=self.closed_at,
        )


@dataclass(frozen=True, slots=True)
class AlertView:
    """§19.5 ``AlertView``: what APIs return. Never ``reporter_phone``, never ``reporter_id``."""

    id: str
    branch: Branch
    sub_type: str | None
    priority: Priority
    status: AlertStatus
    lat: float
    lng: float
    accuracy_m: float | None
    reporter_kyc_status: str
    handled_by: str | None
    audio_available: bool
    seq: int
    created_at: datetime
    acknowledged_at: datetime | None = None
    dispatched_at: datetime | None = None
    on_scene_at: datetime | None = None
    closed_at: datetime | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "branch": self.branch.value,
            "sub_type": self.sub_type,
            "priority": self.priority.value,
            "status": self.status.value,
            "location": {"lat": self.lat, "lng": self.lng},
            "accuracy_m": self.accuracy_m,
            "reporter_kyc_status": self.reporter_kyc_status,
            "handled_by": self.handled_by,
            "audio_available": self.audio_available,
            "seq": self.seq,
            "created_at": iso_z(self.created_at),
            "acknowledged_at": _iso_or_none(self.acknowledged_at),
            "dispatched_at": _iso_or_none(self.dispatched_at),
            "on_scene_at": _iso_or_none(self.on_scene_at),
            "closed_at": _iso_or_none(self.closed_at),
        }


class EmergencyError(Exception):
    """Base of every emergency domain error. ``code``/``status`` map 1:1 to a problem (SAD 4.10)."""

    code: ClassVar[str] = "EMERGENCY_ERROR"
    status: ClassVar[int] = 400

    def __init__(self, detail: str = "") -> None:
        super().__init__(detail or self.code)
        self.detail = detail

    def extras(self) -> dict[str, Any]:
        """Extra problem members (e.g. ``current_status``)."""
        return {}


__all__ = [
    "ACTIVE_CALL_STATUSES",
    "FINAL_STATUSES",
    "SUB_TYPES",
    "Alert",
    "AlertStatus",
    "AlertView",
    "Branch",
    "CallStatus",
    "EmergencyError",
    "Priority",
    "TrailPoint",
    "default_priority",
    "iso_z",
    "sub_type_fits",
]
