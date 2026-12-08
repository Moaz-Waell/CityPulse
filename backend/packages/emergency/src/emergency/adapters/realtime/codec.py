"""``Alert`` ⇄ ``emergency:alert:{id}`` hash, and trail points ⇄ JSON (architecture.md §19.3).

Every hash value is a string: ``None`` → ``""`` (and back), booleans ``"0"``/``"1"``, timestamps
UTC ISO 8601 with ``Z``. :func:`encode_alert` writes **every** field, so ``HGETALL`` always shows
the full §19.3 field list; a change never ``HDEL``s a field, it writes ``""``.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import datetime
from typing import Any

from emergency.domain.alerts import (
    Alert,
    AlertStatus,
    Branch,
    CallStatus,
    Priority,
    TrailPoint,
    iso_z,
)

_FLOATS = frozenset({"lat", "lng", "accuracy_m"})
_TIMES = frozenset(
    {
        "created_at",
        "acknowledged_at",
        "dispatched_at",
        "on_scene_at",
        "closed_at",
        "call_requested_at",
        "call_answered_at",
        "call_ended_at",
    }
)
_ENUMS: Mapping[str, Any] = {
    "branch": Branch,
    "priority": Priority,
    "status": AlertStatus,
    "call_status": CallStatus,
}
_REQUIRED = frozenset(
    {
        "id",
        "reporter_id",
        "reporter_kyc_status",
        "branch",
        "priority",
        "status",
        "lat",
        "lng",
        "created_at",
        "seq",
    }
)


class CorruptAlertError(ValueError):
    """A hash is not a valid alert. The message names the field, never its value."""


def encode_value(name: str, value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, datetime):
        return iso_z(value)
    if hasattr(value, "value"):  # StrEnum
        return str(value.value)
    if isinstance(value, float):
        return repr(value)
    return str(value)


def encode_fields(fields: Mapping[str, Any]) -> dict[str, str]:
    """Encode the attribute → value mapping of a :class:`~emergency.domain.ports.Change`."""
    return {name: encode_value(name, value) for name, value in fields.items()}


def encode_alert(alert: Alert) -> dict[str, str]:
    """All §19.3 fields, in order."""
    return {name: encode_value(name, getattr(alert, name)) for name in Alert.FIELDS}


def _decode_value(name: str, raw: str) -> Any:
    if name == "signal_lost":
        return raw == "1"
    if raw == "":
        return None
    if name == "seq":
        return int(raw)
    if name in _FLOATS:
        return float(raw)
    if name in _TIMES:
        return datetime.fromisoformat(raw)
    enum = _ENUMS.get(name)
    if enum is not None:
        return enum(raw)
    return raw


def _text(value: Any) -> str:
    return value.decode() if isinstance(value, bytes) else str(value)


def decode_alert(raw: Mapping[Any, Any]) -> Alert | None:
    """``HGETALL`` result → :class:`Alert`; an empty mapping (missing key) → ``None``."""
    if not raw:
        return None
    fields = {_text(k): _text(v) for k, v in raw.items()}
    values: dict[str, Any] = {}
    for name in Alert.FIELDS:
        text = fields.get(name, "")
        if name in _REQUIRED and text == "":
            raise CorruptAlertError(f"alert hash field '{name}' is missing")
        try:
            values[name] = _decode_value(name, text)
        except ValueError:
            raise CorruptAlertError(f"alert hash field '{name}' is invalid") from None
    return Alert(**values)


def encode_point(point: TrailPoint) -> str:
    """``{"seq","lat","lng","acc","ts"}`` (§19.3) for ``emergency:trail`` and ``emergency:pos``."""
    return json.dumps(point.to_dict(), separators=(",", ":"))


def decode_point(raw: str | bytes) -> TrailPoint:
    """Raises :class:`ValueError` if ``raw`` is not a trail point."""
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("trail point is not a JSON object")
    try:
        acc = data.get("acc")
        return TrailPoint(
            seq=int(data["seq"]),
            lat=float(data["lat"]),
            lng=float(data["lng"]),
            acc=float(acc) if acc is not None else None,
            ts=datetime.fromisoformat(data["ts"]),
        )
    except KeyError, TypeError, ValueError:
        raise ValueError("trail point is missing a field") from None
