"""Inbound WebSocket frames (SAD Tables 4.6 and 4.7, architecture.md §19.8) — pure parsing.

Every parser takes the raw text of one frame and returns a typed object, or ``None`` when the
frame is malformed or unknown on that channel (the handler drops and counts it, never echoes it).

* ``auth`` (both channels, first frame only) → :class:`AuthFrame`
* ``pong`` (both) → :class:`PongFrame`
* track only: ``gps`` → :class:`GpsFrame`, ``gps_batch`` (1..50 points) →
  :class:`GpsBatchFrame`, app call frames
  ``call.answer|call.reject|call.ice|call.hangup|call.connected`` → :class:`CallFrame`
* console only: ``call.offer|call.ice|call.hangup|call.connected`` (with alert ``id``) →
  :class:`CallFrame`

Call frames are re-built with only their §19.8 fields, so an unknown key never travels further.
Their ``sdp`` / ``candidate`` are kept out of every ``repr`` and are never logged.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

from emergency.domain.dispatch import Frame

#: SAD Table 4.6: a ``gps_batch`` carries at most 50 points; a bigger one is dropped whole.
GPS_BATCH_MAX = 50
#: Longest accepted ``call_id`` / ``reason`` / ``token`` string (the frame cap is 16 KB anyway).
_MAX_ID_LEN = 64
_MAX_REASON_LEN = 64
_MAX_ACC_M = 100_000.0


@dataclass(frozen=True, slots=True)
class AuthFrame:
    token: str = field(repr=False)


@dataclass(frozen=True, slots=True)
class PongFrame:
    pass


@dataclass(frozen=True, slots=True)
class GpsPoint:
    """One fix from the app. ``spd`` / ``hdg`` are accepted on the wire but not stored (§19.3)."""

    seq: int
    lat: float
    lng: float
    acc: float | None
    ts: datetime


@dataclass(frozen=True, slots=True)
class GpsFrame:
    point: GpsPoint


@dataclass(frozen=True, slots=True)
class GpsBatchFrame:
    #: Sorted by ``seq`` (ties keep their order), 1..50 points.
    points: tuple[GpsPoint, ...]


@dataclass(frozen=True, slots=True)
class CallFrame:
    """A ``call.*`` signalling frame. ``alert_id`` is the console frame's ``id`` (``None`` on the
    track channel, where the alert is the socket's). ``frame`` goes to ``CallSignalling``."""

    type: str
    call_id: str
    alert_id: str | None
    frame: Frame = field(repr=False)


InboundFrame = AuthFrame | PongFrame | GpsFrame | GpsBatchFrame | CallFrame

#: §19.8 call frames per side: type → (payload field, required?) beyond ``call_id``.
_APP_CALL: dict[str, tuple[str | None, bool]] = {
    "call.answer": ("sdp", True),
    "call.reject": (None, False),
    "call.ice": ("candidate", True),
    "call.hangup": ("reason", False),
    "call.connected": (None, False),
}
_CONSOLE_CALL: dict[str, tuple[str | None, bool]] = {
    "call.offer": ("sdp", True),
    "call.ice": ("candidate", True),
    "call.hangup": ("reason", False),
    "call.connected": (None, False),
}


# ------------------------------------------------------------------ helpers
def _load(raw: str) -> dict[str, Any] | None:
    try:
        data = json.loads(raw)
    except ValueError:
        return None
    if not isinstance(data, dict) or not isinstance(data.get("type"), str):
        return None
    return data


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _short_text(value: Any, limit: int) -> str | None:
    if isinstance(value, str) and 0 < len(value) <= limit:
        return value
    return None


def _uuid(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    try:
        return str(UUID(value))
    except ValueError:
        return None


def _timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        moment = datetime.fromisoformat(value)
    except ValueError:
        return None
    return moment if moment.tzinfo is not None else None


def parse_point(data: Any) -> GpsPoint | None:
    """One ``gps`` object: ``seq`` ≥ 0, ``lat`` -90..90, ``lng`` -180..180, ``acc`` ≥ 0 or absent,
    ``ts`` ISO 8601 with an offset."""
    if not isinstance(data, dict):
        return None
    seq = data.get("seq")
    if isinstance(seq, bool) or not isinstance(seq, int) or seq < 0:
        return None
    lat, lng = _number(data.get("lat")), _number(data.get("lng"))
    if lat is None or lng is None or not (-90 <= lat <= 90) or not (-180 <= lng <= 180):
        return None
    acc: float | None = None
    if data.get("acc") is not None:
        acc = _number(data.get("acc"))
        if acc is None or not (0 <= acc <= _MAX_ACC_M):
            return None
    ts = _timestamp(data.get("ts"))
    if ts is None:
        return None
    return GpsPoint(seq=seq, lat=lat, lng=lng, acc=acc, ts=ts)


def _call(
    data: dict[str, Any], spec: dict[str, tuple[str | None, bool]], *, console: bool
) -> CallFrame | None:
    kind: str = data["type"]
    payload_spec = spec.get(kind)
    if payload_spec is None:
        return None
    call_id = _short_text(data.get("call_id"), _MAX_ID_LEN)
    if call_id is None:
        return None
    frame: Frame = {"type": kind, "call_id": call_id}
    alert_id: str | None = None
    if console:
        alert_id = _uuid(data.get("id"))
        if alert_id is None:
            return None
        frame = {"type": kind, "id": alert_id, "call_id": call_id}
    name, required = payload_spec
    if name is not None:
        value = data.get(name)
        if name == "sdp":
            if not isinstance(value, str) or not value:
                return None
            frame["sdp"] = value
        elif name == "candidate":
            # RTCIceCandidateInit object (browser) or the bare candidate string (some clients)
            if not isinstance(value, dict | str) or not value:
                return None
            frame["candidate"] = value
        elif value is not None:  # reason (optional)
            reason = _short_text(value, _MAX_REASON_LEN)
            if reason is None:
                return None
            frame["reason"] = reason
        elif required:
            return None
    return CallFrame(type=kind, call_id=call_id, alert_id=alert_id, frame=frame)


# ------------------------------------------------------------------ public parsers
def parse_auth(raw: str) -> AuthFrame | None:
    """The first frame of both channels: ``{"type":"auth","token":"…"}``."""
    data = _load(raw)
    if data is None or data["type"] != "auth":
        return None
    token = data.get("token")
    if not isinstance(token, str) or not token:
        return None
    return AuthFrame(token)


def parse_track(raw: str) -> InboundFrame | None:
    """A frame on ``/ws/emergency/{id}/track`` after auth."""
    data = _load(raw)
    if data is None:
        return None
    kind = data["type"]
    if kind == "pong":
        return PongFrame()
    if kind == "gps":
        point = parse_point(data)
        return GpsFrame(point) if point is not None else None
    if kind == "gps_batch":
        raw_points = data.get("points")
        if not isinstance(raw_points, list) or not 0 < len(raw_points) <= GPS_BATCH_MAX:
            return None
        points = [parse_point(p) for p in raw_points]
        valid = [p for p in points if p is not None]
        if len(valid) != len(points):
            return None
        return GpsBatchFrame(tuple(sorted(valid, key=lambda p: p.seq)))
    if kind.startswith("call."):
        return _call(data, _APP_CALL, console=False)
    return None


def parse_console(raw: str) -> InboundFrame | None:
    """A frame on ``/ws/emergency/console`` after auth."""
    data = _load(raw)
    if data is None:
        return None
    kind = data["type"]
    if kind == "pong":
        return PongFrame()
    if kind.startswith("call."):
        return _call(data, _CONSOLE_CALL, console=True)
    return None


__all__ = [
    "GPS_BATCH_MAX",
    "AuthFrame",
    "CallFrame",
    "GpsBatchFrame",
    "GpsFrame",
    "GpsPoint",
    "InboundFrame",
    "PongFrame",
    "parse_auth",
    "parse_console",
    "parse_point",
    "parse_track",
]
