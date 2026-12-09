"""FR-13 call transitions (architecture.md §19.8, ADR-011): pure ``call_state`` functions."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from emergency.domain import call_state
from emergency.domain.alerts import Alert, AlertStatus, CallStatus
from emergency.domain.call_state import AlertFinalError, CallInProgressError, Side
from emergency.domain.events import ArchiveType
from emergency.domain.ports import NO_CHANGE, Change

NOW = datetime(2026, 12, 7, 10, 0, 0, tzinfo=UTC)
DINA = "d1aa0000-0000-4000-8000-000000000001"
ICE = [{"urls": "stun:stun.l.google.com:19302"}]
Factory = Callable[..., Alert]


def with_call(new_alert: Factory, status: CallStatus, **extra: Any) -> Alert:
    values: dict[str, Any] = {
        "status": AlertStatus.ACKNOWLEDGED,
        "handled_by": DINA,
        "seq": 2,
        "call_id": "call-1",
        "call_status": status,
        "call_dispatcher_id": DINA,
        "call_requested_at": NOW,
    }
    values.update(extra)
    return new_alert(**values)


def only_status_change(change: Change, alert: Alert, status: CallStatus) -> dict[str, Any]:
    """Shared checks: one CALL_STATUS event + call.updated; returns the event detail."""
    assert change.fields["call_status"] is status
    (event,) = change.events
    assert event.type is ArchiveType.CALL_STATUS
    assert event.detail["call"]["status"] == status.value
    assert event.detail["call"]["call_id"] == "call-1"
    assert event.detail["call"]["dispatcher_id"] == DINA
    message = change.messages[0]
    assert message.console == {
        "type": "call.updated",
        "id": alert.id,
        "call_id": "call-1",
        "status": status.value,
    }
    return event.detail


def test_request_queues_the_call(new_alert: Factory) -> None:
    alert = new_alert(status=AlertStatus.ACKNOWLEDGED, handled_by=DINA)
    change = call_state.request(alert, "call-1", DINA, NOW, ICE)
    assert change.fields == {
        "call_id": "call-1",
        "call_status": CallStatus.QUEUED,
        "call_dispatcher_id": DINA,
        "call_requested_at": NOW,
        "call_answered_at": None,
        "call_ended_at": None,
    }
    (event,) = change.events
    assert event.type is ArchiveType.CALL_REQUESTED
    assert event.detail == {
        "call": {
            "call_id": "call-1",
            "dispatcher_id": DINA,
            "status": "QUEUED",
            "requested_at": "2026-12-07T10:00:00Z",
        }
    }
    # P4-06 R1: call.updated QUEUED to every console first, then call.incoming to the app
    updated, message = change.messages
    assert updated.console == {
        "type": "call.updated",
        "id": alert.id,
        "call_id": "call-1",
        "status": "QUEUED",
    }
    assert (updated.console_to, updated.citizen) == (None, None)
    assert message.console is None
    assert message.citizen == {
        "type": "call.incoming",
        "call_id": "call-1",
        "emergency_id": alert.id,
        "ice_servers": ICE,
    }


def test_request_on_final_alert(new_alert: Factory) -> None:
    with pytest.raises(AlertFinalError) as info:
        call_state.request(new_alert(status=AlertStatus.CLOSED), "c", DINA, NOW, ICE)
    assert (info.value.code, info.value.status) == ("ALERT_FINAL", 409)


@pytest.mark.parametrize("status", [CallStatus.QUEUED, CallStatus.RINGING, CallStatus.IN_PROGRESS])
def test_request_while_a_call_is_active(new_alert: Factory, status: CallStatus) -> None:
    with pytest.raises(CallInProgressError) as info:
        call_state.request(with_call(new_alert, status), "call-2", DINA, NOW, ICE)
    assert (info.value.code, info.value.status) == ("CALL_IN_PROGRESS", 409)


@pytest.mark.parametrize("status", [CallStatus.COMPLETED, CallStatus.FAILED, CallStatus.NO_ANSWER])
def test_request_after_an_ended_call(new_alert: Factory, status: CallStatus) -> None:
    change = call_state.request(with_call(new_alert, status), "call-2", DINA, NOW, ICE)
    assert change.fields["call_id"] == "call-2"


def test_delivered_rings(new_alert: Factory) -> None:
    alert = with_call(new_alert, CallStatus.QUEUED)
    change = call_state.delivered(alert, "call-1", NOW)
    detail = only_status_change(change, alert, CallStatus.RINGING)
    assert "reason" not in detail
    assert "call_ended_at" not in change.fields
    assert call_state.delivered(alert, "other-call", NOW) is NO_CHANGE
    assert call_state.delivered(with_call(new_alert, CallStatus.RINGING), "call-1", NOW).is_empty


def test_connected_needs_both_sides(new_alert: Factory) -> None:
    alert = with_call(new_alert, CallStatus.RINGING)
    at = NOW + timedelta(seconds=4)
    assert call_state.connected(alert, "call-1", Side.CONSOLE, at).is_empty
    change = call_state.connected(
        alert, "call-1", Side.CITIZEN, at, peers_connected=frozenset({Side.CONSOLE})
    )
    only_status_change(change, alert, CallStatus.IN_PROGRESS)
    assert change.fields["call_answered_at"] == at
    assert call_state.connected(
        alert, "other", Side.CITIZEN, at, peers_connected=frozenset({Side.CONSOLE})
    ).is_empty


def test_rejected_is_declined(new_alert: Factory) -> None:
    alert = with_call(new_alert, CallStatus.RINGING)
    change = call_state.rejected(alert, "call-1", NOW + timedelta(seconds=3))
    detail = only_status_change(change, alert, CallStatus.NO_ANSWER)
    assert detail["reason"] == "DECLINED"
    assert detail["call"]["ended_at"] == "2026-12-07T10:00:03Z"
    assert detail["call"]["duration_sec"] is None
    assert call_state.rejected(with_call(new_alert, CallStatus.IN_PROGRESS), "call-1", NOW).is_empty


def test_hangup_in_progress_completes_with_duration(new_alert: Factory) -> None:
    alert = with_call(
        new_alert, CallStatus.IN_PROGRESS, call_answered_at=NOW + timedelta(seconds=5)
    )
    change = call_state.hangup(alert, "call-1", NOW + timedelta(seconds=65))
    detail = only_status_change(change, alert, CallStatus.COMPLETED)
    assert "reason" not in detail  # reason only on NO_ANSWER / FAILED (CLAUDE.md §4.5)
    assert detail["call"]["duration_sec"] == 60
    assert detail["call"]["answered_at"] == "2026-12-07T10:00:05Z"


def test_hangup_before_answer_is_cancelled(new_alert: Factory) -> None:
    alert = with_call(new_alert, CallStatus.RINGING)
    detail = only_status_change(
        call_state.hangup(alert, "call-1", NOW), alert, CallStatus.NO_ANSWER
    )
    assert detail["reason"] == "CANCELLED"


@pytest.mark.parametrize("status", [CallStatus.RINGING, CallStatus.IN_PROGRESS])
def test_hangup_ice_failed(new_alert: Factory, status: CallStatus) -> None:
    alert = with_call(new_alert, status)
    detail = only_status_change(
        call_state.hangup(alert, "call-1", NOW, "ICE_FAILED"), alert, CallStatus.FAILED
    )
    assert detail["reason"] == "ICE_FAILED"


def test_hangup_of_ended_or_other_call_is_dropped(new_alert: Factory) -> None:
    assert call_state.hangup(with_call(new_alert, CallStatus.COMPLETED), "call-1", NOW).is_empty
    assert call_state.hangup(with_call(new_alert, CallStatus.RINGING), "x", NOW).is_empty


def test_expire_queued_after_delivery_timeout(new_alert: Factory) -> None:
    alert = with_call(new_alert, CallStatus.QUEUED)
    early = call_state.expire(
        alert, NOW + timedelta(seconds=4.9), delivery_timeout_s=5, ring_timeout_s=30
    )
    assert early.is_empty
    change = call_state.expire(
        alert, NOW + timedelta(seconds=5), delivery_timeout_s=5, ring_timeout_s=30
    )
    assert only_status_change(change, alert, CallStatus.FAILED)["reason"] == "CITIZEN_OFFLINE"


def test_expire_ringing_after_ring_timeout(new_alert: Factory) -> None:
    alert = with_call(new_alert, CallStatus.RINGING)
    at = NOW + timedelta(seconds=31)
    change = call_state.expire(alert, at, delivery_timeout_s=5, ring_timeout_s=30)
    assert only_status_change(change, alert, CallStatus.NO_ANSWER)["reason"] == "NO_ANSWER"
    later_ring = call_state.expire(
        alert,
        at,
        delivery_timeout_s=5,
        ring_timeout_s=30,
        ringing_since=NOW + timedelta(seconds=2),
    )
    assert later_ring.is_empty


def test_expire_ignores_answered_and_ended_calls(new_alert: Factory) -> None:
    at = NOW + timedelta(hours=1)
    for status in (CallStatus.IN_PROGRESS, CallStatus.COMPLETED):
        assert call_state.expire(
            with_call(new_alert, status), at, delivery_timeout_s=5, ring_timeout_s=30
        ).is_empty


def test_end_for_final_without_active_call(new_alert: Factory) -> None:
    assert call_state.end_for_final(new_alert(), NOW) is NO_CHANGE
    assert call_state.end_for_final(with_call(new_alert, CallStatus.FAILED), NOW) is NO_CHANGE


def test_reexports_for_p4_03() -> None:
    assert call_state.CallStatus is CallStatus
    assert {s.value for s in call_state.ACTIVE_CALL_STATUSES} == {
        "QUEUED",
        "RINGING",
        "IN_PROGRESS",
    }


# ------------------------------------------------------------------ P4-06 R1: kernel call messages
CONSOLES, DISPATCHER, CITIZEN = "consoles", "dispatcher", "citizen"


def deliveries(change: Change) -> list[tuple[str, str, str | None]]:
    """Every frame of ``change`` as ``(target, type, status-or-reason)``, in publish order."""
    out: list[tuple[str, str, str | None]] = []
    for m in change.messages:
        if m.console is not None:
            target = DISPATCHER if m.console_to == DINA else CONSOLES
            if m.console_to not in (None, DINA):  # pragma: no cover - would be a bug
                target = f"console:{m.console_to}"
            value = m.console.get("status", m.console.get("reason"))
            out.append((target, m.console["type"], value))
        if m.citizen is not None:
            out.append((CITIZEN, m.citizen["type"], m.citizen.get("reason")))
    return out


def _transitions(new_alert: Factory) -> dict[str, tuple[Change, list[tuple[str, str, Any]]]]:
    later = NOW + timedelta(seconds=40)
    ringing = with_call(new_alert, CallStatus.RINGING)
    talking = with_call(new_alert, CallStatus.IN_PROGRESS, call_answered_at=NOW)
    queued = with_call(new_alert, CallStatus.QUEUED)
    fresh = new_alert(status=AlertStatus.ACKNOWLEDGED, handled_by=DINA)
    return {
        "request": (
            call_state.request(fresh, "call-1", DINA, NOW, ICE),
            [(CONSOLES, "call.updated", "QUEUED"), (CITIZEN, "call.incoming", None)],
        ),
        # the relayed call.reject counts as the citizen's hangup: no call.hangup anywhere
        "rejected": (
            call_state.rejected(ringing, "call-1", NOW),
            [(CONSOLES, "call.updated", "NO_ANSWER"), (DISPATCHER, "call.reject", None)],
        ),
        "hangup by console": (
            call_state.hangup(talking, "call-1", later, by=Side.CONSOLE),
            [(CONSOLES, "call.updated", "COMPLETED"), (CITIZEN, "call.hangup", None)],
        ),
        "hangup by citizen before answer": (
            call_state.hangup(ringing, "call-1", NOW, by=Side.CITIZEN),
            [(CONSOLES, "call.updated", "NO_ANSWER"), (DISPATCHER, "call.hangup", "CANCELLED")],
        ),
        "hangup by citizen ICE_FAILED": (
            call_state.hangup(talking, "call-1", later, "ICE_FAILED", by=Side.CITIZEN),
            [(CONSOLES, "call.updated", "FAILED"), (DISPATCHER, "call.hangup", "ICE_FAILED")],
        ),
        "hangup by nobody (timer)": (
            call_state.hangup(talking, "call-1", later),
            [
                (CONSOLES, "call.updated", "COMPLETED"),
                (CITIZEN, "call.hangup", None),
                (DISPATCHER, "call.hangup", None),
            ],
        ),
        "expire QUEUED": (
            call_state.expire(queued, later, delivery_timeout_s=5, ring_timeout_s=30),
            [
                (CONSOLES, "call.updated", "FAILED"),
                (CITIZEN, "call.hangup", "CITIZEN_OFFLINE"),
                (DISPATCHER, "call.hangup", "CITIZEN_OFFLINE"),
            ],
        ),
        "expire RINGING": (
            call_state.expire(ringing, later, delivery_timeout_s=5, ring_timeout_s=30),
            [
                (CONSOLES, "call.updated", "NO_ANSWER"),
                (CITIZEN, "call.hangup", "NO_ANSWER"),
                (DISPATCHER, "call.hangup", "NO_ANSWER"),
            ],
        ),
        "end_for_final IN_PROGRESS": (
            call_state.end_for_final(talking, later),
            [
                (CONSOLES, "call.updated", "COMPLETED"),
                (CITIZEN, "call.hangup", "ALERT_FINAL"),
                (DISPATCHER, "call.hangup", "ALERT_FINAL"),
            ],
        ),
        "end_for_final RINGING": (
            call_state.end_for_final(ringing, later),
            [
                (CONSOLES, "call.updated", "NO_ANSWER"),
                (CITIZEN, "call.hangup", "ALERT_FINAL"),
                (DISPATCHER, "call.hangup", "ALERT_FINAL"),
            ],
        ),
    }


@pytest.mark.parametrize(
    "name",
    [
        "request",
        "rejected",
        "hangup by console",
        "hangup by citizen before answer",
        "hangup by citizen ICE_FAILED",
        "hangup by nobody (timer)",
        "expire QUEUED",
        "expire RINGING",
        "end_for_final IN_PROGRESS",
        "end_for_final RINGING",
    ],
)
def test_every_transition_emits_each_message_exactly_once(new_alert: Factory, name: str) -> None:
    change, expected = _transitions(new_alert)[name]
    got = deliveries(change)
    assert sorted(got) == sorted(expected)
    assert len(got) == len(set(got))  # nothing duplicated
    assert got[0] == expected[0]  # call.updated is always published first


def test_kernel_call_frames_carry_ids_and_never_the_hangers_side(new_alert: Factory) -> None:
    talking = with_call(new_alert, CallStatus.IN_PROGRESS, call_answered_at=NOW)
    by_console = call_state.hangup(talking, "call-1", NOW, by=Side.CONSOLE)
    assert [m.citizen for m in by_console.messages if m.citizen] == [
        {"type": "call.hangup", "call_id": "call-1"}
    ]
    assert not [m for m in by_console.messages if m.console_to]
    by_citizen = call_state.hangup(talking, "call-1", NOW, by=Side.CITIZEN)
    assert [m.console for m in by_citizen.messages if m.console_to == DINA] == [
        {"type": "call.hangup", "id": talking.id, "call_id": "call-1"}
    ]
    assert all(m.citizen is None for m in by_citizen.messages)
    ringing = with_call(new_alert, CallStatus.RINGING)
    reject = call_state.rejected(ringing, "call-1", NOW)
    assert [m.console for m in reject.messages if m.console_to == DINA] == [
        {"type": "call.reject", "id": ringing.id, "call_id": "call-1"}
    ]


def test_timeline_only_keeps_console_call_updated_and_alert_frames(new_alert: Factory) -> None:
    """``VOICE_PROVIDER=fake``: consoles see only ``call.updated``, the app no call frame."""
    talking = with_call(new_alert, CallStatus.IN_PROGRESS, call_answered_at=NOW)
    for change in (
        call_state.request(new_alert(), "call-1", DINA, NOW, ICE),
        call_state.end_for_final(talking, NOW),
        call_state.hangup(talking, "call-1", NOW),
        call_state.expire(
            with_call(new_alert, CallStatus.RINGING),
            NOW + timedelta(seconds=31),
            delivery_timeout_s=5,
            ring_timeout_s=30,
        ),
    ):
        kept = call_state.timeline_only(change)
        assert [t for _, t, _ in deliveries(kept)] == ["call.updated"]
        assert (kept.fields, kept.events) == (change.fields, change.events)
    # non-call frames (alert.updated + status + close) pass untouched
    from emergency.domain import dispatch

    closing = dispatch.alert_updated(new_alert(status=AlertStatus.CLOSED), status_at=NOW)
    both = call_state.end_for_final(talking, NOW).then(Change(messages=(closing,)))
    assert call_state.timeline_only(both).messages[-1] == closing
