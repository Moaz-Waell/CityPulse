"""FR-13 in-app call state (ADR-011, architecture.md §19.8). Pure transitions → :class:`Change`.

Each function takes the alert **as read** by :meth:`AlertStore.mutate` and returns the change to
write, so P4-03 uses them as ``store.mutate(alert_id, lambda a: call_state.rejected(a, cid, now))``.
A frame for another ``call_id`` or a state where it means nothing returns :data:`NO_CHANGE`
(the frame is dropped, never an error), except :func:`request`, which raises.

Every status change emits one ``CALL_STATUS`` event and ``call.updated`` to every console.
``reason`` goes into the event only for ``NO_ANSWER`` and ``FAILED`` (CLAUDE.md §4.5).

Call messages (P4-06, architecture.md §19.12), so every caller gets the same frames exactly once:

* :func:`request` → ``call.updated`` (QUEUED) to every console, then ``call.incoming`` to the app.
* Every terminal transition → ``call.hangup {call_id, reason}`` to each side that did **not** end
  the call: :func:`hangup` takes the side that hung up (``by``; ``None`` = a timer, both sides
  get it), :func:`expire` and :func:`end_for_final` reach both sides. :func:`rejected` sends the
  citizen's ``call.reject`` to the call's dispatcher instead: it counts as the citizen's hangup.
* ``call.updated`` is always the first message; the citizen frame rides on it (one ``PUBLISH``).

``VOICE_PROVIDER=fake`` callers pass the change through :func:`timeline_only` (consoles see only
the ``call.updated`` timeline, the app gets no call frame).
"""

from __future__ import annotations

from datetime import datetime, timedelta
from enum import StrEnum
from typing import Any, ClassVar

from emergency.domain import dispatch, events
from emergency.domain.alerts import (
    ACTIVE_CALL_STATUSES,
    Alert,
    CallStatus,
    EmergencyError,
)
from emergency.domain.ports import NO_CHANGE, Change


class CallReason(StrEnum):
    CITIZEN_OFFLINE = "CITIZEN_OFFLINE"  # QUEUED, call.incoming not delivered in 5 s
    NO_ANSWER = "NO_ANSWER"  # RINGING for 30 s
    DECLINED = "DECLINED"  # call.reject
    CANCELLED = "CANCELLED"  # call.hangup before IN_PROGRESS
    ICE_FAILED = "ICE_FAILED"  # call.hangup {reason: ICE_FAILED}
    ALERT_FINAL = "ALERT_FINAL"  # the alert reached a final state


class Side(StrEnum):
    CONSOLE = "CONSOLE"
    CITIZEN = "CITIZEN"


class AlertFinalError(EmergencyError):
    code: ClassVar[str] = "ALERT_FINAL"
    status: ClassVar[int] = 409


class CallInProgressError(EmergencyError):
    code: ClassVar[str] = "CALL_IN_PROGRESS"
    status: ClassVar[int] = 409


def _is_current(alert: Alert, call_id: str) -> bool:
    return alert.call_id is not None and alert.call_id == call_id


def _status_change(
    alert: Alert,
    status: CallStatus,
    now: datetime,
    *,
    reason: CallReason | None = None,
    answered: bool = False,
    hangup_to: frozenset[Side] = frozenset(),
    hangup_reason: str | None = None,
    console_frame: dispatch.Frame | None = None,
) -> Change:
    """One status change. ``hangup_to`` = the sides that get ``call.hangup {reason}``
    (``hangup_reason``, else the event reason); ``console_frame`` = a frame for the call's
    dispatcher instead of the console ``call.hangup`` (the relayed ``call.reject``)."""
    fields: dict[str, Any] = {"call_status": status}
    if answered:
        fields["call_answered_at"] = now
    if status not in ACTIVE_CALL_STATUSES:
        fields["call_ended_at"] = now
    after = alert.with_fields(fields)
    event_reason = (
        reason.value if reason and status in {CallStatus.NO_ANSWER, CallStatus.FAILED} else None
    )
    call_id = alert.call_id
    sent_reason = hangup_reason if hangup_reason is not None else event_reason
    citizen = (
        dispatch.citizen_call_hangup_frame(call_id, sent_reason)
        if call_id is not None and Side.CITIZEN in hangup_to
        else None
    )
    to_dispatcher: tuple[dispatch.DispatchMessage, ...] = ()
    if call_id is not None and alert.call_dispatcher_id is not None:
        if console_frame is not None:
            to_dispatcher = (
                dispatch.DispatchMessage(
                    alert.id, console=console_frame, console_to=alert.call_dispatcher_id
                ),
            )
        elif Side.CONSOLE in hangup_to:
            to_dispatcher = (
                dispatch.call_hangup_to_console(
                    alert.id, alert.call_dispatcher_id, call_id, sent_reason
                ),
            )
    return Change(
        fields=fields,
        events=(events.call_status(after, event_reason),),
        messages=(dispatch.call_updated(after, citizen=citizen), *to_dispatcher),
    )


_BOTH = frozenset({Side.CONSOLE, Side.CITIZEN})


def _other_side(by: Side | None) -> frozenset[Side]:
    """The sides that did not end the call (``None``: nobody did, e.g. a timer)."""
    return _BOTH if by is None else _BOTH - {by}


def request(
    alert: Alert,
    call_id: str,
    dispatcher_id: str,
    now: datetime,
    ice_servers: list[dict[str, Any]],
) -> Change:
    """``POST /{id}/call`` → QUEUED, ``CALL_REQUESTED``, ``call.updated`` (QUEUED) to every console,
    ``call.incoming`` to the app.

    Raises :class:`AlertFinalError` (final alert) or :class:`CallInProgressError` (active call).
    """
    if alert.is_final:
        raise AlertFinalError("The alert is already final.")
    if alert.has_active_call:
        raise CallInProgressError("A call for this alert is already in progress.")
    fields: dict[str, Any] = {
        "call_id": call_id,
        "call_status": CallStatus.QUEUED,
        "call_dispatcher_id": dispatcher_id,
        "call_requested_at": now,
        "call_answered_at": None,
        "call_ended_at": None,
    }
    after = alert.with_fields(fields)
    return Change(
        fields=fields,
        events=(events.call_requested(after),),
        messages=(
            dispatch.call_updated(after),
            dispatch.call_incoming(alert.id, call_id, ice_servers),
        ),
    )


def delivered(alert: Alert, call_id: str, now: datetime) -> Change:
    """``call.incoming`` reached the app: QUEUED → RINGING."""
    if not _is_current(alert, call_id) or alert.call_status is not CallStatus.QUEUED:
        return NO_CHANGE
    return _status_change(alert, CallStatus.RINGING, now)


def connected(
    alert: Alert,
    call_id: str,
    side: Side,
    now: datetime,
    *,
    peers_connected: frozenset[Side] = frozenset(),
) -> Change:
    """``call.connected`` from ``side``. IN_PROGRESS once both sides reported.

    The hash has no per-side field (§19.3), so the caller keeps which sides already reported and
    passes them as ``peers_connected``.
    """
    if not _is_current(alert, call_id):
        return NO_CHANGE
    if alert.call_status not in {CallStatus.QUEUED, CallStatus.RINGING}:
        return NO_CHANGE
    if peers_connected | {side} != {Side.CONSOLE, Side.CITIZEN}:
        return NO_CHANGE
    return _status_change(alert, CallStatus.IN_PROGRESS, now, answered=True)


def rejected(alert: Alert, call_id: str, now: datetime) -> Change:
    """``call.reject`` from the app → NO_ANSWER (``DECLINED``); ``call.reject {id, call_id}`` to
    the call's dispatcher (the citizen's hangup: no ``call.hangup`` to anyone)."""
    if not _is_current(alert, call_id):
        return NO_CHANGE
    if alert.call_status not in {CallStatus.QUEUED, CallStatus.RINGING}:
        return NO_CHANGE
    return _status_change(
        alert,
        CallStatus.NO_ANSWER,
        now,
        reason=CallReason.DECLINED,
        console_frame={"type": "call.reject", "id": alert.id, "call_id": call_id},
    )


def hangup(
    alert: Alert,
    call_id: str,
    now: datetime,
    reason: str | None = None,
    *,
    by: Side | None = None,
) -> Change:
    """``call.hangup`` from peer ``by`` (``None``: no peer, e.g. the fake timeline).

    ``reason == "ICE_FAILED"`` → FAILED; IN_PROGRESS → COMPLETED; before → NO_ANSWER (CANCELLED).
    The other side(s) get ``call.hangup {call_id, reason}``: the peer's ``reason`` if it sent
    one, else the event reason (none for COMPLETED).
    """
    if not _is_current(alert, call_id) or not alert.has_active_call:
        return NO_CHANGE
    to = _other_side(by)
    if reason == CallReason.ICE_FAILED.value:
        return _status_change(
            alert, CallStatus.FAILED, now, reason=CallReason.ICE_FAILED, hangup_to=to
        )
    if alert.call_status is CallStatus.IN_PROGRESS:
        return _status_change(alert, CallStatus.COMPLETED, now, hangup_to=to, hangup_reason=reason)
    return _status_change(
        alert,
        CallStatus.NO_ANSWER,
        now,
        reason=CallReason.CANCELLED,
        hangup_to=to,
        hangup_reason=reason,
    )


def expire(
    alert: Alert,
    now: datetime,
    *,
    delivery_timeout_s: float,
    ring_timeout_s: float,
    ringing_since: datetime | None = None,
) -> Change:
    """Call deadline check (P4-03 timer, every 1 s).

    QUEUED for ``delivery_timeout_s`` → FAILED (``CITIZEN_OFFLINE``); RINGING for
    ``ring_timeout_s`` → NO_ANSWER (``NO_ANSWER``). The hash stores no RINGING time, so the ring
    deadline counts from ``ringing_since`` when the caller knows it, else from ``requested_at``.
    Both peers get ``call.hangup {reason}``.
    """
    requested = alert.call_requested_at
    if requested is None:
        return NO_CHANGE
    if alert.call_status is CallStatus.QUEUED:
        if now - requested >= timedelta(seconds=delivery_timeout_s):
            return _status_change(
                alert, CallStatus.FAILED, now, reason=CallReason.CITIZEN_OFFLINE, hangup_to=_BOTH
            )
    elif alert.call_status is CallStatus.RINGING:
        start = ringing_since or requested
        if now - start >= timedelta(seconds=ring_timeout_s):
            return _status_change(
                alert, CallStatus.NO_ANSWER, now, reason=CallReason.NO_ANSWER, hangup_to=_BOTH
            )
    return NO_CHANGE


def end_for_final(alert: Alert, now: datetime) -> Change:
    """The alert reaches a final state: an active call ends (§19.8).

    IN_PROGRESS → COMPLETED, else NO_ANSWER (``ALERT_FINAL``). Messages, in order:
    ``call.updated`` to every console + ``call.hangup {reason: ALERT_FINAL}`` to the app, then
    ``call.hangup`` to the call's dispatcher. The caller publishes its ``close_citizen`` message
    after these.
    """
    if not alert.has_active_call or alert.call_id is None:
        return NO_CHANGE
    reason = CallReason.ALERT_FINAL.value
    if alert.call_status is CallStatus.IN_PROGRESS:
        return _status_change(
            alert, CallStatus.COMPLETED, now, hangup_to=_BOTH, hangup_reason=reason
        )
    return _status_change(
        alert, CallStatus.NO_ANSWER, now, reason=CallReason.ALERT_FINAL, hangup_to=_BOTH
    )


def event_reason(change: Change) -> str | None:
    """The ``reason`` of the change's ``CALL_STATUS`` event (``None`` when it has none)."""
    for event in change.events:
        if event.type is events.ArchiveType.CALL_STATUS:
            reason = event.detail.get("reason")
            return reason if isinstance(reason, str) else None
    return None


def _is_call_frame(frame: dispatch.Frame | None) -> bool:
    return frame is not None and str(frame.get("type", "")).startswith("call.")


def timeline_only(change: Change) -> Change:
    """``VOICE_PROVIDER=fake`` (§19.8): keep ``call.updated`` to every console and drop every other
    call frame (``call.incoming``/``call.hangup`` to the app, ``call.hangup``/``call.reject`` to a
    dispatcher). Fields, events and non-call frames (``alert.updated``, ``status``, the close)
    are kept as they are."""
    kept: list[dispatch.DispatchMessage] = []
    for m in change.messages:
        console = m.console
        if _is_call_frame(console) and (
            m.console_to is not None or (console or {}).get("type") != "call.updated"
        ):
            console = None
        citizen = None if _is_call_frame(m.citizen) else m.citizen
        if console is None and citizen is None and m.close_citizen is None:
            continue
        kept.append(
            dispatch.DispatchMessage(
                m.emergency_id,
                console=console,
                console_to=m.console_to if console is not None else None,
                citizen=citizen,
                close_citizen=m.close_citizen,
            )
        )
    if len(kept) == len(change.messages) and all(
        a == b for a, b in zip(kept, change.messages, strict=True)
    ):
        return change
    return Change(
        fields=change.fields, events=change.events, messages=tuple(kept), final=change.final
    )


__all__ = [
    "ACTIVE_CALL_STATUSES",
    "AlertFinalError",
    "CallInProgressError",
    "CallReason",
    "CallStatus",
    "Side",
    "connected",
    "delivered",
    "end_for_final",
    "event_reason",
    "expire",
    "hangup",
    "rejected",
    "request",
    "timeline_only",
]
