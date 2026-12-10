"""P4-06 R2 + fake voice on the lifecycle path: a final action (close, false alarm, cancel) that
ends an active call through ``call_state.end_for_final`` writes one ``call status`` log line after
the ``MULTI`` commits, and with ``VOICE_PROVIDER=fake`` sends no ``call.*`` frame but
``call.updated`` to consoles. Pure: a fake store, no Redis."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, cast
from uuid import uuid4

import pytest

from emergency.domain.alerts import Alert, AlertStatus, Branch, CallStatus, Priority
from emergency.domain.dispatch import DispatchMessage
from emergency.domain.emergency_state_machine import Action, ActionInput, InvalidTransition
from emergency.domain.lifecycle import LifecycleService
from emergency.domain.ports import AlertNotFound, Change

T0 = datetime(2026, 12, 9, 10, 0, 0, tzinfo=UTC)
REPORTER = "11111111-1111-4111-8111-111111111111"
DINA = "22222222-2222-4222-8222-222222222222"
PHONE = "+201000000003"


def make_alert(status: AlertStatus, call_status: CallStatus | None) -> Alert:
    values: dict[str, Any] = {
        "id": str(uuid4()),
        "reporter_id": REPORTER,
        "reporter_phone": PHONE,
        "reporter_kyc_status": "VERIFIED",
        "branch": Branch.AMBULANCE,
        "sub_type": "UNCONSCIOUS",
        "priority": Priority.P1,
        "status": status,
        "lat": 30.0444,
        "lng": 31.2357,
        "accuracy_m": 8.0,
        "created_at": T0 - timedelta(minutes=5),
        "handled_by": DINA,
        "seq": 4,
    }
    if call_status is not None:
        values |= {
            "call_id": "c1000000-0000-4000-8000-000000000000",
            "call_status": call_status,
            "call_dispatcher_id": DINA,
            "call_requested_at": T0 - timedelta(seconds=20),
        }
    return Alert(**values)


@dataclass
class FakeStore:
    alerts: dict[str, Alert] = field(default_factory=dict)
    messages: list[DispatchMessage] = field(default_factory=list)
    retries: int = 0
    committed: bool = False

    async def mutate(self, alert_id: str, fn: Callable[[Alert], Change]) -> Alert:
        current = self.alerts.get(alert_id)
        if current is None:
            raise AlertNotFound("Emergency not found.")
        for _ in range(self.retries):  # WatchError: fn runs again on the same alert
            fn(current)
        change = fn(current)
        after = change.applied_to(current)
        self.alerts[alert_id] = after
        self.messages += list(change.messages)
        self.committed = True
        return after


def build(*, voice_fake: bool = False) -> tuple[LifecycleService, FakeStore]:
    store = FakeStore()
    service = LifecycleService(
        cast(Any, store), cast(Any, None), cast(Any, None), clock=lambda: T0, voice_fake=voice_fake
    )
    return service, store


ACTIONS = [
    (Action.CLOSE, AlertStatus.ON_SCENE, DINA, ActionInput()),
    (Action.FALSE_ALARM, AlertStatus.ACKNOWLEDGED, DINA, ActionInput(reason="prank")),
    (Action.CANCEL, AlertStatus.ACKNOWLEDGED, REPORTER, ActionInput()),
]


def call_frames(store: FakeStore) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for m in store.messages:
        if m.console is not None and str(m.console["type"]).startswith("call."):
            out.append(
                (f"console:{m.console_to}" if m.console_to else "consoles", m.console["type"])
            )
        if m.citizen is not None and str(m.citizen["type"]).startswith("call."):
            out.append(("citizen", m.citizen["type"]))
    return out


@pytest.mark.parametrize(("action", "status", "actor", "body"), ACTIONS)
@pytest.mark.parametrize(
    ("call_status", "expected"),
    [
        (CallStatus.IN_PROGRESS, ("COMPLETED", None)),
        (CallStatus.RINGING, ("NO_ANSWER", "ALERT_FINAL")),
    ],
)
async def test_final_action_logs_the_ended_call_once(
    caplog: Any,
    action: Action,
    status: AlertStatus,
    actor: str,
    body: ActionInput,
    call_status: CallStatus,
    expected: tuple[str, str | None],
) -> None:
    service, store = build()
    alert = make_alert(status, call_status)
    store.alerts[alert.id] = alert
    store.retries = 1  # the log is written once, for the attempt that committed
    with caplog.at_level(logging.INFO, logger="emergency.domain.lifecycle"):
        await service.act(actor, action, alert.id, body)
    lines = [r for r in caplog.records if r.getMessage() == "call status"]
    assert len(lines) == 1
    (line,) = lines
    assert (line.emergency_id, line.call_id) == (alert.id, alert.call_id)
    assert (line.status, line.reason) == expected
    assert PHONE not in caplog.text
    assert REPORTER not in caplog.text
    # webrtc: exactly one call.hangup to each side, call.updated once
    assert sorted(call_frames(store)) == sorted(
        [
            ("consoles", "call.updated"),
            ("citizen", "call.hangup"),
            (f"console:{DINA}", "call.hangup"),
        ]
    )


async def test_final_action_without_a_call_logs_nothing(caplog: Any) -> None:
    service, store = build()
    alert = make_alert(AlertStatus.ON_SCENE, None)
    store.alerts[alert.id] = alert
    with caplog.at_level(logging.INFO, logger="emergency.domain.lifecycle"):
        await service.act(DINA, Action.CLOSE, alert.id, ActionInput())
    assert not [r for r in caplog.records if r.getMessage() == "call status"]


async def test_a_refused_action_logs_nothing(caplog: Any) -> None:
    service, store = build()
    alert = make_alert(AlertStatus.ACKNOWLEDGED, CallStatus.RINGING)
    store.alerts[alert.id] = alert
    with (
        caplog.at_level(logging.INFO, logger="emergency.domain.lifecycle"),
        pytest.raises(InvalidTransition),
    ):
        await service.act(DINA, Action.CLOSE, alert.id, ActionInput())  # not ON_SCENE → 409
    assert not [r for r in caplog.records if r.getMessage() == "call status"]
    assert not store.committed


@pytest.mark.parametrize(("action", "status", "actor", "body"), ACTIONS)
async def test_fake_voice_final_action_sends_only_call_updated(
    action: Action, status: AlertStatus, actor: str, body: ActionInput
) -> None:
    service, store = build(voice_fake=True)
    alert = make_alert(status, CallStatus.IN_PROGRESS)
    store.alerts[alert.id] = alert
    await service.act(actor, action, alert.id, body)
    assert call_frames(store) == [("consoles", "call.updated")]
    # the alert frames still go out: alert.updated + status, then the close of the app sockets
    last = store.messages[-1]
    assert last.console is not None
    assert last.console["type"] == "alert.updated"
    assert last.citizen is not None
    assert last.citizen["type"] == "status"
    assert last.close_citizen == 4000
    assert store.alerts[alert.id].call_status is CallStatus.COMPLETED
