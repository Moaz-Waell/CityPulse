"""Ports of the emergency domain (architecture.md §19.1). Adapters live in ``emergency.adapters``.

The one write path
------------------
Every durable change to an alert goes through :meth:`AlertStore.mutate` with a pure function
``fn(alert) -> Change``. The store:

1. ``WATCH``es the alert hash and reads it (missing → :class:`AlertNotFound`);
2. calls ``fn`` (domain errors propagate unchanged);
3. in one ``MULTI``: ``HSET`` the changed fields and ``seq``; one ``XADD emergency.archive`` per
   event with consecutive ``seq`` (``alert.seq + 1`` … ``alert.seq + n``), each carrying the
   **post-change** snapshot; one ``PUBLISH emergency:dispatch`` per message, in order; and when
   :attr:`Change.final`: ``ZREM emergency:live``, ``DEL pos``, ``DEL active``, ``EXPIRE`` alert
   24 h, ``EXPIRE`` trail 7 days;
4. on ``WatchError`` it re-reads and calls ``fn`` **again** (up to 5 retries = 6 attempts), then
   raises :class:`StoreBusy`. So ``fn`` must be pure: no I/O, no side effects.

Build the post-change alert with :meth:`Change.applied_to` when a frame needs it (e.g.
``alert.updated`` carries the new ``seq``).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any, ClassVar, Protocol

from emergency.domain.alerts import (
    Alert,
    AlertStatus,
    AlertView,
    Branch,
    EmergencyError,
    TrailPoint,
)
from emergency.domain.dispatch import DispatchMessage, Frame
from emergency.domain.events import PendingEvent


# ------------------------------------------------------------------ store errors
class AlertNotFound(EmergencyError):  # noqa: N818 - name fixed by the P4-01 task (§19 kernel contract)
    """Unknown alert, or its hash expired (``404 EMERGENCY_NOT_FOUND``)."""

    code: ClassVar[str] = "EMERGENCY_NOT_FOUND"
    status: ClassVar[int] = 404


class StoreBusy(EmergencyError):  # noqa: N818 - name fixed by the P4-01 task (§19 kernel contract)
    """``WATCH`` conflicts did not settle after every retry (``503 SERVICE_UNAVAILABLE``)."""

    code: ClassVar[str] = "SERVICE_UNAVAILABLE"
    status: ClassVar[int] = 503


class RealtimeUnavailable(EmergencyError):  # noqa: N818 - name fixed by the P4-01 task (§19 kernel contract)
    """Redis is down or slow; raised at once while the 5 s memo is set (``503``).

    ``POST /sos`` maps it to ``SOS_UNAVAILABLE``; other routes to ``SERVICE_UNAVAILABLE``.
    """

    code: ClassVar[str] = "SERVICE_UNAVAILABLE"
    status: ClassVar[int] = 503


# ------------------------------------------------------------------ Change
@dataclass(frozen=True, slots=True)
class Change:
    """What one ``mutate`` writes. ``fields`` = :class:`Alert` attribute names → new values.

    ``fields`` never holds ``seq``: the store sets ``seq = alert.seq + len(events)``.
    """

    fields: Mapping[str, Any] = field(default_factory=dict)
    events: tuple[PendingEvent, ...] = ()
    messages: tuple[DispatchMessage, ...] = ()
    final: bool = False

    def __post_init__(self) -> None:
        if "seq" in self.fields or "id" in self.fields:
            raise ValueError("a Change never sets 'seq' or 'id'")
        unknown = set(self.fields) - set(Alert.FIELDS)
        if unknown:
            raise ValueError(f"unknown alert fields: {sorted(unknown)}")

    @property
    def is_empty(self) -> bool:
        return not (self.fields or self.events or self.messages or self.final)

    def applied_to(self, alert: Alert) -> Alert:
        """The alert as the store will write it (fields + ``seq``)."""
        return alert.with_fields({**self.fields, "seq": alert.seq + len(self.events)})

    def then(self, other: Change) -> Change:
        """Both changes in one ``mutate`` (``other``'s fields win; events/messages appended)."""
        return Change(
            fields={**self.fields, **other.fields},
            events=self.events + other.events,
            messages=self.messages + other.messages,
            final=self.final or other.final,
        )


NO_CHANGE = Change()


# ------------------------------------------------------------------ AlertStore
class CreateOutcome(StrEnum):
    NEW = "NEW"  # alert created → 201
    REPLAY = "REPLAY"  # same key + same body → the first 201 again
    ACTIVE_EXISTS = "ACTIVE_EXISTS"  # citizen already has an active alert → 200 with it
    KEY_REUSED = "KEY_REUSED"  # same key + other body → 422 IDEMPOTENCY_KEY_REUSED


@dataclass(frozen=True, slots=True)
class CreateResult:
    """``emergency_id`` is always set (except KEY_REUSED: ``None``).

    ``alert`` is ``None`` for KEY_REUSED and for a REPLAY whose hash already expired (the
    idempotency record and a final alert both live 24 h, so this is rare but possible).
    """

    outcome: CreateOutcome
    emergency_id: str | None
    alert: Alert | None


class AlertStore(Protocol):
    """Realtime alert state in Redis (§19.3).

    Every method may raise :class:`RealtimeUnavailable`.
    """

    async def create(self, alert: Alert, idem_key: str, body_hash: str) -> CreateResult:
        """Intake (§19.4 steps 3 and 4): ``WATCH`` idem + active keys, then one ``MULTI`` with the
        idempotency record, the active key, the hash (``seq`` 1), ``pos`` (``EX 15``), trail
        point ``seq`` 0, ``GEOADD``, ``ALERT_RECEIVED`` and ``alert.new``. Retried once."""
        ...

    async def get(self, alert_id: str) -> Alert | None: ...

    async def get_active_for(self, user_id: str) -> Alert | None:
        """The citizen's active (non-final) alert, or ``None``."""
        ...

    async def active_ids(self) -> list[str]:
        """Members of ``emergency:live`` (= active alert ids), unordered."""
        ...

    async def last_point(self, alert_id: str) -> TrailPoint | None:
        """``LINDEX emergency:trail:{id} -1``."""
        ...

    async def mutate(self, alert_id: str, fn: Callable[[Alert], Change]) -> Alert:
        """The single write path (see module doc). Returns the alert as written.

        An empty change writes nothing and returns the alert unchanged.
        """
        ...


class DispatchBus(Protocol):
    """``PUBLISH emergency:dispatch`` for frames that change no alert state (e.g. call relays)."""

    async def publish(self, message: DispatchMessage) -> None: ...


# ------------------------------------------------------------------ CallSignalling (§19.8)
class CallSignalling(Protocol):
    """P4-02's WebSocket handlers hand parsed ``call.*`` frames here; P4-03 implements it and owns
    the sender checks (current ``call_id``, console sender = ``call_dispatcher_id``, app sender =
    reporter). Implementations never log SDP or ICE candidates."""

    async def console_frame(self, alert_id: str, user_id: str, frame: Frame) -> None: ...

    async def citizen_frame(self, alert_id: str, user_id: str, frame: Frame) -> None: ...

    async def delivered(self, alert_id: str, call_id: str) -> None:
        """The track handler wrote ``call.incoming`` to at least one app socket."""
        ...


class NullCallSignalling:
    """Default until P4-03 wires the real one: drops every frame."""

    async def console_frame(self, alert_id: str, user_id: str, frame: Frame) -> None:
        return None

    async def citizen_frame(self, alert_id: str, user_id: str, frame: Frame) -> None:
        return None

    async def delivered(self, alert_id: str, call_id: str) -> None:
        return None


# ------------------------------------------------------------------ HistoryReader (PostgreSQL)
@dataclass(frozen=True, slots=True)
class HistoryEntry:
    from_status: AlertStatus | None
    to_status: AlertStatus
    actor_id: str | None
    changed_at: datetime


@dataclass(frozen=True, slots=True)
class CallRecord:
    id: str
    status: str
    requested_at: datetime
    answered_at: datetime | None
    ended_at: datetime | None
    duration_sec: int | None


@dataclass(frozen=True, slots=True)
class HistoryQuery:
    """``GET /history`` filters; ``after`` = decoded cursor ``(created_at, id)``."""

    since: datetime
    until: datetime
    limit: int
    branch: Branch | None = None
    status: AlertStatus | None = None
    after: tuple[datetime, str] | None = None


@dataclass(frozen=True, slots=True)
class HistoryPage:
    items: list[AlertView]
    #: ``(created_at, id)`` of the last item when more rows exist, else ``None``.
    next_after: tuple[datetime, str] | None


class HistoryReader(Protocol):
    """SELECT-only reads of ``citypulse_db.emergency`` (login ``emergency_svc``, D4-6)."""

    async def alert(self, alert_id: str) -> AlertView | None:
        """The archived alert, or ``None``; the view never holds ``reporter_phone``."""
        ...

    async def audio_key(self, alert_id: str) -> str | None: ...

    async def history(self, alert_id: str) -> list[HistoryEntry]: ...

    async def calls(self, alert_id: str) -> list[CallRecord]: ...

    async def search(self, query: HistoryQuery) -> HistoryPage: ...


__all__ = [
    "NO_CHANGE",
    "AlertNotFound",
    "AlertStore",
    "CallRecord",
    "CallSignalling",
    "Change",
    "CreateOutcome",
    "CreateResult",
    "DispatchBus",
    "HistoryEntry",
    "HistoryPage",
    "HistoryQuery",
    "HistoryReader",
    "NullCallSignalling",
    "RealtimeUnavailable",
    "StoreBusy",
]
