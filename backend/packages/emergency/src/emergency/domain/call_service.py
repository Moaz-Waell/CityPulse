"""FR-13 Call controller use cases (ADR-011, architecture.md §19.8): start a call, the
:class:`~emergency.domain.ports.CallSignalling` sender checks and relays, and the 1 s deadline
tick. Pure Python; every state change goes through :meth:`AlertStore.mutate` with the kernel's
:mod:`~emergency.domain.call_state` functions.

Beyond the kernel (no kernel edit, composed with :meth:`Change.then`):

* ``POST /{id}/call`` also sends ``call.updated`` (QUEUED) to every console; the kernel's
  ``request`` sends only ``call.incoming``.
* A terminal status reaches the side that did not end the call: a ``call.hangup`` / ``call.reject``
  from one peer is relayed to the other **in the same** ``mutate``; a deadline
  (``CITIZEN_OFFLINE``, ``NO_ANSWER``) sends ``call.hangup {reason}`` to both peers.

"Connected from both sides" has no hash field (§19.3), so the sides that already sent
``call.connected`` are kept in this process's memory, keyed by ``(alert_id, call_id)``. The side is
added **before** the ``await``, so two frames arriving together both count. Entries are removed
when the call reaches IN_PROGRESS or a terminal status, and when the alert leaves the live set.
One emergency process is assumed (accepted limit, P4-03 report §6). The RINGING deadline counts
from ``call_requested_at`` (kernel ``expire`` without ``ringing_since``), so ringing lasts at most
30 s and at least 30 s minus the delivery time.

Logs carry ids, frame types, statuses and reasons only: never SDP, ICE candidates, phone or token.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Protocol
from uuid import uuid4

from emergency.domain import call_state, dispatch
from emergency.domain.alerts import ACTIVE_CALL_STATUSES, Alert, CallStatus
from emergency.domain.call_state import CallReason, Side
from emergency.domain.dispatch import DispatchMessage, Frame
from emergency.domain.events import ArchiveType
from emergency.domain.ports import NO_CHANGE, AlertNotFound, AlertStore, Change, DispatchBus

log = logging.getLogger(__name__)


class VoiceMode(StrEnum):
    """``VOICE_PROVIDER`` (CLAUDE.md §9)."""

    FAKE = "fake"
    WEBRTC = "webrtc"


class FakeTimeline(Protocol):
    """``VOICE_PROVIDER=fake``: the next status of the alert's call at ``now`` (one step)."""

    def step(self, alert: Alert, now: datetime) -> Change: ...


class CallStore(Protocol):
    """The part of :class:`AlertStore` this service uses."""

    async def get(self, alert_id: str) -> Alert | None: ...

    async def active_ids(self) -> list[str]: ...

    async def mutate(self, alert_id: str, fn: Callable[[Alert], Change]) -> Alert: ...


@dataclass(frozen=True, slots=True)
class CallStarted:
    """``202`` body of ``POST /{id}/call``."""

    call_id: str
    status: CallStatus
    ice_servers: list[dict[str, Any]]


#: Frame types each side may send (§19.8); anything else is dropped as ``wrong_side``.
CONSOLE_TYPES = frozenset({"call.offer", "call.ice", "call.hangup", "call.connected"})
CITIZEN_TYPES = frozenset(
    {"call.answer", "call.reject", "call.ice", "call.hangup", "call.connected"}
)
_RELAY_ONLY = frozenset({"call.offer", "call.answer", "call.ice"})


def parse_ice_servers(value: Any) -> list[dict[str, Any]]:
    """Check ``WEBRTC_ICE_SERVERS`` (already JSON-decoded by the settings): a non-empty list of
    objects whose ``urls`` is a string or a non-empty list of strings. Raises :class:`ValueError`
    at startup instead of handing a broken config to every client."""
    if not isinstance(value, list) or not value:
        raise ValueError("WEBRTC_ICE_SERVERS must be a non-empty JSON list")
    for server in value:
        urls = server.get("urls") if isinstance(server, dict) else None
        ok = (isinstance(urls, str) and urls) or (
            isinstance(urls, list) and urls and all(isinstance(u, str) and u for u in urls)
        )
        if not ok:
            raise ValueError("every WEBRTC_ICE_SERVERS entry needs 'urls' (string or list)")
    return [dict(server) for server in value]


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _new_id() -> str:
    return str(uuid4())


class CallService:
    """Implements :class:`~emergency.domain.ports.CallSignalling` and the call use cases."""

    def __init__(
        self,
        store: CallStore | AlertStore,
        bus: DispatchBus,
        *,
        mode: VoiceMode,
        ice_servers: Sequence[Mapping[str, Any]],
        delivery_timeout_s: float,
        ring_timeout_s: float,
        fake_voice: FakeTimeline | None = None,
        clock: Callable[[], datetime] = _utc_now,
        new_id: Callable[[], str] = _new_id,
    ) -> None:
        if mode is VoiceMode.FAKE and fake_voice is None:
            raise ValueError("VOICE_PROVIDER=fake needs the fake timeline")
        self._store = store
        self._bus = bus
        self._mode = mode
        self._ice = parse_ice_servers(list(ice_servers))
        self._delivery_s = delivery_timeout_s
        self._ring_s = ring_timeout_s
        self._fake = fake_voice
        self._clock = clock
        self._new_id = new_id
        self._connected: dict[tuple[str, str], set[Side]] = {}

    @property
    def mode(self) -> VoiceMode:
        return self._mode

    @property
    def pending_connected(self) -> int:
        """Calls with one side connected (tests, report)."""
        return len(self._connected)

    # ------------------------------------------------------------------ POST /{id}/call
    async def request(self, alert_id: str, dispatcher_id: str) -> CallStarted:
        """QUEUED + ``CALL_REQUESTED`` + ``call.updated``; ``call.incoming`` only with webrtc.

        Raises ``AlertNotFound``, ``AlertFinalError``, ``CallInProgressError``, ``StoreBusy``,
        ``RealtimeUnavailable``. The id and time are fixed outside ``fn`` (``fn`` re-runs on a
        ``WatchError``), so the ``202`` names the call that was written.
        """
        call_id, now = self._new_id(), self._clock()
        ice = self._ice

        def fn(alert: Alert) -> Change:
            change = call_state.request(alert, call_id, dispatcher_id, now, ice)
            updated = dispatch.call_updated(change.applied_to(alert))
            incoming = change.messages if self._mode is VoiceMode.WEBRTC else ()
            return Change(fields=change.fields, events=change.events, messages=(updated, *incoming))

        await self._store.mutate(alert_id, fn)
        self._log_status(alert_id, call_id, CallStatus.QUEUED, None)
        return CallStarted(call_id, CallStatus.QUEUED, [dict(s) for s in ice])

    # ------------------------------------------------------------------ CallSignalling
    async def delivered(self, alert_id: str, call_id: str) -> None:
        if self._mode is not VoiceMode.WEBRTC:
            return
        now = self._clock()
        await self._apply(alert_id, call_id, lambda a: call_state.delivered(a, call_id, now))

    async def console_frame(self, alert_id: str, user_id: str, frame: Frame) -> None:
        await self._frame(alert_id, user_id, frame, Side.CONSOLE)

    async def citizen_frame(self, alert_id: str, user_id: str, frame: Frame) -> None:
        await self._frame(alert_id, user_id, frame, Side.CITIZEN)

    async def _frame(self, alert_id: str, user_id: str, frame: Frame, side: Side) -> None:
        kind = str(frame.get("type"))
        call_id = frame.get("call_id")
        allowed = CONSOLE_TYPES if side is Side.CONSOLE else CITIZEN_TYPES
        if self._mode is not VoiceMode.WEBRTC:
            return self._drop(kind, side, "fake_provider", alert_id)
        if kind not in allowed or not isinstance(call_id, str):
            return self._drop(kind, side, "wrong_side", alert_id)
        alert = await self._store.get(alert_id)
        reason = _sender_problem(alert, call_id, user_id, side)
        if reason is not None or alert is None:
            return self._drop(kind, side, reason or "unknown_alert", alert_id)

        if kind in _RELAY_ONLY:
            await self._bus.publish(_relay(alert, frame, side))
            return None
        now = self._clock()
        if kind == "call.connected":
            sides = self._connected.setdefault((alert_id, call_id), set())
            sides.add(side)  # before any await: a frame arriving meanwhile sees this side
            peers = frozenset(sides)
            changed = await self._apply(
                alert_id,
                call_id,
                lambda a: call_state.connected(a, call_id, side, now, peers_connected=peers),
            )
            if changed:
                self._connected.pop((alert_id, call_id), None)
            return None

        reason_field = frame.get("reason")
        hang_reason = reason_field if isinstance(reason_field, str) else None

        def end(a: Alert) -> Change:
            change = (
                call_state.rejected(a, call_id, now)
                if kind == "call.reject"
                else call_state.hangup(a, call_id, now, hang_reason)
            )
            if change.is_empty:
                return change
            return change.then(Change(messages=(_relay(a, frame, side),)))

        if not await self._apply(alert_id, call_id, end):
            self._drop(kind, side, "call_not_active", alert_id)
        return None

    # ------------------------------------------------------------------ 1 s deadline tick
    async def tick(self) -> None:
        """One pass over the live alerts (§19.8 timers; ``fake`` timeline instead in fake mode).
        Also forgets "connected" memory of alerts no longer live."""
        live = set(await self._store.active_ids())
        for key in [k for k in self._connected if k[0] not in live]:
            del self._connected[key]
        for alert_id in live:
            try:
                alert = await self._store.get(alert_id)
            except AlertNotFound:
                continue
            if alert is None or alert.is_final:
                self._forget(alert_id)
                continue
            if not alert.has_active_call or alert.call_id is None:
                continue
            await self._tick_one(alert_id, alert.call_id)

    async def _tick_one(self, alert_id: str, call_id: str) -> None:
        now = self._clock()
        if self._mode is VoiceMode.FAKE:
            fake = self._fake
            if fake is None:  # pragma: no cover - checked in __init__
                return
            await self._apply(alert_id, call_id, lambda a: fake.step(a, now))
            return

        def expire(a: Alert) -> Change:
            change = call_state.expire(
                a, now, delivery_timeout_s=self._delivery_s, ring_timeout_s=self._ring_s
            )
            if change.is_empty or a.call_id is None:
                return change
            reason = _event_reason(change)
            hangups: list[DispatchMessage] = [
                DispatchMessage(a.id, citizen=dispatch.citizen_call_hangup_frame(a.call_id, reason))
            ]
            if a.call_dispatcher_id is not None:
                hangups.append(
                    dispatch.call_hangup_to_console(a.id, a.call_dispatcher_id, a.call_id, reason)
                )
            return change.then(Change(messages=tuple(hangups)))

        try:
            await self._apply(alert_id, call_id, expire)
        except AlertNotFound:
            self._forget(alert_id)

    # ------------------------------------------------------------------ helpers
    async def _apply(self, alert_id: str, call_id: str, fn: Callable[[Alert], Change]) -> bool:
        """``mutate`` with ``fn``; logs the status the committed attempt wrote. Returns whether
        the call status changed. ``AlertNotFound`` counts as no change."""
        last: list[Change] = []

        def tracked(alert: Alert) -> Change:
            change = fn(alert)
            last[:] = [change]
            return change

        try:
            await self._store.mutate(alert_id, tracked)
        except AlertNotFound:
            return False
        change = last[0] if last else NO_CHANGE
        status = change.fields.get("call_status")
        if status is None:
            return False
        status = CallStatus(status)
        self._log_status(alert_id, call_id, status, _event_reason(change))
        if status not in ACTIVE_CALL_STATUSES or status is CallStatus.IN_PROGRESS:
            self._connected.pop((alert_id, call_id), None)
        return True

    def _forget(self, alert_id: str) -> None:
        for key in [k for k in self._connected if k[0] == alert_id]:
            del self._connected[key]

    @staticmethod
    def _log_status(alert_id: str, call_id: str, status: CallStatus, reason: str | None) -> None:
        log.info(
            "call status",
            extra={
                "emergency_id": alert_id,
                "call_id": call_id,
                "status": status.value,
                "reason": reason,
            },
        )

    @staticmethod
    def _drop(kind: str, side: Side, reason: str, alert_id: str) -> None:
        log.info(
            "call frame dropped",
            extra={
                "frame_type": kind[:40],
                "side": side.value,
                "reason": reason,
                "emergency_id": alert_id,
            },
        )


def _sender_problem(alert: Alert | None, call_id: str, user_id: str, side: Side) -> str | None:
    """CLAUDE.md §6 sender checks, first failure wins."""
    if alert is None:
        return "unknown_alert"
    if alert.call_id is None or alert.call_id != call_id:
        return "not_current_call"
    if not alert.has_active_call:
        return "call_not_active"
    if side is Side.CONSOLE and user_id != alert.call_dispatcher_id:
        return "not_call_dispatcher"
    if side is Side.CITIZEN and user_id != alert.reporter_id:
        return "not_reporter"
    return None


def _relay(alert: Alert, frame: Frame, side: Side) -> DispatchMessage:
    """Console frame → the app (``id`` removed); app frame → the call's dispatcher (``id`` set)."""
    if side is Side.CONSOLE:
        return DispatchMessage(alert.id, citizen={k: v for k, v in frame.items() if k != "id"})
    return DispatchMessage(
        alert.id, console={**frame, "id": alert.id}, console_to=alert.call_dispatcher_id
    )


def _event_reason(change: Change) -> str | None:
    for event in change.events:
        if event.type is ArchiveType.CALL_STATUS:
            reason = event.detail.get("reason")
            return reason if isinstance(reason, str) else None
    return None


__all__ = [
    "CITIZEN_TYPES",
    "CONSOLE_TYPES",
    "CallReason",
    "CallService",
    "CallStarted",
    "CallStore",
    "FakeTimeline",
    "VoiceMode",
    "parse_ice_servers",
]
