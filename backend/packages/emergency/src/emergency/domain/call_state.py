"""FR-13 in-app call state (ADR-011, architecture.md §19.8). Pure transitions → :class:`Change`.

Each function takes the alert **as read** by :meth:`AlertStore.mutate` and returns the change to
write, so P4-03 uses them as ``store.mutate(alert_id, lambda a: call_state.rejected(a, cid, now))``.
A frame for another ``call_id`` or a state where it means nothing returns :data:`NO_CHANGE`
(the frame is dropped, never an error), except :func:`request`, which raises.

Every status change emits one ``CALL_STATUS`` event and ``call.updated`` to every console.
``reason`` goes into the event only for ``NO_ANSWER`` and ``FAILED`` (CLAUDE.md §4.5).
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
    extra_messages: tuple[dispatch.DispatchMessage, ...] = (),
    citizen_frame: dispatch.Frame | None = None,
) -> Change:
    fields: dict[str, Any] = {"call_status": status}
    if answered:
        fields["call_answered_at"] = now
    if status not in ACTIVE_CALL_STATUSES:
        fields["call_ended_at"] = now
    after = alert.with_fields(fields)
    event_reason = (
        reason.value if reason and status in {CallStatus.NO_ANSWER, CallStatus.FAILED} else None
    )
    return Change(
        fields=fields,
        events=(events.call_status(after, event_reason),),
        messages=(dispatch.call_updated(after, citizen=citizen_frame), *extra_messages),
    )


def request(
    alert: Alert,
    call_id: str,
    dispatcher_id: str,
    now: datetime,
    ice_servers: list[dict[str, Any]],
) -> Change:
    """``POST /{id}/call`` → QUEUED, ``CALL_REQUESTED``, ``call.incoming`` to the app.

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
        messages=(dispatch.call_incoming(alert.id, call_id, ice_servers),),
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
    """``call.reject`` from the app → NO_ANSWER (``DECLINED``)."""
    if not _is_current(alert, call_id):
        return NO_CHANGE
    if alert.call_status not in {CallStatus.QUEUED, CallStatus.RINGING}:
        return NO_CHANGE
    return _status_change(alert, CallStatus.NO_ANSWER, now, reason=CallReason.DECLINED)


def hangup(alert: Alert, call_id: str, now: datetime, reason: str | None = None) -> Change:
    """``call.hangup`` from either peer.

    ``reason == "ICE_FAILED"`` → FAILED; IN_PROGRESS → COMPLETED; before → NO_ANSWER (CANCELLED).
    """
    if not _is_current(alert, call_id) or not alert.has_active_call:
        return NO_CHANGE
    if reason == CallReason.ICE_FAILED.value:
        return _status_change(alert, CallStatus.FAILED, now, reason=CallReason.ICE_FAILED)
    if alert.call_status is CallStatus.IN_PROGRESS:
        return _status_change(alert, CallStatus.COMPLETED, now)
    return _status_change(alert, CallStatus.NO_ANSWER, now, reason=CallReason.CANCELLED)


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
    """
    requested = alert.call_requested_at
    if requested is None:
        return NO_CHANGE
    if alert.call_status is CallStatus.QUEUED:
        if now - requested >= timedelta(seconds=delivery_timeout_s):
            return _status_change(alert, CallStatus.FAILED, now, reason=CallReason.CITIZEN_OFFLINE)
    elif alert.call_status is CallStatus.RINGING:
        start = ringing_since or requested
        if now - start >= timedelta(seconds=ring_timeout_s):
            return _status_change(alert, CallStatus.NO_ANSWER, now, reason=CallReason.NO_ANSWER)
    return NO_CHANGE


def end_for_final(alert: Alert, now: datetime) -> Change:
    """The alert reaches a final state: an active call ends (§19.8).

    IN_PROGRESS → COMPLETED, else NO_ANSWER (``ALERT_FINAL``). Messages, in order:
    ``call.updated`` to every console + ``call.hangup`` to the app, then ``call.hangup`` to the
    call's dispatcher. The caller publishes its ``close_citizen`` message after these.
    """
    if not alert.has_active_call or alert.call_id is None:
        return NO_CHANGE
    call_id = alert.call_id
    reason = CallReason.ALERT_FINAL.value
    to_dispatcher: tuple[dispatch.DispatchMessage, ...] = ()
    if alert.call_dispatcher_id is not None:
        to_dispatcher = (
            dispatch.call_hangup_to_console(alert.id, alert.call_dispatcher_id, call_id, reason),
        )
    citizen = dispatch.citizen_call_hangup_frame(call_id, reason)
    if alert.call_status is CallStatus.IN_PROGRESS:
        return _status_change(
            alert,
            CallStatus.COMPLETED,
            now,
            extra_messages=to_dispatcher,
            citizen_frame=citizen,
        )
    return _status_change(
        alert,
        CallStatus.NO_ANSWER,
        now,
        reason=CallReason.ALERT_FINAL,
        extra_messages=to_dispatcher,
        citizen_frame=citizen,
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
    "expire",
    "hangup",
    "rejected",
    "request",
]
