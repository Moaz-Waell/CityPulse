"""``Lifecycle`` DTOs (§19.5). ``AlertViewOut`` never has ``reporter_phone`` or ``reporter_id``."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from emergency.domain.alerts import AlertStatus, AlertView, Branch, Priority, TrailPoint
from emergency.domain.emergency_state_machine import MAX_TEXT, ActionInput
from emergency.domain.lifecycle import ActiveItem, AlertDetail, AlertPage
from emergency.domain.ports import CallRecord, HistoryEntry


class LatLng(BaseModel):
    lat: float
    lng: float


class AlertViewOut(BaseModel):
    id: UUID
    branch: Branch
    sub_type: str | None
    priority: Priority
    status: AlertStatus
    location: LatLng
    accuracy_m: float | None = Field(description="`null` once only the archive has the alert.")
    reporter_kyc_status: str
    handled_by: UUID | None
    audio_available: bool
    seq: int = Field(description="Last archive event seq; apply `alert.updated` only if newer.")
    created_at: datetime
    acknowledged_at: datetime | None
    dispatched_at: datetime | None
    on_scene_at: datetime | None
    closed_at: datetime | None

    @classmethod
    def of(cls, view: AlertView) -> AlertViewOut:
        return cls(
            id=UUID(view.id),
            branch=view.branch,
            sub_type=view.sub_type,
            priority=view.priority,
            status=view.status,
            location=LatLng(lat=view.lat, lng=view.lng),
            accuracy_m=view.accuracy_m,
            reporter_kyc_status=view.reporter_kyc_status,
            handled_by=UUID(view.handled_by) if view.handled_by else None,
            audio_available=view.audio_available,
            seq=view.seq,
            created_at=view.created_at,
            acknowledged_at=view.acknowledged_at,
            dispatched_at=view.dispatched_at,
            on_scene_at=view.on_scene_at,
            closed_at=view.closed_at,
        )


class MineActiveOut(BaseModel):
    alert: AlertViewOut
    track_url: str


class PositionOut(BaseModel):
    lat: float
    lng: float
    acc: float | None
    ts: datetime

    @classmethod
    def of(cls, point: TrailPoint) -> PositionOut:
        return cls(lat=point.lat, lng=point.lng, acc=point.acc, ts=point.ts)


class CallOut(BaseModel):
    call_id: UUID | str
    status: str


class ActiveAlertOut(BaseModel):
    alert: AlertViewOut
    last_position: PositionOut | None
    signal_lost: bool
    call: CallOut | None

    @classmethod
    def of(cls, item: ActiveItem) -> ActiveAlertOut:
        return cls(
            alert=AlertViewOut.of(item.alert),
            last_position=PositionOut.of(item.last_position) if item.last_position else None,
            signal_lost=item.signal_lost,
            call=CallOut(call_id=item.call.call_id, status=item.call.status) if item.call else None,
        )


class HistoryEntryOut(BaseModel):
    from_status: AlertStatus | None
    to_status: AlertStatus
    actor_id: UUID | None
    changed_at: datetime

    @classmethod
    def of(cls, entry: HistoryEntry) -> HistoryEntryOut:
        return cls(
            from_status=entry.from_status,
            to_status=entry.to_status,
            actor_id=UUID(entry.actor_id) if entry.actor_id else None,
            changed_at=entry.changed_at,
        )


class CallRecordOut(BaseModel):
    id: UUID
    status: str
    requested_at: datetime
    answered_at: datetime | None
    ended_at: datetime | None
    duration_sec: int | None

    @classmethod
    def of(cls, call: CallRecord) -> CallRecordOut:
        return cls(
            id=UUID(call.id),
            status=call.status,
            requested_at=call.requested_at,
            answered_at=call.answered_at,
            ended_at=call.ended_at,
            duration_sec=call.duration_sec,
        )


class AlertDetailOut(BaseModel):
    alert: AlertViewOut
    history: list[HistoryEntryOut]
    calls: list[CallRecordOut]
    audio_url: str | None = Field(description="Presigned GET (15 min), or `null`.")

    @classmethod
    def of(cls, detail: AlertDetail) -> AlertDetailOut:
        return cls(
            alert=AlertViewOut.of(detail.alert),
            history=[HistoryEntryOut.of(h) for h in detail.history],
            calls=[CallRecordOut.of(c) for c in detail.calls],
            audio_url=detail.audio_url,
        )


class AlertPageOut(BaseModel):
    items: list[AlertViewOut]
    next_cursor: str | None

    @classmethod
    def of(cls, page: AlertPage) -> AlertPageOut:
        return cls(items=[AlertViewOut.of(v) for v in page.items], next_cursor=page.next_cursor)


# ------------------------------------------------------------------ request bodies
class AcknowledgeIn(BaseModel):
    """An UNCLASSIFIED alert must get a `branch`; `sub_type` must fit the resulting branch."""

    branch: Branch | None = None
    sub_type: str | None = Field(default=None, max_length=40)
    priority: Priority | None = None

    def to_domain(self) -> ActionInput:
        return ActionInput(branch=self.branch, sub_type=self.sub_type, priority=self.priority)


class NoteIn(BaseModel):
    note: str | None = Field(default=None, max_length=MAX_TEXT)

    def to_domain(self) -> ActionInput:
        return ActionInput(note=self.note)


class FalseAlarmIn(BaseModel):
    reason: str = Field(min_length=1, max_length=MAX_TEXT)

    def to_domain(self) -> ActionInput:
        return ActionInput(reason=self.reason)


class CancelIn(BaseModel):
    reason: str | None = Field(default=None, max_length=MAX_TEXT)

    def to_domain(self) -> ActionInput:
        return ActionInput(reason=self.reason)
