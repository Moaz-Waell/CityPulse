"""The stream entry envelope (SAD §4.6): ``type, v, producer, trace_id, occurred_at, data``."""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from citypulse_common.tracing import get_trace_id, new_trace_id

ENVELOPE_FIELDS = ("type", "v", "producer", "trace_id", "occurred_at", "data")


class EnvelopeError(ValueError):
    """An entry is not a valid envelope. The message names the field, never its value (PII)."""


def _text(value: str | bytes) -> str:
    if isinstance(value, bytes):
        return value.decode("utf-8")
    value.encode("utf-8")  # fails on surrogates left by a client using surrogateescape
    return value


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _trace_id() -> str:
    return get_trace_id() or new_trace_id()


@dataclass(frozen=True, slots=True)
class Envelope:
    """One stream message. ``data`` and ``extra`` stay out of ``repr`` because they can hold PII."""

    type: str
    producer: str
    data: dict[str, Any] = field(repr=False)
    v: int = 1
    trace_id: str = field(default_factory=_trace_id)
    occurred_at: datetime = field(default_factory=_utc_now)
    #: Entry fields this version does not know; kept so a replay loses nothing.
    extra: Mapping[str, str] = field(default_factory=dict, repr=False)

    def __post_init__(self) -> None:
        for name in ("type", "producer", "trace_id"):
            if not getattr(self, name):
                raise EnvelopeError(f"field '{name}' is empty")
        if self.v < 1:
            raise EnvelopeError("field 'v' must be a positive integer")
        if self.occurred_at.utcoffset() is None:
            raise EnvelopeError("field 'occurred_at' has no UTC offset")

    def to_fields(self) -> dict[str, str]:
        """Return the flat string mapping that goes into ``XADD``."""
        return {
            **self.extra,
            "type": self.type,
            "v": str(self.v),
            "producer": self.producer,
            "trace_id": self.trace_id,
            "occurred_at": self.occurred_at.astimezone(UTC).isoformat().replace("+00:00", "Z"),
            "data": json.dumps(self.data, ensure_ascii=False, separators=(",", ":")),
        }

    @classmethod
    def from_fields(cls, fields: Mapping[Any, Any]) -> Envelope:
        """Parse an entry (``str`` or ``bytes`` fields). Raises :class:`EnvelopeError`."""
        # `from None` everywhere: the original errors quote the offending value.
        try:
            raw = {_text(k): _text(v) for k, v in fields.items()}
        except UnicodeError:
            raise EnvelopeError("entry is not valid UTF-8") from None
        for name in ENVELOPE_FIELDS:
            if name not in raw:
                raise EnvelopeError(f"field '{name}' is missing")
        try:
            version = int(raw["v"])
        except ValueError:
            raise EnvelopeError("field 'v' must be a positive integer") from None
        try:
            occurred_at = datetime.fromisoformat(raw["occurred_at"])
        except ValueError:
            raise EnvelopeError("field 'occurred_at' is not ISO 8601") from None
        try:
            data = json.loads(raw["data"])
        except ValueError:
            raise EnvelopeError("field 'data' is not JSON") from None
        if not isinstance(data, dict):
            raise EnvelopeError("field 'data' is not a JSON object")
        return cls(
            type=raw["type"],
            producer=raw["producer"],
            data=data,
            v=version,
            trace_id=raw["trace_id"],
            occurred_at=occurred_at,
            extra={k: v for k, v in raw.items() if k not in ENVELOPE_FIELDS},
        )


__all__ = ["ENVELOPE_FIELDS", "Envelope", "EnvelopeError"]
