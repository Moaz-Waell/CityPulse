"""Inbound frame parsing (P4-02 R10: frame parsing table) — SAD Tables 4.6/4.7, §19.8."""

from __future__ import annotations

import json
from typing import Any

import pytest

from emergency.domain.frames import (
    GPS_BATCH_MAX,
    AuthFrame,
    CallFrame,
    GpsBatchFrame,
    GpsFrame,
    PongFrame,
    parse_auth,
    parse_console,
    parse_track,
)

ALERT = "5743a1c2-7f3e-4c55-9f0a-1b2c3d4e5f60"
TS = "2026-12-07T10:00:03Z"


def gps(seq: int = 1, **over: Any) -> dict[str, Any]:
    point: dict[str, Any] = {
        "type": "gps",
        "seq": seq,
        "lat": 30.0444,
        "lng": 31.2357,
        "acc": 8,
        "spd": 1.4,
        "hdg": 90,
        "ts": TS,
    }
    point.update(over)
    return point


def raw(value: Any) -> str:
    return json.dumps(value)


# ------------------------------------------------------------------ auth
def test_auth_frame_parses_and_hides_token_from_repr() -> None:
    frame = parse_auth(raw({"type": "auth", "token": "eyJsecret"}))
    assert frame == AuthFrame("eyJsecret")
    assert "eyJsecret" not in repr(frame)


@pytest.mark.parametrize(
    "text",
    [
        "not json",
        raw([1, 2]),
        raw({"type": "auth"}),
        raw({"type": "auth", "token": ""}),
        raw({"type": "auth", "token": 5}),
        raw({"type": "gps", "token": "x"}),
        raw({"token": "x"}),
    ],
)
def test_bad_auth_frames(text: str) -> None:
    assert parse_auth(text) is None


# ------------------------------------------------------------------ track channel
def test_gps_frame() -> None:
    frame = parse_track(raw(gps(42)))
    assert isinstance(frame, GpsFrame)
    assert frame.point.seq == 42
    assert (frame.point.lat, frame.point.lng, frame.point.acc) == (30.0444, 31.2357, 8.0)
    assert frame.point.ts.isoformat() == "2026-12-07T10:00:03+00:00"


def test_gps_without_acc_is_accepted() -> None:
    body = gps()
    del body["acc"]
    frame = parse_track(raw(body))
    assert isinstance(frame, GpsFrame)
    assert frame.point.acc is None


@pytest.mark.parametrize(
    "override",
    [
        {"seq": -1},
        {"seq": 1.5},
        {"seq": True},
        {"seq": "1"},
        {"lat": 90.1},
        {"lat": -90.1},
        {"lng": 180.5},
        {"lat": "30"},
        {"lat": None},
        {"acc": -1},
        {"acc": "8"},
        {"ts": "2026-12-07T10:00:03"},  # no offset
        {"ts": "yesterday"},
        {"ts": None},
    ],
)
def test_bad_gps_points_are_dropped(override: dict[str, Any]) -> None:
    assert parse_track(raw(gps(**override))) is None


def test_gps_batch_is_sorted_by_seq() -> None:
    frame = parse_track(raw({"type": "gps_batch", "points": [gps(3), gps(1), gps(2)]}))
    assert isinstance(frame, GpsBatchFrame)
    assert [p.seq for p in frame.points] == [1, 2, 3]


@pytest.mark.parametrize(
    "points",
    [
        [],
        [gps(i) for i in range(GPS_BATCH_MAX + 1)],
        [gps(1), gps(2, lat=200)],  # one bad point drops the whole frame
        "nope",
    ],
)
def test_bad_batches_are_dropped(points: Any) -> None:
    assert parse_track(raw({"type": "gps_batch", "points": points})) is None


def test_batch_of_exactly_50_points_is_accepted() -> None:
    frame = parse_track(raw({"type": "gps_batch", "points": [gps(i) for i in range(50)]}))
    assert isinstance(frame, GpsBatchFrame)
    assert len(frame.points) == 50


def test_pong_on_both_channels() -> None:
    assert parse_track(raw({"type": "pong"})) == PongFrame()
    assert parse_console(raw({"type": "pong"})) == PongFrame()


@pytest.mark.parametrize(
    "frame",
    [
        {"type": "auth", "token": "again"},
        {"type": "ping"},
        {"type": "position"},
        {"type": "call.offer", "call_id": "c1", "sdp": "v=0"},  # console-only frame
        {"type": "call.incoming", "call_id": "c1"},
        {"type": "nope"},
        {"no": "type"},
    ],
)
def test_unknown_track_frames_are_dropped(frame: dict[str, Any]) -> None:
    assert parse_track(raw(frame)) is None


# ------------------------------------------------------------------ call frames (§19.8)
@pytest.mark.parametrize(
    ("frame", "expected"),
    [
        (
            {"type": "call.answer", "call_id": "c1", "sdp": "v=0", "extra": 1},
            {"type": "call.answer", "call_id": "c1", "sdp": "v=0"},
        ),
        ({"type": "call.reject", "call_id": "c1"}, {"type": "call.reject", "call_id": "c1"}),
        (
            {"type": "call.ice", "call_id": "c1", "candidate": {"candidate": "a", "sdpMid": "0"}},
            {"type": "call.ice", "call_id": "c1", "candidate": {"candidate": "a", "sdpMid": "0"}},
        ),
        ({"type": "call.hangup", "call_id": "c1"}, {"type": "call.hangup", "call_id": "c1"}),
        (
            {"type": "call.hangup", "call_id": "c1", "reason": "ICE_FAILED"},
            {"type": "call.hangup", "call_id": "c1", "reason": "ICE_FAILED"},
        ),
        (
            {"type": "call.connected", "call_id": "c1"},
            {"type": "call.connected", "call_id": "c1"},
        ),
    ],
)
def test_app_call_frames(frame: dict[str, Any], expected: dict[str, Any]) -> None:
    parsed = parse_track(raw(frame))
    assert isinstance(parsed, CallFrame)
    assert parsed.alert_id is None
    assert parsed.frame == expected
    assert "v=0" not in repr(parsed)


@pytest.mark.parametrize(
    "frame",
    [
        {"type": "call.answer", "call_id": "c1"},  # no sdp
        {"type": "call.answer", "call_id": "c1", "sdp": ""},
        {"type": "call.ice", "call_id": "c1"},
        {"type": "call.reject"},  # no call_id
        {"type": "call.reject", "call_id": ""},
        {"type": "call.reject", "call_id": "x" * 65},
        {"type": "call.hangup", "call_id": "c1", "reason": 5},
    ],
)
def test_bad_app_call_frames(frame: dict[str, Any]) -> None:
    assert parse_track(raw(frame)) is None


def test_console_call_frames_carry_the_alert_id() -> None:
    parsed = parse_console(raw({"type": "call.offer", "id": ALERT, "call_id": "c1", "sdp": "v=0"}))
    assert isinstance(parsed, CallFrame)
    assert parsed.alert_id == ALERT
    assert parsed.frame == {"type": "call.offer", "id": ALERT, "call_id": "c1", "sdp": "v=0"}


@pytest.mark.parametrize(
    "frame",
    [
        {"type": "call.offer", "call_id": "c1", "sdp": "v=0"},  # no id
        {"type": "call.offer", "id": "not-a-uuid", "call_id": "c1", "sdp": "v=0"},
        {"type": "call.answer", "id": ALERT, "call_id": "c1", "sdp": "v=0"},  # app-only
        {"type": "call.reject", "id": ALERT, "call_id": "c1"},  # app-only
        {"type": "gps", "seq": 1},
        {"type": "auth", "token": "x"},
    ],
)
def test_bad_console_frames(frame: dict[str, Any]) -> None:
    assert parse_console(raw(frame)) is None
