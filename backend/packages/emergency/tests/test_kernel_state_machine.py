"""Emergency lifecycle state machine (architecture.md §19.5, SAD Table 1.4; task R7, R11)."""

from __future__ import annotations

import itertools
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from emergency.domain.alerts import Alert, AlertStatus, Branch, CallStatus, Priority
from emergency.domain.emergency_state_machine import (
    MAX_TEXT,
    TRANSITIONS,
    Action,
    ActionInput,
    AlreadyHandledByOther,
    InvalidInput,
    InvalidTransition,
    NotAlertOwner,
    NotHandler,
    apply,
)
from emergency.domain.events import ActorRole, ArchiveType

NOW = datetime(2026, 12, 7, 10, 0, 0, tzinfo=UTC)
LATER = NOW + timedelta(seconds=40)
DINA = "d1aa0000-0000-4000-8000-000000000001"
KARIM = "ca110000-0000-4000-8000-000000000002"

Factory = Callable[..., Alert]

ALLOWED: set[tuple[Action, AlertStatus]] = {
    (Action.ACKNOWLEDGE, AlertStatus.RECEIVED),
    (Action.DISPATCH, AlertStatus.ACKNOWLEDGED),
    (Action.ON_SCENE, AlertStatus.DISPATCHED),
    (Action.CLOSE, AlertStatus.ON_SCENE),
    (Action.FALSE_ALARM, AlertStatus.RECEIVED),
    (Action.FALSE_ALARM, AlertStatus.ACKNOWLEDGED),
    (Action.CANCEL, AlertStatus.RECEIVED),
    (Action.CANCEL, AlertStatus.ACKNOWLEDGED),
}
TARGET = {
    Action.ACKNOWLEDGE: AlertStatus.ACKNOWLEDGED,
    Action.DISPATCH: AlertStatus.DISPATCHED,
    Action.ON_SCENE: AlertStatus.ON_SCENE,
    Action.CLOSE: AlertStatus.CLOSED,
    Action.FALSE_ALARM: AlertStatus.FALSE_ALARM,
    Action.CANCEL: AlertStatus.CANCELLED,
}
FINAL = {AlertStatus.CLOSED, AlertStatus.CANCELLED, AlertStatus.FALSE_ALARM}


def valid_body(action: Action) -> ActionInput:
    if action is Action.ACKNOWLEDGE:
        return ActionInput(branch=Branch.AMBULANCE, sub_type="HEART_BREATHING")
    if action is Action.FALSE_ALARM:
        return ActionInput(reason="prank call")
    return ActionInput()


def run(
    alert: Alert, action: Action, actor: str | None = None, body: ActionInput | None = None
) -> Any:
    if actor is None:
        actor = alert.reporter_id if action is Action.CANCEL else DINA
    role = ActorRole.CITIZEN if action is Action.CANCEL else ActorRole.DISPATCHER
    return apply(alert, action, actor, role, body or valid_body(action), LATER)


def in_status(new_alert: Factory, status: AlertStatus, **extra: Any) -> Alert:
    handled = None if status in {AlertStatus.RECEIVED, AlertStatus.CANCELLED} else DINA
    values: dict[str, Any] = {"status": status, "handled_by": handled, "seq": 3}
    values.update(extra)
    return new_alert(**values)


def test_transition_table_matches_the_contract() -> None:
    assert {(a, s) for a, (froms, _) in TRANSITIONS.items() for s in froms} == ALLOWED
    assert {a: to for a, (_, to) in TRANSITIONS.items()} == TARGET


@pytest.mark.parametrize(
    ("action", "status"), list(itertools.product(Action, AlertStatus)), ids=str
)
def test_every_action_from_every_status(
    new_alert: Factory, action: Action, status: AlertStatus
) -> None:
    alert = in_status(new_alert, status)
    if (action, status) in ALLOWED:
        change = run(alert, action)
        assert change.fields["status"] is TARGET[action]
        assert change.final is (TARGET[action] in FINAL)
        (first, *_) = change.events
        assert first.type is ArchiveType.STATUS_CHANGED
        assert first.detail["from_status"] == status.value
        assert first.detail["to_status"] == TARGET[action].value
    else:
        with pytest.raises(InvalidTransition) as info:
            run(alert, action)
        assert info.value.current_status is status
        assert info.value.code == "EMERGENCY_INVALID_TRANSITION"
        assert info.value.status == 409
        assert info.value.extras() == {"current_status": status.value}


# ------------------------------------------------------------------ handler / owner rules
@pytest.mark.parametrize(
    ("action", "status"),
    [
        (Action.DISPATCH, AlertStatus.ACKNOWLEDGED),
        (Action.ON_SCENE, AlertStatus.DISPATCHED),
        (Action.CLOSE, AlertStatus.ON_SCENE),
        (Action.FALSE_ALARM, AlertStatus.ACKNOWLEDGED),
    ],
)
def test_handler_only_actions_refuse_another_dispatcher(
    new_alert: Factory, action: Action, status: AlertStatus
) -> None:
    with pytest.raises(NotHandler) as info:
        run(in_status(new_alert, status), action, actor=KARIM)
    assert (info.value.code, info.value.status) == ("NOT_HANDLER", 403)


def test_false_alarm_from_received_any_dispatcher_becomes_handler(new_alert: Factory) -> None:
    change = run(in_status(new_alert, AlertStatus.RECEIVED), Action.FALSE_ALARM, actor=KARIM)
    assert change.fields["handled_by"] == KARIM
    assert change.fields["closed_at"] == LATER


def test_false_alarm_from_acknowledged_keeps_handler(new_alert: Factory) -> None:
    change = run(in_status(new_alert, AlertStatus.ACKNOWLEDGED), Action.FALSE_ALARM)
    assert "handled_by" not in change.fields


@pytest.mark.parametrize(
    "status", [AlertStatus.ACKNOWLEDGED, AlertStatus.DISPATCHED, AlertStatus.FALSE_ALARM]
)
def test_acknowledge_handled_by_other_is_already_handled(
    new_alert: Factory, status: AlertStatus
) -> None:
    with pytest.raises(AlreadyHandledByOther) as info:
        run(in_status(new_alert, status), Action.ACKNOWLEDGE, actor=KARIM)
    assert (info.value.code, info.value.status) == ("ALREADY_HANDLED_BY_OTHER", 409)


def test_acknowledge_twice_by_handler_is_invalid_transition(new_alert: Factory) -> None:
    with pytest.raises(InvalidTransition):
        run(in_status(new_alert, AlertStatus.ACKNOWLEDGED), Action.ACKNOWLEDGE, actor=DINA)


def test_acknowledge_cancelled_alert_is_invalid_transition(new_alert: Factory) -> None:
    with pytest.raises(InvalidTransition):
        run(in_status(new_alert, AlertStatus.CANCELLED), Action.ACKNOWLEDGE, actor=KARIM)


@pytest.mark.parametrize("status", list(AlertStatus))
def test_cancel_by_someone_else_is_not_owner(new_alert: Factory, status: AlertStatus) -> None:
    with pytest.raises(NotAlertOwner) as info:
        run(in_status(new_alert, status), Action.CANCEL, actor=KARIM)
    assert (info.value.code, info.value.status) == ("NOT_ALERT_OWNER", 403)


# ------------------------------------------------------------------ acknowledge classification
def test_unclassified_needs_a_branch(new_alert: Factory) -> None:
    alert = new_alert()  # UNCLASSIFIED, P1
    for body in (ActionInput(), ActionInput(branch=Branch.UNCLASSIFIED)):
        with pytest.raises(InvalidInput) as info:
            run(alert, Action.ACKNOWLEDGE, body=body)
        assert info.value.field == "branch"
        assert info.value.status == 422
        assert info.value.code == "VALIDATION_FAILED"
        assert info.value.extras()["errors"][0]["field"] == "branch"


def test_sub_type_must_fit_the_resulting_branch(new_alert: Factory) -> None:
    with pytest.raises(InvalidInput) as info:
        run(new_alert(), Action.ACKNOWLEDGE, body=ActionInput(branch=Branch.FIRE, sub_type="GAS"))
    assert info.value.field == "sub_type"
    police = new_alert(branch=Branch.POLICE, sub_type="ROBBERY_THEFT", priority=Priority.P2)
    with pytest.raises(InvalidInput):
        run(police, Action.ACKNOWLEDGE, body=ActionInput(sub_type="GAS_LEAK"))


def test_classify_panic_alert(new_alert: Factory) -> None:
    change = run(new_alert(), Action.ACKNOWLEDGE)
    assert change.fields["branch"] is Branch.AMBULANCE
    assert change.fields["sub_type"] == "HEART_BREATHING"
    assert change.fields["priority"] is Priority.P1
    assert change.fields["handled_by"] == DINA
    assert change.fields["acknowledged_at"] == LATER


def test_reclassification_uses_default_priority_unless_given(new_alert: Factory) -> None:
    police = new_alert(branch=Branch.POLICE, sub_type="VIOLENT_CRIME", priority=Priority.P1)
    change = run(police, Action.ACKNOWLEDGE, body=ActionInput(sub_type="PUBLIC_DISTURBANCE"))
    assert change.fields["priority"] is Priority.P3
    given = run(
        police,
        Action.ACKNOWLEDGE,
        body=ActionInput(sub_type="PUBLIC_DISTURBANCE", priority=Priority.P2),
    )
    assert given.fields["priority"] is Priority.P2


def test_acknowledge_without_body_keeps_classification(new_alert: Factory) -> None:
    fire = new_alert(branch=Branch.FIRE, sub_type="VEHICLE_FIRE", priority=Priority.P3)
    change = run(fire, Action.ACKNOWLEDGE, body=ActionInput())
    assert change.fields["branch"] is Branch.FIRE
    assert change.fields["sub_type"] == "VEHICLE_FIRE"
    assert change.fields["priority"] is Priority.P3  # dispatcher's earlier choice kept


def test_branch_change_drops_a_sub_type_that_no_longer_fits(new_alert: Factory) -> None:
    fire = new_alert(branch=Branch.FIRE, sub_type="GAS_LEAK", priority=Priority.P1)
    change = run(fire, Action.ACKNOWLEDGE, body=ActionInput(branch=Branch.POLICE))
    assert change.fields["sub_type"] is None
    assert change.fields["priority"] is Priority.P1  # branch without sub-type → P1


# ------------------------------------------------------------------ texts
@pytest.mark.parametrize(
    ("action", "status"),
    [
        (Action.DISPATCH, AlertStatus.ACKNOWLEDGED),
        (Action.ON_SCENE, AlertStatus.DISPATCHED),
        (Action.CLOSE, AlertStatus.ON_SCENE),
    ],
)
def test_note_is_kept_in_the_event_and_limited(
    new_alert: Factory, action: Action, status: AlertStatus
) -> None:
    alert = in_status(new_alert, status)
    change = run(alert, action, body=ActionInput(note="x" * MAX_TEXT))
    assert change.events[0].detail["note"] == "x" * MAX_TEXT
    with pytest.raises(InvalidInput) as info:
        run(alert, action, body=ActionInput(note="x" * (MAX_TEXT + 1)))
    assert (info.value.field, info.value.reason) == ("note", "TOO_LONG")
    assert "note" not in run(alert, action, body=ActionInput()).events[0].detail


@pytest.mark.parametrize("reason", [None, "", "   "])
def test_false_alarm_reason_is_required(new_alert: Factory, reason: str | None) -> None:
    with pytest.raises(InvalidInput) as info:
        run(new_alert(), Action.FALSE_ALARM, body=ActionInput(reason=reason))
    assert (info.value.field, info.value.reason) == ("reason", "REQUIRED")


def test_reason_limits(new_alert: Factory) -> None:
    alert = new_alert()
    too_long = ActionInput(reason="r" * (MAX_TEXT + 1))
    for action in (Action.FALSE_ALARM, Action.CANCEL):
        with pytest.raises(InvalidInput):
            run(alert, action, body=too_long)
    change = run(alert, Action.CANCEL, body=ActionInput(reason="safe now"))
    assert change.events[0].detail["reason"] == "safe now"
    assert "reason" not in run(alert, Action.CANCEL, body=ActionInput()).events[0].detail


# ------------------------------------------------------------------ events, frames, timestamps
@pytest.mark.parametrize(
    ("action", "status", "stamp"),
    [
        (Action.ACKNOWLEDGE, AlertStatus.RECEIVED, "acknowledged_at"),
        (Action.DISPATCH, AlertStatus.ACKNOWLEDGED, "dispatched_at"),
        (Action.ON_SCENE, AlertStatus.DISPATCHED, "on_scene_at"),
        (Action.CLOSE, AlertStatus.ON_SCENE, "closed_at"),
        (Action.FALSE_ALARM, AlertStatus.RECEIVED, "closed_at"),
        (Action.CANCEL, AlertStatus.ACKNOWLEDGED, "closed_at"),
    ],
)
def test_each_state_sets_its_timestamp(
    new_alert: Factory, action: Action, status: AlertStatus, stamp: str
) -> None:
    assert run(in_status(new_alert, status), action).fields[stamp] == LATER


def test_non_final_change(new_alert: Factory) -> None:
    alert = in_status(new_alert, AlertStatus.ACKNOWLEDGED)
    change = run(alert, Action.DISPATCH)
    assert not change.final
    (event,) = change.events
    assert event.detail == {
        "from_status": "ACKNOWLEDGED",
        "to_status": "DISPATCHED",
        "actor_id": DINA,
        "actor_role": "DISPATCHER",
    }
    (message,) = change.messages
    assert message.console == {
        "type": "alert.updated",
        "id": alert.id,
        "status": "DISPATCHED",
        "branch": alert.branch.value,
        "sub_type": alert.sub_type,
        "priority": alert.priority.value,
        "handled_by": DINA,
        "seq": alert.seq + 1,
    }
    assert message.citizen == {
        "type": "status",
        "status": "DISPATCHED",
        "at": "2026-12-07T10:00:40Z",
    }
    assert message.close_citizen is None
    assert change.applied_to(alert).seq == 4


def test_final_change_without_call(new_alert: Factory) -> None:
    alert = in_status(new_alert, AlertStatus.ON_SCENE)
    change = run(alert, Action.CLOSE)
    assert change.final
    assert [e.type for e in change.events] == [
        ArchiveType.STATUS_CHANGED,
        ArchiveType.ALERT_CLOSED,
    ]
    assert change.events[1].detail == {"final_status": "CLOSED"}
    (message,) = change.messages
    assert message.close_citizen == 4000
    assert message.console is not None
    assert message.console["seq"] == alert.seq + 2
    assert message.citizen == {"type": "status", "status": "CLOSED", "at": "2026-12-07T10:00:40Z"}


def test_cancel_event_is_a_citizen_action(new_alert: Factory) -> None:
    alert = new_alert()
    detail = run(alert, Action.CANCEL).events[0].detail
    assert detail["actor_id"] == alert.reporter_id
    assert detail["actor_role"] == "CITIZEN"


@pytest.mark.parametrize(
    ("call_status", "ended_as", "reason"),
    [
        (CallStatus.QUEUED, CallStatus.NO_ANSWER, "ALERT_FINAL"),
        (CallStatus.RINGING, CallStatus.NO_ANSWER, "ALERT_FINAL"),
        (CallStatus.IN_PROGRESS, CallStatus.COMPLETED, None),
    ],
)
def test_final_change_ends_an_active_call_first(
    new_alert: Factory, call_status: CallStatus, ended_as: CallStatus, reason: str | None
) -> None:
    alert = in_status(
        new_alert,
        AlertStatus.ON_SCENE,
        call_id="call-1",
        call_status=call_status,
        call_dispatcher_id=DINA,
        call_requested_at=NOW,
        call_answered_at=NOW + timedelta(seconds=10)
        if call_status is CallStatus.IN_PROGRESS
        else None,
    )
    change = run(alert, Action.CLOSE)
    assert change.fields["call_status"] is ended_as
    assert change.fields["call_ended_at"] == LATER
    assert [e.type for e in change.events] == [
        ArchiveType.STATUS_CHANGED,
        ArchiveType.CALL_STATUS,
        ArchiveType.ALERT_CLOSED,
    ]
    call_detail = change.events[1].detail
    assert call_detail.get("reason") == reason
    assert call_detail["call"]["status"] == ended_as.value
    if ended_as is CallStatus.COMPLETED:
        assert call_detail["call"]["duration_sec"] == 30

    updated, to_dispatcher, closing = change.messages
    assert updated.console == {
        "type": "call.updated",
        "id": alert.id,
        "call_id": "call-1",
        "status": ended_as.value,
    }
    assert updated.citizen == {"type": "call.hangup", "call_id": "call-1", "reason": "ALERT_FINAL"}
    assert updated.close_citizen is None
    assert to_dispatcher.console_to == DINA
    assert to_dispatcher.console == {
        "type": "call.hangup",
        "id": alert.id,
        "call_id": "call-1",
        "reason": "ALERT_FINAL",
    }
    assert to_dispatcher.citizen is None
    assert closing.close_citizen == 4000  # the close message is always last
    assert closing.console is not None
    assert closing.console["type"] == "alert.updated"
    assert closing.console["seq"] == alert.seq + 3


def test_final_change_with_finished_call_does_not_touch_it(new_alert: Factory) -> None:
    alert = in_status(
        new_alert,
        AlertStatus.ON_SCENE,
        call_id="call-1",
        call_status=CallStatus.COMPLETED,
        call_dispatcher_id=DINA,
    )
    change = run(alert, Action.CLOSE)
    assert "call_status" not in change.fields
    assert len(change.messages) == 1
