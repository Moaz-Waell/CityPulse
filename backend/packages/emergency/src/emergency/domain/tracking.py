"""Live-tracking rules and the realtime ports P4-02 adds (architecture.md §19.8, D6-9) — pure.

Rules
-----
* :class:`GpsThrottle`: a ``gps`` frame less than ``GPS_MIN_INTERVAL_S`` (2 s, server clock) after
  the last **accepted** one is dropped silently. Per socket; ``gps_batch`` is never throttled.
* :class:`AckCounter`: ``ack {seq}`` after every 5th accepted point (batch points count one each).
  When one frame crosses a multiple of 5, a single ``ack`` carries the newest ``seq`` of that
  frame: the whole frame was stored in one ``MULTI``, so the app may cut its buffer up to there.
* :func:`signal_change`: the sweep decision of D6-9.

Ports (typing only; adapters in ``emergency.adapters.realtime.{tracking,signal}`` implement them,
``emergency.main`` wires them to ``app.state.track_store`` / ``app.state.signal_store``):

* :class:`TrackStore` — one ``MULTI`` per accepted point or batch.
* :class:`SignalStore` — the 5 s signal-lost sweep reads and its compare-and-set writes.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol

from emergency.domain.alerts import AlertStatus, TrailPoint
from emergency.domain.frames import GpsPoint

#: SAD Table 4.6: ``ack`` after every 5th accepted point.
ACK_EVERY = 5


class GpsThrottle:
    """Per-socket ``gps`` throttle on a monotonic server clock (seconds)."""

    def __init__(self, min_interval_s: float) -> None:
        self._min = min_interval_s
        self._last: float | None = None

    def accept(self, now: float) -> bool:
        if self._last is not None and now - self._last < self._min:
            return False
        self._last = now
        return True


class AckCounter:
    """Counts stored points of one socket; tells when an ``ack`` is due."""

    def __init__(self, every: int = ACK_EVERY) -> None:
        self._every = every
        self.accepted = 0

    def add(self, points: Sequence[GpsPoint]) -> int | None:
        """Record ``points`` (already stored). Returns the ``seq`` to ack, or ``None``."""
        if not points:
            return None
        before = self.accepted // self._every
        self.accepted += len(points)
        if self.accepted // self._every > before:
            return max(p.seq for p in points)
        return None


def trail_point(point: GpsPoint) -> TrailPoint:
    """The stored shape ``{"seq","lat","lng","acc","ts"}`` (§19.3; ``spd``/``hdg`` dropped)."""
    return TrailPoint(seq=point.seq, lat=point.lat, lng=point.lng, acc=point.acc, ts=point.ts)


def in_seq_order(points: Sequence[GpsPoint]) -> list[GpsPoint]:
    """Batch points in ``seq`` order (stable: equal ``seq`` keep their order)."""
    return sorted(points, key=lambda p: p.seq)


# ------------------------------------------------------------------ signal-lost sweep (D6-9)
class SignalChange(StrEnum):
    LOST = "LOST"
    BACK = "BACK"


def signal_change(*, pos_present: bool, signal_lost: bool) -> SignalChange | None:
    """``pos`` key missing and flag 0 → LOST; key back and flag 1 → BACK; else nothing."""
    if not pos_present and not signal_lost:
        return SignalChange.LOST
    if pos_present and signal_lost:
        return SignalChange.BACK
    return None


@dataclass(frozen=True, slots=True)
class SignalState:
    alert_id: str
    pos_present: bool
    signal_lost: bool


# ------------------------------------------------------------------ ports
@dataclass(frozen=True, slots=True)
class TrackResult:
    """Outcome of :meth:`TrackStore.append`.

    ``status`` is ``None`` when the alert hash is gone. ``stored`` is ``False`` when the alert is
    final (or gone): nothing was written and the socket gets ``status`` + ``4000``. ``busy``: the
    hash kept changing during every retry; nothing was written, the socket stays open (no ``ack``,
    so the app keeps the points and sends them again).
    """

    stored: bool
    status: AlertStatus | None
    closed_at: datetime | None = None
    busy: bool = False


class TrackStore(Protocol):
    """Trail / live position writes (§19.8 "Track"). Every method may raise
    ``RealtimeUnavailable``."""

    async def append(self, alert_id: str, points: Sequence[TrailPoint]) -> TrackResult:
        """Check the alert's status (``HGET``) and, unless final, one ``MULTI``: ``RPUSH`` every
        point in order + ``LTRIM -2000 -1``; for the **newest** point only ``GEOADD
        emergency:live``, ``SET emergency:pos:{id} EX 15`` and ``PUBLISH`` a ``position`` frame.
        Never writes the alert hash."""
        ...

    async def last_seq(self, alert_id: str) -> int:
        """``seq`` of the newest trail point (``LINDEX -1``), ``0`` when the trail is empty."""
        ...


class SignalStore(Protocol):
    """Reads and writes of the signal-lost sweep. Every method may raise ``RealtimeUnavailable``."""

    async def scan(self) -> list[SignalState]:
        """For every member of ``emergency:live``: ``EXISTS pos`` and ``HGET signal_lost``."""
        ...

    async def set_signal(self, alert_id: str, lost: bool) -> bool:
        """Compare-and-set the hash's ``signal_lost`` flag and, in the same ``MULTI``, ``PUBLISH``
        ``signal.lost {id, last_ts}`` / ``signal.back {id}`` on ``emergency:dispatch``.

        Returns ``True`` only if this call flipped the flag (so each change is published once,
        even with several processes); ``False`` if it already had that value, the alert is
        final or gone, or the hash changed meanwhile (the next sweep looks again)."""
        ...


__all__ = [
    "ACK_EVERY",
    "AckCounter",
    "GpsThrottle",
    "SignalChange",
    "SignalState",
    "SignalStore",
    "TrackResult",
    "TrackStore",
    "in_seq_order",
    "signal_change",
    "trail_point",
]
