"""``emergency:dispatch`` message + frames: exact fields of SAD Tables 4.6/4.7 and §19.7/19.8."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from typing import Any

import pytest

from emergency.domain import dispatch
from emergency.domain.alerts import Alert, AlertStatus, CallStatus, TrailPoint
from emergency.domain.dispatch import DispatchMessage

NOW = datetime(2026, 12, 7, 10, 0, 0, tzinfo=UTC)
Factory = Callable[..., Alert]
ICE = [{"urls": "stun:stun.l.google.com:19302"}]
POINT = TrailPoint(seq=4, lat=30.05, lng=31.24, acc=6.0, ts=NOW)


@pytest.fixture
def alert(new_alert: Factory) -> Alert:
    return new_alert(
        status=AlertStatus.ACKNOWLEDGED,
        handled_by="d-1",
        seq=2,
        call_id="c-1",
        call_status=CallStatus.RINGING,
        call_dispatcher_id="d-1",
    )


def test_alert_new_frame(alert: Alert) -> None:
    frame = dispatch.alert_new_frame(alert)
    assert frame == {
        "type": "alert.new",
        "alert": {
            "id": alert.id,
            "branch": "UNCLASSIFIED",
            "sub_type": None,
            "priority": "P1",
            "status": "ACKNOWLEDGED",
            "location": {"lat": 30.0444, "lng": 31.2357},
            "reporter_kyc_status": "VERIFIED",
            "created_at": "2026-12-07T10:00:00Z",
        },
    }


def test_alert_updated_frame_fields(alert: Alert) -> None:
    """Table 4.7 + ``sub_type`` right after ``branch`` (architect decision on P4-01)."""
    frame = dispatch.alert_updated_frame(alert)
    assert list(frame) == [
        "type",
        "id",
        "status",
        "branch",
        "sub_type",
        "priority",
        "handled_by",
        "seq",
    ]
    assert frame["sub_type"] is None
    with_sub_type = dispatch.alert_updated_frame(alert.with_fields({"sub_type": "UNCONSCIOUS"}))
    assert with_sub_type["sub_type"] == "UNCONSCIOUS"
    assert frame["seq"] == 2
    assert frame["handled_by"] == "d-1"


def test_console_frames(alert: Alert) -> None:
    assert dispatch.position_frame(alert.id, POINT) == {
        "type": "position",
        "id": alert.id,
        "lat": 30.05,
        "lng": 31.24,
        "acc": 6.0,
        "ts": "2026-12-07T10:00:00Z",
    }
    assert dispatch.signal_lost_frame(alert.id, NOW) == {
        "type": "signal.lost",
        "id": alert.id,
        "last_ts": "2026-12-07T10:00:00Z",
    }
    assert dispatch.signal_back_frame(alert.id) == {"type": "signal.back", "id": alert.id}
    assert dispatch.call_updated_frame(alert) == {
        "type": "call.updated",
        "id": alert.id,
        "call_id": "c-1",
        "status": "RINGING",
    }


def test_call_hangup_frames() -> None:
    # §19.8: server → console relays carry the alert `id`; server → app frames do not.
    assert dispatch.console_call_hangup_frame("a-1", "c-1") == {
        "type": "call.hangup",
        "id": "a-1",
        "call_id": "c-1",
    }
    assert dispatch.console_call_hangup_frame("a-1", "c-1", "ALERT_FINAL") == {
        "type": "call.hangup",
        "id": "a-1",
        "call_id": "c-1",
        "reason": "ALERT_FINAL",
    }
    assert dispatch.citizen_call_hangup_frame("c-1") == {"type": "call.hangup", "call_id": "c-1"}
    assert dispatch.citizen_call_hangup_frame("c-1", "ALERT_FINAL") == {
        "type": "call.hangup",
        "call_id": "c-1",
        "reason": "ALERT_FINAL",
    }
    message = dispatch.call_hangup_to_console("a-1", "d-1", "c-1", "ALERT_FINAL")
    assert message.console_to == "d-1"
    assert message.citizen is None


def test_app_frames() -> None:
    assert dispatch.status_frame(AlertStatus.DISPATCHED, NOW) == {
        "type": "status",
        "status": "DISPATCHED",
        "at": "2026-12-07T10:00:00Z",
    }
    assert dispatch.call_incoming_frame("a-1", "c-1", ICE) == {
        "type": "call.incoming",
        "call_id": "c-1",
        "emergency_id": "a-1",
        "ice_servers": ICE,
    }


def test_alert_updated_message_closes_citizen_only_when_final(new_alert: Factory) -> None:
    live = dispatch.alert_updated(new_alert(status=AlertStatus.DISPATCHED), status_at=NOW)
    assert live.close_citizen is None
    assert live.citizen is not None
    final = dispatch.alert_updated(new_alert(status=AlertStatus.CLOSED), status_at=NOW)
    assert final.close_citizen == dispatch.CLOSE_ALERT_FINAL == 4000
    console_only = dispatch.alert_updated(new_alert(status=AlertStatus.DISPATCHED))
    assert console_only.citizen is None


def test_message_json_round_trip(alert: Alert) -> None:
    message = DispatchMessage(
        alert.id,
        console=dispatch.alert_updated_frame(alert),
        console_to="d-1",
        citizen=dispatch.status_frame(alert.status, NOW),
        close_citizen=4000,
    )
    assert set(message.to_dict()) == {
        "emergency_id",
        "console",
        "console_to",
        "citizen",
        "close_citizen",
    }
    assert DispatchMessage.from_json(message.to_json()) == message
    assert DispatchMessage.from_json(message.to_json().encode()) == message
    bare = DispatchMessage("a-1")
    assert bare.to_dict() == {
        "emergency_id": "a-1",
        "console": None,
        "console_to": None,
        "citizen": None,
        "close_citizen": None,
    }


@pytest.mark.parametrize(
    "raw",
    [
        "not json",
        "[]",
        "{}",
        '{"emergency_id": 1}',
        '{"emergency_id": "a", "console": "x"}',
        '{"emergency_id": "a", "citizen": 1}',
        '{"emergency_id": "a", "close_citizen": "4000"}',
        '{"emergency_id": "a", "console_to": 7}',
    ],
)
def test_bad_message_is_rejected(raw: str) -> None:
    with pytest.raises(ValueError, match=r"dispatch message|must be"):
        DispatchMessage.from_json(raw)


def walk(value: Any) -> Iterator[tuple[str, Any]]:
    if isinstance(value, dict):
        for key, inner in value.items():
            yield key, inner
            yield from walk(inner)
    elif isinstance(value, list):
        for inner in value:
            yield from walk(inner)


def test_no_frame_or_message_ever_carries_the_reporter(alert: Alert) -> None:
    frames = [
        dispatch.alert_new_frame(alert),
        dispatch.alert_updated_frame(alert),
        dispatch.position_frame(alert.id, POINT),
        dispatch.signal_lost_frame(alert.id, NOW),
        dispatch.signal_back_frame(alert.id),
        dispatch.call_updated_frame(alert),
        dispatch.console_call_hangup_frame(alert.id, "c-1", "ALERT_FINAL"),
        dispatch.status_frame(alert.status, NOW),
        dispatch.call_incoming_frame(alert.id, "c-1", ICE),
        dispatch.citizen_call_hangup_frame("c-1", "ALERT_FINAL"),
    ]
    messages = [
        dispatch.alert_new(alert),
        dispatch.alert_updated(alert, status_at=NOW),
        dispatch.position(alert.id, POINT),
        dispatch.signal_lost(alert.id, NOW),
        dispatch.signal_back(alert.id),
        dispatch.call_updated(alert, citizen=dispatch.citizen_call_hangup_frame("c-1")),
        dispatch.call_incoming(alert.id, "c-1", ICE),
        dispatch.call_hangup_to_console(alert.id, "d-1", "c-1"),
    ]
    for payload in [*frames, *(m.to_dict() for m in messages)]:
        keys = {k for k, _ in walk(payload)}
        assert "reporter_phone" not in keys
        assert "reporter_id" not in keys
        text = str(payload)
        assert alert.reporter_phone is not None
        assert alert.reporter_phone not in text
        assert alert.reporter_id not in text
