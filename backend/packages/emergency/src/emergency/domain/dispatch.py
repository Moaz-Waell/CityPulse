"""``emergency:dispatch`` messages and the WebSocket frames they carry.

Message shape (architecture.md §19.7)::

    {"emergency_id": "<uuid>", "console": <frame> | null, "console_to": "<user_id>" | null,
     "citizen": <frame> | null, "close_citizen": 4000 | null}

The Feed Hub (P4-02) sends ``console`` to every console socket, or only to the sockets of user
``console_to``. Each Live Tracking Handler sends ``citizen`` to the sockets of that alert, then
closes them with ``close_citizen``. So a message with ``close_citizen`` must be the **last** one
published for an alert: anything after it never reaches the app.

Frame fields are exactly SAD Table 4.6 (track), Table 4.7 (console) and §19.8 (call frames), plus
``sub_type`` on ``alert.updated`` (architect decision on P4-01; docs sync in the Phase 4 wrap-up).
No frame ever carries ``reporter_phone`` or ``reporter_id``.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from emergency.domain.alerts import Alert, AlertStatus, TrailPoint, iso_z

#: WebSocket close code "alert final" (SAD Table 4.6).
CLOSE_ALERT_FINAL = 4000

Frame = dict[str, Any]


@dataclass(frozen=True, slots=True)
class DispatchMessage:
    """One ``PUBLISH emergency:dispatch``. Frames stay out of ``repr`` (they may hold SDP)."""

    emergency_id: str
    console: Frame | None = field(default=None, repr=False)
    console_to: str | None = None
    citizen: Frame | None = field(default=None, repr=False)
    close_citizen: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "emergency_id": self.emergency_id,
            "console": self.console,
            "console_to": self.console_to,
            "citizen": self.citizen,
            "close_citizen": self.close_citizen,
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, separators=(",", ":"))

    @classmethod
    def from_json(cls, raw: str | bytes) -> DispatchMessage:
        """Parse a published message. Raises :class:`ValueError` if it is not one."""
        try:
            data = json.loads(raw)
        except ValueError:
            raise ValueError("dispatch message is not JSON") from None
        if not isinstance(data, dict) or not isinstance(data.get("emergency_id"), str):
            raise ValueError("dispatch message needs an 'emergency_id' string")
        console, citizen = data.get("console"), data.get("citizen")
        close = data.get("close_citizen")
        to = data.get("console_to")
        if console is not None and not isinstance(console, dict):
            raise ValueError("'console' must be an object or null")
        if citizen is not None and not isinstance(citizen, dict):
            raise ValueError("'citizen' must be an object or null")
        if close is not None and not isinstance(close, int):
            raise ValueError("'close_citizen' must be an integer or null")
        if to is not None and not isinstance(to, str):
            raise ValueError("'console_to' must be a string or null")
        return cls(data["emergency_id"], console, to, citizen, close)


# ------------------------------------------------------------------ console frames (Table 4.7)
def alert_new_frame(alert: Alert) -> Frame:
    return {
        "type": "alert.new",
        "alert": {
            "id": alert.id,
            "branch": alert.branch.value,
            "sub_type": alert.sub_type,
            "priority": alert.priority.value,
            "status": alert.status.value,
            "location": {"lat": alert.lat, "lng": alert.lng},
            "reporter_kyc_status": alert.reporter_kyc_status,
            "created_at": iso_z(alert.created_at),
        },
    }


def alert_updated_frame(alert: Alert) -> Frame:
    """``alert`` is the alert after the change; ``seq`` = the ``seq`` written to the hash."""
    return {
        "type": "alert.updated",
        "id": alert.id,
        "status": alert.status.value,
        "branch": alert.branch.value,
        "sub_type": alert.sub_type,
        "priority": alert.priority.value,
        "handled_by": alert.handled_by,
        "seq": alert.seq,
    }


def position_frame(alert_id: str, point: TrailPoint) -> Frame:
    return {
        "type": "position",
        "id": alert_id,
        "lat": point.lat,
        "lng": point.lng,
        "acc": point.acc,
        "ts": iso_z(point.ts),
    }


def signal_lost_frame(alert_id: str, last_ts: datetime | None) -> Frame:
    return {
        "type": "signal.lost",
        "id": alert_id,
        "last_ts": iso_z(last_ts) if last_ts is not None else None,
    }


def signal_back_frame(alert_id: str) -> Frame:
    return {"type": "signal.back", "id": alert_id}


def call_updated_frame(alert: Alert) -> Frame:
    return {
        "type": "call.updated",
        "id": alert.id,
        "call_id": alert.call_id,
        "status": alert.call_status.value if alert.call_status else None,
    }


def console_call_hangup_frame(alert_id: str, call_id: str, reason: str | None = None) -> Frame:
    """Server → console ``call.hangup {id, call_id, reason?}`` (§19.8)."""
    frame: Frame = {"type": "call.hangup", "id": alert_id, "call_id": call_id}
    if reason is not None:
        frame["reason"] = reason
    return frame


# ------------------------------------------------------------------ app frames (Table 4.6, §19.8)
def status_frame(status: AlertStatus, at: datetime) -> Frame:
    return {"type": "status", "status": status.value, "at": iso_z(at)}


def call_incoming_frame(alert_id: str, call_id: str, ice_servers: list[dict[str, Any]]) -> Frame:
    return {
        "type": "call.incoming",
        "call_id": call_id,
        "emergency_id": alert_id,
        "ice_servers": ice_servers,
    }


def citizen_call_hangup_frame(call_id: str, reason: str | None = None) -> Frame:
    """Server → app ``call.hangup {call_id, reason?}`` (§19.8)."""
    frame: Frame = {"type": "call.hangup", "call_id": call_id}
    if reason is not None:
        frame["reason"] = reason
    return frame


# ------------------------------------------------------------------ message builders
def alert_new(alert: Alert) -> DispatchMessage:
    return DispatchMessage(alert.id, console=alert_new_frame(alert))


def alert_updated(alert: Alert, *, status_at: datetime | None = None) -> DispatchMessage:
    """``alert.updated`` to every console; with ``status_at``, also ``status`` to the citizen.

    For a final alert the citizen sockets are closed with 4000 (publish this message last).
    """
    citizen = status_frame(alert.status, status_at) if status_at is not None else None
    return DispatchMessage(
        alert.id,
        console=alert_updated_frame(alert),
        citizen=citizen,
        close_citizen=CLOSE_ALERT_FINAL if alert.is_final else None,
    )


def position(alert_id: str, point: TrailPoint) -> DispatchMessage:
    return DispatchMessage(alert_id, console=position_frame(alert_id, point))


def signal_lost(alert_id: str, last_ts: datetime | None) -> DispatchMessage:
    return DispatchMessage(alert_id, console=signal_lost_frame(alert_id, last_ts))


def signal_back(alert_id: str) -> DispatchMessage:
    return DispatchMessage(alert_id, console=signal_back_frame(alert_id))


def call_updated(alert: Alert, *, citizen: Frame | None = None) -> DispatchMessage:
    """``call.updated`` to every console, optionally with one frame for the app."""
    return DispatchMessage(alert.id, console=call_updated_frame(alert), citizen=citizen)


def call_incoming(
    alert_id: str, call_id: str, ice_servers: list[dict[str, Any]]
) -> DispatchMessage:
    return DispatchMessage(alert_id, citizen=call_incoming_frame(alert_id, call_id, ice_servers))


def call_hangup_to_console(
    alert_id: str, dispatcher_id: str, call_id: str, reason: str | None = None
) -> DispatchMessage:
    """``call.hangup`` to the call's dispatcher only (``console_to``)."""
    return DispatchMessage(
        alert_id,
        console=console_call_hangup_frame(alert_id, call_id, reason),
        console_to=dispatcher_id,
    )


__all__ = [
    "CLOSE_ALERT_FINAL",
    "DispatchMessage",
    "Frame",
    "alert_new",
    "alert_new_frame",
    "alert_updated",
    "alert_updated_frame",
    "call_hangup_to_console",
    "call_incoming",
    "call_incoming_frame",
    "call_updated",
    "call_updated_frame",
    "citizen_call_hangup_frame",
    "console_call_hangup_frame",
    "position",
    "position_frame",
    "signal_back",
    "signal_back_frame",
    "signal_lost",
    "signal_lost_frame",
    "status_frame",
]
