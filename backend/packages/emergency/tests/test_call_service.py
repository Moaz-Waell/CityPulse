"""``CallService`` (P4-03 R5-R8) on fakes: every status rule of §19.8 on a fake clock, every
sender-check drop, relays and the in-memory "connected" sides. No Redis.

``FakeStore.mutate`` follows the real store's contract: it runs ``fn`` on the current alert and
applies the change (``seq`` + events, messages recorded in order). A test can make ``fn`` run
twice (``retries``) to prove the service survives a ``WatchError`` retry.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import pytest

from emergency.adapters.voice_fake import (
    COMPLETED_AFTER_S,
    IN_PROGRESS_AFTER_S,
    RINGING_AFTER_S,
)
from emergency.adapters.voice_fake import (
    FakeVoice as RealFakeVoice,
)
from emergency.domain.alerts import Alert, AlertStatus, Branch, CallStatus, Priority
from emergency.domain.call_service import (
    CallService,
    VoiceMode,
    parse_ice_servers,
)
from emergency.domain.call_state import AlertFinalError, CallInProgressError
from emergency.domain.dispatch import DispatchMessage
from emergency.domain.events import ArchiveType, PendingEvent
from emergency.domain.ports import NO_CHANGE, AlertNotFound, Change

T0 = datetime(2026, 12, 8, 10, 0, 0, tzinfo=UTC)
ICE = [{"urls": "stun:stun.l.google.com:19302"}]
REPORTER = "11111111-1111-4111-8111-111111111111"
DINA = "22222222-2222-4222-8222-222222222222"
KARIM = "33333333-3333-4333-8333-333333333333"
SDP = "v=0\r\no=- 1 2 IN IP4 192.168.1.10\r\na=candidate:1 1 udp 1 192.168.1.10 5000 typ host"


def make_alert(**overrides: Any) -> Alert:
    values: dict[str, Any] = {
        "id": str(uuid4()),
        "reporter_id": REPORTER,
        "reporter_phone": "+201000000003",
        "reporter_kyc_status": "VERIFIED",
        "branch": Branch.AMBULANCE,
        "sub_type": "UNCONSCIOUS",
        "priority": Priority.P1,
        "status": AlertStatus.ACKNOWLEDGED,
        "lat": 30.0444,
        "lng": 31.2357,
        "accuracy_m": 8.0,
        "created_at": T0 - timedelta(minutes=1),
        "handled_by": DINA,
        "seq": 2,
    }
    values.update(overrides)
    return Alert(**values)


@dataclass
class FakeStore:
    alerts: dict[str, Alert] = field(default_factory=dict)
    events: list[tuple[str, PendingEvent]] = field(default_factory=list)
    messages: list[DispatchMessage] = field(default_factory=list)
    retries: int = 0  # run fn this many extra times first, discarding the result (WatchError)
    calls: int = 0

    async def get(self, alert_id: str) -> Alert | None:
        return self.alerts.get(alert_id)

    async def active_ids(self) -> list[str]:
        return [a.id for a in self.alerts.values() if not a.is_final]

    async def mutate(self, alert_id: str, fn: Callable[[Alert], Change]) -> Alert:
        self.calls += 1
        current = self.alerts.get(alert_id)
        if current is None:
            raise AlertNotFound("Emergency not found.")
        for _ in range(self.retries):
            fn(current)
        self.retries = 0
        change = fn(current)
        if change.is_empty:
            return current
        after = change.applied_to(current)
        self.alerts[alert_id] = after
        self.events += [(alert_id, e) for e in change.events]
        self.messages += list(change.messages)
        return after


@dataclass
class FakeBus:
    messages: list[DispatchMessage] = field(default_factory=list)

    async def publish(self, message: DispatchMessage) -> None:
        self.messages.append(message)


class Clock:
    def __init__(self) -> None:
        self.now = T0

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += timedelta(seconds=seconds)


@dataclass
class Env:
    service: CallService
    store: FakeStore
    bus: FakeBus
    clock: Clock

    def alert(self, alert_id: str) -> Alert:
        return self.store.alerts[alert_id]

    def add(self, **overrides: Any) -> Alert:
        alert = make_alert(**overrides)
        self.store.alerts[alert.id] = alert
        return alert

    def statuses(self) -> list[tuple[str, str | None]]:
        """(status, reason) of every CALL_STATUS event, in order."""
        return [
            (e.detail["call"]["status"], e.detail.get("reason"))
            for _, e in self.store.events
            if e.type is ArchiveType.CALL_STATUS
        ]

    def all_messages(self) -> list[DispatchMessage]:
        return [*self.store.messages, *self.bus.messages]

    def clear(self) -> None:
        self.store.messages.clear()
        self.store.events.clear()
        self.bus.messages.clear()


class FakeVoice:
    """Stand-in timeline: records the alerts it saw, changes nothing."""

    def __init__(self) -> None:
        self.seen: list[str] = []

    def step(self, alert: Alert, now: datetime) -> Change:
        self.seen.append(alert.id)
        return NO_CHANGE


def build(mode: VoiceMode = VoiceMode.WEBRTC, **kwargs: Any) -> Env:
    store, bus, clock = FakeStore(), FakeBus(), Clock()
    ids = iter(f"c{n}000000-0000-4000-8000-000000000000" for n in range(1, 10))
    service = CallService(
        store,
        bus,
        mode=mode,
        ice_servers=ICE,
        delivery_timeout_s=5,
        ring_timeout_s=30,
        clock=clock,
        new_id=lambda: next(ids),
        **kwargs,
    )
    return Env(service, store, bus, clock)


@pytest.fixture
def env() -> Env:
    return build()


async def ringing(env: Env) -> tuple[Alert, str]:
    alert = env.add()
    started = await env.service.request(alert.id, DINA)
    await env.service.delivered(alert.id, started.call_id)
    env.clear()
    return env.alert(alert.id), started.call_id


async def in_progress(env: Env) -> tuple[Alert, str]:
    alert, call_id = await ringing(env)
    await env.service.console_frame(alert.id, DINA, connected(alert.id, call_id))
    await env.service.citizen_frame(
        alert.id, REPORTER, {"type": "call.connected", "call_id": call_id}
    )
    env.clear()
    return env.alert(alert.id), call_id


def connected(alert_id: str, call_id: str) -> dict[str, Any]:
    return {"type": "call.connected", "id": alert_id, "call_id": call_id}


# ------------------------------------------------------------------ ICE servers (note 4)
def test_ice_servers_are_validated_once() -> None:
    assert parse_ice_servers(ICE) == ICE
    assert parse_ice_servers([{"urls": ["stun:a", "turn:b"], "username": "u", "credential": "p"}])
    bad_values: list[Any] = [[], [{}], [{"urls": 5}], [{"urls": []}], ["stun:a"], [{"urls": [1]}]]
    for bad in bad_values:
        with pytest.raises(ValueError, match="WEBRTC_ICE_SERVERS"):
            parse_ice_servers(bad)


def test_service_refuses_invalid_ice_servers() -> None:
    with pytest.raises(ValueError, match="WEBRTC_ICE_SERVERS"):
        CallService(
            FakeStore(),
            FakeBus(),
            mode=VoiceMode.WEBRTC,
            ice_servers=[{"url": "stun:x"}],
            delivery_timeout_s=5,
            ring_timeout_s=30,
        )


# ------------------------------------------------------------------ request (R5)
async def test_request_queues_the_call_and_rings_the_app(env: Env) -> None:
    alert = env.add()
    started = await env.service.request(alert.id, DINA)
    assert started.status is CallStatus.QUEUED
    assert started.ice_servers == ICE
    after = env.alert(alert.id)
    assert after.call_id == started.call_id
    assert after.call_status is CallStatus.QUEUED
    assert after.call_dispatcher_id == DINA
    assert after.call_requested_at == T0
    assert [e.type for _, e in env.store.events] == [ArchiveType.CALL_REQUESTED]
    updated, incoming = env.store.messages
    assert updated.console == {
        "type": "call.updated",
        "id": alert.id,
        "call_id": started.call_id,
        "status": "QUEUED",
    }
    assert updated.console_to is None
    assert incoming.citizen == {
        "type": "call.incoming",
        "call_id": started.call_id,
        "emergency_id": alert.id,
        "ice_servers": ICE,
    }


async def test_request_returns_the_id_that_was_written_after_a_retry(env: Env) -> None:
    alert = env.add()
    env.store.retries = 2
    started = await env.service.request(alert.id, DINA)
    assert env.alert(alert.id).call_id == started.call_id


async def test_request_errors(env: Env) -> None:
    with pytest.raises(AlertNotFound):
        await env.service.request(str(uuid4()), DINA)
    final = env.add(status=AlertStatus.CLOSED)
    with pytest.raises(AlertFinalError):
        await env.service.request(final.id, DINA)
    busy = env.add()
    await env.service.request(busy.id, DINA)
    with pytest.raises(CallInProgressError):
        await env.service.request(busy.id, KARIM)


async def test_a_new_call_after_a_finished_one(env: Env) -> None:
    alert, call_id = await ringing(env)
    await env.service.citizen_frame(alert.id, REPORTER, {"type": "call.reject", "call_id": call_id})
    again = await env.service.request(alert.id, KARIM)
    assert again.call_id != call_id
    assert env.alert(alert.id).call_status is CallStatus.QUEUED


async def test_fake_request_sends_nothing_to_the_app() -> None:
    env = build(VoiceMode.FAKE, fake_voice=FakeVoice())
    alert = env.add()
    await env.service.request(alert.id, DINA)
    assert [m.citizen for m in env.store.messages] == [None]
    assert env.store.messages[0].console is not None


# ------------------------------------------------------------------ delivered / deadlines (R7)
async def test_delivered_rings(env: Env) -> None:
    alert = env.add()
    started = await env.service.request(alert.id, DINA)
    env.clear()
    await env.service.delivered(alert.id, started.call_id)
    assert env.alert(alert.id).call_status is CallStatus.RINGING
    assert env.statuses() == [("RINGING", None)]
    (message,) = env.store.messages
    assert message.console is not None
    assert message.console["status"] == "RINGING"
    await env.service.delivered(alert.id, started.call_id)  # second time: nothing
    assert env.statuses() == [("RINGING", None)]


async def test_delivered_for_another_call_is_ignored(env: Env) -> None:
    alert = env.add()
    await env.service.request(alert.id, DINA)
    await env.service.delivered(alert.id, "other-call")
    assert env.alert(alert.id).call_status is CallStatus.QUEUED
    await env.service.delivered(str(uuid4()), "x")  # unknown alert: no error


async def test_queued_5_s_without_delivery_fails_citizen_offline(env: Env) -> None:
    alert = env.add()
    started = await env.service.request(alert.id, DINA)
    env.clear()
    env.clock.advance(4.9)
    await env.service.tick()
    assert env.alert(alert.id).call_status is CallStatus.QUEUED
    env.clock.advance(0.1)
    await env.service.tick()
    after = env.alert(alert.id)
    assert after.call_status is CallStatus.FAILED
    assert after.call_ended_at == env.clock.now
    assert env.statuses() == [("FAILED", "CITIZEN_OFFLINE")]
    hangups = [m for m in env.store.messages if m.console_to or m.citizen]
    assert {"type": "call.hangup", "call_id": started.call_id, "reason": "CITIZEN_OFFLINE"} in [
        m.citizen for m in hangups
    ]
    assert any(
        m.console_to == DINA
        and m.console
        == {
            "type": "call.hangup",
            "id": alert.id,
            "call_id": started.call_id,
            "reason": "CITIZEN_OFFLINE",
        }
        for m in hangups
    )


async def test_ringing_30_s_is_no_answer(env: Env) -> None:
    alert, _call_id = await ringing(env)
    env.clock.advance(29.9)
    await env.service.tick()
    assert env.alert(alert.id).call_status is CallStatus.RINGING
    env.clock.advance(0.1)
    await env.service.tick()
    assert env.alert(alert.id).call_status is CallStatus.NO_ANSWER
    assert env.statuses() == [("NO_ANSWER", "NO_ANSWER")]
    assert any(m.citizen and m.citizen["type"] == "call.hangup" for m in env.store.messages)
    assert any(m.console_to == DINA for m in env.store.messages)


async def test_tick_skips_alerts_without_an_active_call(env: Env) -> None:
    env.add()
    alert, _ = await in_progress(env)
    env.clock.advance(3600)
    await env.service.tick()
    assert env.alert(alert.id).call_status is CallStatus.IN_PROGRESS  # no deadline in a call
    assert env.statuses() == []


async def test_tick_survives_an_alert_that_vanished(env: Env) -> None:
    class Vanishing(FakeStore):
        async def active_ids(self) -> list[str]:
            return ["gone", *await super().active_ids()]

    store = Vanishing()
    service = CallService(
        store,
        FakeBus(),
        mode=VoiceMode.WEBRTC,
        ice_servers=ICE,
        delivery_timeout_s=5,
        ring_timeout_s=30,
    )
    await service.tick()


# ------------------------------------------------------------------ connected / hangup / reject
async def test_connected_from_both_sides_is_in_progress(env: Env) -> None:
    alert, call_id = await ringing(env)
    env.clock.advance(2)
    await env.service.console_frame(alert.id, DINA, connected(alert.id, call_id))
    assert env.alert(alert.id).call_status is CallStatus.RINGING  # one side only
    await env.service.citizen_frame(
        alert.id, REPORTER, {"type": "call.connected", "call_id": call_id}
    )
    after = env.alert(alert.id)
    assert after.call_status is CallStatus.IN_PROGRESS
    assert after.call_answered_at == env.clock.now
    assert env.statuses() == [("IN_PROGRESS", None)]
    assert env.bus.messages == []  # call.connected is consumed, never relayed


async def test_the_same_side_twice_is_not_both(env: Env) -> None:
    alert, call_id = await ringing(env)
    frame = {"type": "call.connected", "call_id": call_id}
    await env.service.citizen_frame(alert.id, REPORTER, frame)
    await env.service.citizen_frame(alert.id, REPORTER, frame)
    assert env.alert(alert.id).call_status is CallStatus.RINGING


async def test_connected_frames_arriving_together_both_count(env: Env) -> None:
    import asyncio

    alert, call_id = await ringing(env)
    await asyncio.gather(
        env.service.console_frame(alert.id, DINA, connected(alert.id, call_id)),
        env.service.citizen_frame(
            alert.id, REPORTER, {"type": "call.connected", "call_id": call_id}
        ),
    )
    assert env.alert(alert.id).call_status is CallStatus.IN_PROGRESS


async def test_hangup_in_progress_completes(env: Env) -> None:
    alert, call_id = await in_progress(env)
    env.clock.advance(42)
    await env.service.console_frame(
        alert.id, DINA, {"type": "call.hangup", "id": alert.id, "call_id": call_id}
    )
    after = env.alert(alert.id)
    assert after.call_status is CallStatus.COMPLETED
    assert after.call_ended_at == env.clock.now
    ((_, event),) = env.store.events
    assert event.detail["call"]["duration_sec"] == 42
    assert "reason" not in event.detail
    # the app (who did not hang up) gets the hangup, in the same mutate
    assert {"type": "call.hangup", "call_id": call_id} in [m.citizen for m in env.store.messages]
    assert not any(m.console_to for m in env.store.messages)


async def test_citizen_hangup_in_progress_goes_to_the_dispatcher(env: Env) -> None:
    alert, call_id = await in_progress(env)
    await env.service.citizen_frame(alert.id, REPORTER, {"type": "call.hangup", "call_id": call_id})
    assert env.alert(alert.id).call_status is CallStatus.COMPLETED
    relayed = [m for m in env.store.messages if m.console_to == DINA]
    assert [m.console for m in relayed] == [
        {"type": "call.hangup", "id": alert.id, "call_id": call_id}
    ]
    assert all(m.citizen is None for m in env.store.messages)


async def test_hangup_before_in_progress_is_cancelled(env: Env) -> None:
    alert, call_id = await ringing(env)
    await env.service.console_frame(
        alert.id, DINA, {"type": "call.hangup", "id": alert.id, "call_id": call_id}
    )
    assert env.alert(alert.id).call_status is CallStatus.NO_ANSWER
    assert env.statuses() == [("NO_ANSWER", "CANCELLED")]


async def test_hangup_ice_failed_is_failed(env: Env) -> None:
    alert, call_id = await in_progress(env)
    await env.service.citizen_frame(
        alert.id, REPORTER, {"type": "call.hangup", "call_id": call_id, "reason": "ICE_FAILED"}
    )
    assert env.alert(alert.id).call_status is CallStatus.FAILED
    assert env.statuses() == [("FAILED", "ICE_FAILED")]
    relayed = [m.console for m in env.store.messages if m.console_to == DINA]
    assert relayed == [
        {"type": "call.hangup", "id": alert.id, "call_id": call_id, "reason": "ICE_FAILED"}
    ]


async def test_reject_is_declined_and_relayed(env: Env) -> None:
    alert, call_id = await ringing(env)
    await env.service.citizen_frame(alert.id, REPORTER, {"type": "call.reject", "call_id": call_id})
    assert env.alert(alert.id).call_status is CallStatus.NO_ANSWER
    assert env.statuses() == [("NO_ANSWER", "DECLINED")]
    relayed = [m.console for m in env.store.messages if m.console_to == DINA]
    assert relayed == [{"type": "call.reject", "id": alert.id, "call_id": call_id}]


async def test_reject_after_the_call_ended_is_dropped(env: Env, caplog: Any) -> None:
    alert, call_id = await ringing(env)
    await env.service.citizen_frame(alert.id, REPORTER, {"type": "call.reject", "call_id": call_id})
    env.clear()
    with caplog.at_level(logging.INFO):
        await env.service.citizen_frame(
            alert.id, REPORTER, {"type": "call.reject", "call_id": call_id}
        )
    assert env.all_messages() == []
    assert "call frame dropped" in caplog.text


# ------------------------------------------------------------------ relays (R6)
async def test_offer_and_ice_relay_to_the_app_without_id(env: Env) -> None:
    alert, call_id = await ringing(env)
    await env.service.console_frame(
        alert.id, DINA, {"type": "call.offer", "id": alert.id, "call_id": call_id, "sdp": SDP}
    )
    cand = {"candidate": "candidate:1 1 udp 1 10.0.0.2 5000 typ host", "sdpMid": "0"}
    await env.service.console_frame(
        alert.id, DINA, {"type": "call.ice", "id": alert.id, "call_id": call_id, "candidate": cand}
    )
    assert [m.citizen for m in env.bus.messages] == [
        {"type": "call.offer", "call_id": call_id, "sdp": SDP},
        {"type": "call.ice", "call_id": call_id, "candidate": cand},
    ]
    assert all(m.console is None and m.emergency_id == alert.id for m in env.bus.messages)
    assert env.alert(alert.id).call_status is CallStatus.RINGING  # relays change no state


async def test_answer_and_ice_relay_to_the_calls_dispatcher_only(env: Env) -> None:
    alert, call_id = await ringing(env)
    await env.service.citizen_frame(
        alert.id, REPORTER, {"type": "call.answer", "call_id": call_id, "sdp": SDP}
    )
    await env.service.citizen_frame(
        alert.id, REPORTER, {"type": "call.ice", "call_id": call_id, "candidate": "c"}
    )
    assert [(m.console_to, m.console) for m in env.bus.messages] == [
        (DINA, {"type": "call.answer", "id": alert.id, "call_id": call_id, "sdp": SDP}),
        (DINA, {"type": "call.ice", "id": alert.id, "call_id": call_id, "candidate": "c"}),
    ]
    assert all(m.citizen is None for m in env.bus.messages)


# ------------------------------------------------------------------ drops (R6)
DROP_CASES = [
    # (side, sender, frame builder, reason)
    (
        "console",
        KARIM,
        lambda a, c: {"type": "call.offer", "id": a, "call_id": c, "sdp": SDP},
        "not_call_dispatcher",
    ),
    (
        "console",
        DINA,
        lambda a, c: {"type": "call.offer", "id": a, "call_id": "old", "sdp": SDP},
        "not_current_call",
    ),
    (
        "citizen",
        KARIM,
        lambda a, c: {"type": "call.answer", "call_id": c, "sdp": SDP},
        "not_reporter",
    ),
    (
        "citizen",
        REPORTER,
        lambda a, c: {"type": "call.answer", "call_id": "old", "sdp": SDP},
        "not_current_call",
    ),
    (
        "console",
        KARIM,
        lambda a, c: {"type": "call.hangup", "id": a, "call_id": c},
        "not_call_dispatcher",
    ),
    ("citizen", KARIM, lambda a, c: {"type": "call.reject", "call_id": c}, "not_reporter"),
    (
        "console",
        KARIM,
        lambda a, c: {"type": "call.connected", "id": a, "call_id": c},
        "not_call_dispatcher",
    ),
    (
        "citizen",
        REPORTER,
        lambda a, c: {"type": "call.offer", "call_id": c, "sdp": SDP},
        "wrong_side",
    ),
    (
        "console",
        DINA,
        lambda a, c: {"type": "call.answer", "id": a, "call_id": c, "sdp": SDP},
        "wrong_side",
    ),
    ("console", DINA, lambda a, c: {"type": "call.reject", "id": a, "call_id": c}, "wrong_side"),
    ("citizen", REPORTER, lambda a, c: {"type": "call.weird", "call_id": c}, "wrong_side"),
]


@pytest.mark.parametrize(("side", "sender", "frame", "reason"), DROP_CASES)
async def test_sender_checks_drop(
    env: Env, caplog: Any, side: str, sender: str, frame: Any, reason: str
) -> None:
    alert, call_id = await ringing(env)
    with caplog.at_level(logging.INFO, logger="emergency.domain.call_service"):
        if side == "console":
            await env.service.console_frame(alert.id, sender, frame(alert.id, call_id))
        else:
            await env.service.citizen_frame(alert.id, sender, frame(alert.id, call_id))
    assert env.all_messages() == []
    assert env.alert(alert.id).call_status is CallStatus.RINGING
    (record,) = [r for r in caplog.records if r.getMessage() == "call frame dropped"]
    assert record.reason == reason
    assert SDP not in caplog.text


async def test_frames_for_a_finished_call_are_dropped(env: Env, caplog: Any) -> None:
    alert, call_id = await in_progress(env)
    await env.service.console_frame(
        alert.id, DINA, {"type": "call.hangup", "id": alert.id, "call_id": call_id}
    )
    env.clear()
    with caplog.at_level(logging.INFO, logger="emergency.domain.call_service"):
        await env.service.citizen_frame(
            alert.id, REPORTER, {"type": "call.ice", "call_id": call_id, "candidate": "c"}
        )
    assert env.all_messages() == []
    assert any(getattr(r, "reason", None) == "call_not_active" for r in caplog.records)


async def test_frames_for_an_unknown_alert_are_dropped(env: Env, caplog: Any) -> None:
    with caplog.at_level(logging.INFO, logger="emergency.domain.call_service"):
        await env.service.console_frame(
            str(uuid4()), DINA, {"type": "call.offer", "id": "x", "call_id": "c", "sdp": SDP}
        )
    assert env.all_messages() == []
    assert any(getattr(r, "reason", None) == "unknown_alert" for r in caplog.records)


async def test_fake_mode_drops_every_frame() -> None:
    env = build(VoiceMode.FAKE, fake_voice=FakeVoice())
    alert = env.add()
    started = await env.service.request(alert.id, DINA)
    env.clear()
    await env.service.console_frame(
        alert.id,
        DINA,
        {"type": "call.offer", "id": alert.id, "call_id": started.call_id, "sdp": SDP},
    )
    await env.service.delivered(alert.id, started.call_id)
    assert env.all_messages() == []
    assert env.alert(alert.id).call_status is CallStatus.QUEUED


# ------------------------------------------------------------------ memory (note 5)
async def test_connected_memory_is_cleared_on_a_terminal_status(env: Env) -> None:
    alert, call_id = await ringing(env)
    await env.service.console_frame(alert.id, DINA, connected(alert.id, call_id))
    assert env.service.pending_connected == 1
    await env.service.citizen_frame(alert.id, REPORTER, {"type": "call.reject", "call_id": call_id})
    assert env.service.pending_connected == 0


async def test_connected_memory_is_cleared_when_in_progress(env: Env) -> None:
    await in_progress(env)
    assert env.service.pending_connected == 0


async def test_connected_memory_is_cleared_when_the_alert_leaves_live(env: Env) -> None:
    alert, call_id = await ringing(env)
    await env.service.console_frame(alert.id, DINA, connected(alert.id, call_id))
    env.store.alerts[alert.id] = env.alert(alert.id).with_fields({"status": AlertStatus.CLOSED})
    await env.service.tick()
    assert env.service.pending_connected == 0


async def test_connected_memory_is_cleared_after_a_deadline(env: Env) -> None:
    alert, call_id = await ringing(env)
    await env.service.citizen_frame(
        alert.id, REPORTER, {"type": "call.connected", "call_id": call_id}
    )
    env.clock.advance(31)
    await env.service.tick()
    assert env.alert(alert.id).call_status is CallStatus.NO_ANSWER
    assert env.service.pending_connected == 0


# ------------------------------------------------------------------ fake provider wiring
async def test_fake_mode_tick_runs_the_timeline_only() -> None:
    voice = FakeVoice()
    env = build(VoiceMode.FAKE, fake_voice=voice)
    alert = env.add()
    await env.service.request(alert.id, DINA)
    env.clock.advance(60)  # far past every webrtc deadline
    await env.service.tick()
    assert voice.seen == [alert.id]
    assert env.alert(alert.id).call_status is CallStatus.QUEUED  # no CITIZEN_OFFLINE in fake


def test_fake_mode_needs_a_timeline() -> None:
    with pytest.raises(ValueError, match="fake"):
        build(VoiceMode.FAKE)


# ------------------------------------------------------------------ logs (R8)
async def test_one_log_line_per_status_change_without_secrets(env: Env, caplog: Any) -> None:
    with caplog.at_level(logging.INFO, logger="emergency.domain.call_service"):
        alert, call_id = await ringing(env)
        await env.service.console_frame(
            alert.id, DINA, {"type": "call.offer", "id": alert.id, "call_id": call_id, "sdp": SDP}
        )
        await env.service.citizen_frame(
            alert.id, REPORTER, {"type": "call.reject", "call_id": call_id}
        )
    lines = [r for r in caplog.records if r.getMessage() == "call status"]
    assert [(r.status, r.reason) for r in lines] == [
        ("QUEUED", None),
        ("RINGING", None),
        ("NO_ANSWER", "DECLINED"),
    ]
    assert all(r.emergency_id == alert.id and r.call_id == call_id for r in lines)
    assert SDP not in caplog.text
    assert "+20" not in caplog.text
    assert REPORTER not in caplog.text


# ------------------------------------------------------------------ fake provider timeline (§19.8)


def test_timeline_constants_match_the_contract() -> None:
    assert (RINGING_AFTER_S, IN_PROGRESS_AFTER_S, COMPLETED_AFTER_S) == (1, 3, 8)


def test_step_is_one_status_at_a_time() -> None:
    voice = RealFakeVoice()
    alert = make_alert(
        call_id="c1",
        call_status=CallStatus.QUEUED,
        call_dispatcher_id=DINA,
        call_requested_at=T0,
    )
    from datetime import timedelta

    assert voice.step(alert, T0 + timedelta(seconds=0.9)).is_empty
    ringing = voice.step(alert, T0 + timedelta(seconds=1))
    assert ringing.fields["call_status"] is CallStatus.RINGING
    # far past every offset: still one step only
    later = ringing.applied_to(alert)
    assert voice.step(later, T0 + timedelta(seconds=2.9)).is_empty
    progress = voice.step(later, T0 + timedelta(seconds=3))
    assert progress.fields["call_status"] is CallStatus.IN_PROGRESS
    talking = progress.applied_to(later)
    assert voice.step(talking, T0 + timedelta(seconds=7.9)).is_empty
    done = voice.step(talking, T0 + timedelta(seconds=8))
    assert done.fields["call_status"] is CallStatus.COMPLETED
    assert voice.step(done.applied_to(talking), T0 + timedelta(seconds=99)).is_empty


def test_step_ignores_alerts_without_a_call() -> None:
    from datetime import timedelta

    assert RealFakeVoice().step(make_alert(), T0 + timedelta(seconds=9)).is_empty


async def test_full_fake_call_through_the_tick() -> None:
    env = build(VoiceMode.FAKE, fake_voice=RealFakeVoice())
    alert = env.add()
    started = await env.service.request(alert.id, DINA)
    seen: list[str] = []
    for _ in range(10):
        env.clock.advance(1)
        await env.service.tick()
        status = env.alert(alert.id).call_status
        assert status is not None
        if not seen or seen[-1] != status.value:
            seen.append(status.value)
    assert seen == ["RINGING", "IN_PROGRESS", "COMPLETED"]
    events = [e for _, e in env.store.events if e.type is ArchiveType.CALL_STATUS]
    assert events[-1].detail["call"]["duration_sec"] == 5
    assert events[-1].detail["call"]["call_id"] == started.call_id
    assert all(m.citizen is None for m in env.store.messages)  # nothing to the app
    consoles = [m.console["status"] for m in env.store.messages if m.console]
    assert consoles == ["QUEUED", "RINGING", "IN_PROGRESS", "COMPLETED"]


async def test_fake_call_on_a_final_alert_is_left_alone() -> None:
    env = build(VoiceMode.FAKE, fake_voice=RealFakeVoice())
    alert = env.add(
        status=AlertStatus.CLOSED,
        call_id="c1",
        call_status=CallStatus.QUEUED,
        call_requested_at=T0,
    )
    env.clock.advance(9)
    await env.service.tick()
    assert env.alert(alert.id).call_status is CallStatus.QUEUED


# ------------------------------------------------------------------ P4-06 R1: no duplicate messages
def frame_log(env: Env) -> list[tuple[str, str, Any]]:
    """Every published frame as ``(target, type, status-or-reason)``."""
    out: list[tuple[str, str, Any]] = []
    for m in env.all_messages():
        if m.console is not None:
            target = f"console:{m.console_to}" if m.console_to else "consoles"
            out.append(
                (target, m.console["type"], m.console.get("status", m.console.get("reason")))
            )
        if m.citizen is not None:
            out.append(("citizen", m.citizen["type"], m.citizen.get("reason")))
    return out


async def test_request_sends_queued_exactly_once(env: Env) -> None:
    alert = env.add()
    await env.service.request(alert.id, DINA)
    assert frame_log(env) == [
        ("consoles", "call.updated", "QUEUED"),
        ("citizen", "call.incoming", None),
    ]


async def test_decline_reaches_the_console_exactly_once(env: Env) -> None:
    """AC4: one call.updated NO_ANSWER + one call.reject, no call.hangup anywhere."""
    alert, call_id = await ringing(env)
    await env.service.citizen_frame(alert.id, REPORTER, {"type": "call.reject", "call_id": call_id})
    assert frame_log(env) == [
        ("consoles", "call.updated", "NO_ANSWER"),
        (f"console:{DINA}", "call.reject", None),
    ]


@pytest.mark.parametrize(
    ("side", "user", "expected_peer"),
    [
        ("console", DINA, ("citizen", "call.hangup", None)),
        ("citizen", REPORTER, (f"console:{DINA}", "call.hangup", None)),
    ],
)
async def test_hangup_reaches_the_other_side_exactly_once(
    env: Env, side: str, user: str, expected_peer: tuple[str, str, Any]
) -> None:
    alert, call_id = await in_progress(env)
    frame: dict[str, Any] = {"type": "call.hangup", "call_id": call_id}
    if side == "console":
        await env.service.console_frame(alert.id, user, {**frame, "id": alert.id})
    else:
        await env.service.citizen_frame(alert.id, user, frame)
    assert frame_log(env) == [("consoles", "call.updated", "COMPLETED"), expected_peer]


@pytest.mark.parametrize(("advance", "reason"), [(6, "CITIZEN_OFFLINE"), (31, "NO_ANSWER")])
async def test_deadlines_hang_up_both_sides_exactly_once(
    env: Env, advance: int, reason: str
) -> None:
    alert = env.add()
    started = await env.service.request(alert.id, DINA)
    if reason == "NO_ANSWER":
        await env.service.delivered(alert.id, started.call_id)
    env.clear()
    env.clock.advance(advance)
    await env.service.tick()
    await env.service.tick()  # a second tick changes nothing
    status = "FAILED" if reason == "CITIZEN_OFFLINE" else "NO_ANSWER"
    assert sorted(frame_log(env)) == sorted(
        [
            ("consoles", "call.updated", status),
            ("citizen", "call.hangup", reason),
            (f"console:{DINA}", "call.hangup", reason),
        ]
    )


async def test_fake_mode_sends_only_the_call_updated_timeline() -> None:
    """Fake voice: every path (request, timeline ticks) → consoles see only call.updated."""
    env = build(VoiceMode.FAKE, fake_voice=RealFakeVoice())
    alert = env.add()
    await env.service.request(alert.id, DINA)
    for _ in range(10):
        env.clock.advance(1)
        await env.service.tick()
    assert frame_log(env) == [
        ("consoles", "call.updated", s) for s in ("QUEUED", "RINGING", "IN_PROGRESS", "COMPLETED")
    ]


async def test_fake_mode_call_past_the_ring_deadline_sends_no_hangup() -> None:
    """Fake voice, a RINGING call far past 30 s: no call.hangup / call.reject frame anywhere."""
    env = build(VoiceMode.FAKE, fake_voice=RealFakeVoice())
    alert = env.add(
        call_id="c1",
        call_status=CallStatus.RINGING,
        call_dispatcher_id=DINA,
        call_requested_at=T0 - timedelta(seconds=60),
    )
    for _ in range(3):
        await env.service.tick()
    assert env.alert(alert.id).call_status is CallStatus.COMPLETED
    assert {t for _, t, _ in frame_log(env)} == {"call.updated"}
    assert all(m.citizen is None and m.console_to is None for m in env.all_messages())
