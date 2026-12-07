"""``civic.intake`` message contract: ``civic.report.submitted`` v1 (SAD Table 4.8, §17).

Produced by ``POST /api/civic/tickets`` (report or upvote, D6-6), consumed by the worker's
``civic-workers`` group. :meth:`IntakeMessage.from_data` is strict: a missing or unknown field,
a wrong type or a broken rule raises :class:`ValueError` (the worker turns it into a
``PermanentError``). Error messages name the field, never its value (PII).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from civic.domain.geo import LatLng
from civic.domain.media import is_media_key

STREAM = "civic.intake"
GROUP = "civic-workers"
MESSAGE_TYPE = "civic.report.submitted"
VERSION = 1
PRODUCER = "civic"
#: Approximate stream cap (architecture.md §4.4).
STREAM_MAXLEN = 100_000
#: Photos per report (1-3) and per upvote (0-3).
MAX_MEDIA = 3

FIELDS = (
    "receipt_id",
    "reporter_id",
    "category_id",
    "location",
    "landmark_text",
    "media_keys",
    "upvote_ticket_id",
    "submitted_at",
)


def _iso_z(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat().replace("+00:00", "Z")


@dataclass(frozen=True, slots=True)
class IntakeMessage:
    """A queued report (``category_id`` set) or upvote (``upvote_ticket_id`` set)."""

    receipt_id: UUID
    reporter_id: UUID
    category_id: int | None
    location: LatLng
    landmark_text: str | None
    media_keys: tuple[str, ...]
    upvote_ticket_id: UUID | None
    submitted_at: datetime

    def __post_init__(self) -> None:
        if (self.category_id is None) == (self.upvote_ticket_id is None):
            raise ValueError("exactly one of 'category_id' and 'upvote_ticket_id' is required")
        if self.category_id is not None and self.category_id < 1:
            raise ValueError("field 'category_id' must be a positive integer")
        low = 1 if self.is_report else 0
        if not low <= len(self.media_keys) <= MAX_MEDIA:
            raise ValueError(f"field 'media_keys' must hold {low}-{MAX_MEDIA} keys")
        if len(set(self.media_keys)) != len(self.media_keys):
            raise ValueError("field 'media_keys' has duplicates")
        if not all(is_media_key(k) for k in self.media_keys):
            raise ValueError("field 'media_keys' has a malformed key")
        lat, lng = self.location.lat, self.location.lng
        if not (math.isfinite(lat) and math.isfinite(lng)):
            raise ValueError("field 'location' must hold finite numbers")
        if not (-90.0 <= lat <= 90.0 and -180.0 <= lng <= 180.0):
            raise ValueError("field 'location' is out of range")
        if self.landmark_text is not None and not self.landmark_text.strip():
            raise ValueError("field 'landmark_text' must be null or non-empty")
        if self.submitted_at.utcoffset() is None:
            raise ValueError("field 'submitted_at' has no UTC offset")

    @property
    def is_report(self) -> bool:
        return self.category_id is not None

    @property
    def is_upvote(self) -> bool:
        return self.upvote_ticket_id is not None

    def to_data(self) -> dict[str, Any]:
        """The JSON object that goes into the envelope's ``data`` field."""
        return {
            "receipt_id": str(self.receipt_id),
            "reporter_id": str(self.reporter_id),
            "category_id": self.category_id,
            "location": {"lat": self.location.lat, "lng": self.location.lng},
            "landmark_text": self.landmark_text,
            "media_keys": list(self.media_keys),
            "upvote_ticket_id": None
            if self.upvote_ticket_id is None
            else str(self.upvote_ticket_id),
            "submitted_at": _iso_z(self.submitted_at),
        }

    @classmethod
    def from_data(cls, data: Any) -> IntakeMessage:
        """Parse ``data`` strictly. Raises :class:`ValueError`."""
        if not isinstance(data, dict):
            raise ValueError("data is not a JSON object")
        unknown = sorted(set(data) - set(FIELDS))
        if unknown:
            raise ValueError(f"unknown field(s): {', '.join(map(str, unknown))}")
        missing = [f for f in FIELDS if f not in data]
        if missing:
            raise ValueError(f"missing field(s): {', '.join(missing)}")
        return cls(
            receipt_id=_uuid(data, "receipt_id"),
            reporter_id=_uuid(data, "reporter_id"),
            category_id=_optional_int(data, "category_id"),
            location=_location(data),
            landmark_text=_optional_str(data, "landmark_text"),
            media_keys=_keys(data),
            upvote_ticket_id=None
            if data["upvote_ticket_id"] is None
            else _uuid(data, "upvote_ticket_id"),
            submitted_at=_moment(data, "submitted_at"),
        )


def _uuid(data: dict[str, Any], name: str) -> UUID:
    value = data[name]
    if not isinstance(value, str):
        raise ValueError(f"field '{name}' must be a UUID string")
    try:
        return UUID(value)
    except ValueError:
        raise ValueError(f"field '{name}' must be a UUID string") from None


def _optional_int(data: dict[str, Any], name: str) -> int | None:
    value = data[name]
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"field '{name}' must be an integer or null")
    return value


def _optional_str(data: dict[str, Any], name: str) -> str | None:
    value = data[name]
    if value is not None and not isinstance(value, str):
        raise ValueError(f"field '{name}' must be a string or null")
    return value


def _number(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValueError(f"field '{name}' must be a number")
    return float(value)


def _location(data: dict[str, Any]) -> LatLng:
    value = data["location"]
    if not isinstance(value, dict) or set(value) != {"lat", "lng"}:
        raise ValueError("field 'location' must be {lat, lng}")
    return LatLng(
        lat=_number(value["lat"], "location.lat"), lng=_number(value["lng"], "location.lng")
    )


def _keys(data: dict[str, Any]) -> tuple[str, ...]:
    value = data["media_keys"]
    if not isinstance(value, list) or not all(isinstance(k, str) for k in value):
        raise ValueError("field 'media_keys' must be a list of strings")
    return tuple(value)


def _moment(data: dict[str, Any], name: str) -> datetime:
    value = data[name]
    if not isinstance(value, str):
        raise ValueError(f"field '{name}' must be an ISO 8601 string")
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        raise ValueError(f"field '{name}' must be an ISO 8601 string") from None
