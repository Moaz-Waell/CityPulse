"""Live Tracking Handler ``/ws/emergency/{id}/track`` on a real Redis (P4-02 R1-R4, R7, R10)."""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from typing import Any
from uuid import uuid4

import pytest

from emergency.domain import dispatch
from emergency.domain.alerts import AlertStatus

Env = Any


def gps(seq: int, lat: float = 30.0444, ts: str = "2026-12-07T10:00:03Z") -> dict[str, Any]:
    return {"type": "gps", "seq": seq, "lat": lat, "lng": 31.2357, "acc": 6, "ts": ts}


# ------------------------------------------------------------------ R1 / R2: auth and access
def test_no_auth_frame_closes_4408(ws_env: Callable[..., Env]) -> None:
    env = ws_env(ws_auth_timeout_s=0.3)
    alert = env.alert()
    ws = env.connect(f"/ws/emergency/{alert.id}/track")
    started = time.monotonic()
    code, frames = env.close_code(ws)
    assert code == 4408
    assert frames == []
    assert time.monotonic() - started < 2


@pytest.mark.parametrize(
    "first",
    [
        {"type": "auth", "token": "not-a-jwt"},
        {"type": "gps", "seq": 1},
        {"type": "auth"},
    ],
)
def test_bad_first_frame_closes_4401(ws_env: Callable[..., Env], first: dict[str, Any]) -> None:
    env = ws_env()
    alert = env.alert()
    ws = env.connect(f"/ws/emergency/{alert.id}/track")
    ws.send_json(first)
    assert env.close_code(ws)[0] == 4401


def test_expired_token_closes_4401(ws_env: Callable[..., Env]) -> None:
    env = ws_env()
    alert = env.alert()
    ws = env.connect(f"/ws/emergency/{alert.id}/track")
    past = int(time.time()) - 3600
    ws.send_json({"type": "auth", "token": env.token("sara", iat=past - 900, exp=past)})
    assert env.close_code(ws)[0] == 4401


def test_another_citizen_closes_4403(ws_env: Callable[..., Env]) -> None:
    env = ws_env()
    alert = env.alert("sara")
    ws = env.connect(f"/ws/emergency/{alert.id}/track")
    ws.send_json({"type": "auth", "token": env.token("nour")})
    assert env.close_code(ws)[0] == 4403


@pytest.mark.parametrize("alert_id", [str(uuid4()), "not-a-uuid"])
def test_unknown_alert_closes_4404(ws_env: Callable[..., Env], alert_id: str) -> None:
    env = ws_env()
    ws = env.connect(f"/ws/emergency/{alert_id}/track")
    ws.send_json({"type": "auth", "token": env.token("sara")})
    assert env.close_code(ws)[0] == 4404


def test_unknown_alert_is_checked_before_the_owner(ws_env: Callable[..., Env]) -> None:
    env = ws_env()
    ws = env.connect(f"/ws/emergency/{uuid4()}/track")
    ws.send_json({"type": "auth", "token": env.token("dina")})  # not a reporter of anything
    assert env.close_code(ws)[0] == 4404


def test_final_alert_sends_status_then_4000(ws_env: Callable[..., Env]) -> None:
    env = ws_env()
    alert = env.alert()
    assert env.act("dina", alert.id, "false-alarm", {"reason": "test"}).status_code == 200
    ws = env.connect(f"/ws/emergency/{alert.id}/track")
    ws.send_json({"type": "auth", "token": env.token("sara")})
    code, frames = env.close_code(ws)
    assert code == 4000
    assert [f["type"] for f in frames] == ["status"]
    assert frames[0]["status"] == "FALSE_ALARM"
    assert frames[0]["at"].endswith("Z")


def test_ready_carries_status_and_last_seq(ws_env: Callable[..., Env]) -> None:
    env = ws_env(gps_min_interval_s=0)
    alert = env.alert()
    ws, ready = env.track(alert.id)
    assert ready == {"type": "ready", "status": "RECEIVED", "last_seq": 0}
    ws.send_json(gps(7))
    deadline = time.monotonic() + 2
    while len(env.trail(alert.id)) < 2:
        assert time.monotonic() < deadline
        time.sleep(0.02)
    ws.close()
    _, again = env.track(alert.id)
    assert again == {"type": "ready", "status": "RECEIVED", "last_seq": 7}


# ------------------------------------------------------------------ R3: GPS
def test_gps_reaches_a_console_in_under_a_second(ws_env: Callable[..., Env]) -> None:
    env = ws_env()
    alert = env.alert()
    console = env.console()
    ws, _ = env.track(alert.id)
    before: Any = env.redis.hgetall(f"emergency:alert:{alert.id}")
    sent = time.monotonic()
    ws.send_json(gps(1, lat=30.0450, ts="2026-12-07T10:00:03.250Z"))
    frame = env.recv_type(console, "position")
    assert time.monotonic() - sent < 1.0
    assert frame == {
        "type": "position",
        "id": alert.id,
        "lat": 30.045,
        "lng": 31.2357,
        "acc": 6.0,
        "ts": "2026-12-07T10:00:03.250000Z",
    }
    trail = env.trail(alert.id)
    assert [p["seq"] for p in trail] == [0, 1]
    assert set(trail[1]) == {"seq", "lat", "lng", "acc", "ts"}
    pos = json.loads(env.redis.get(f"emergency:pos:{alert.id}") or "{}")
    assert pos["seq"] == 1
    assert 0 < env.redis.ttl(f"emergency:pos:{alert.id}") <= 15
    geo: Any = env.redis.geopos("emergency:live", alert.id)
    assert abs(geo[0][1] - 30.045) < 1e-4
    after: Any = env.redis.hgetall(f"emergency:alert:{alert.id}")
    assert after == before  # GPS never writes the alert hash


def test_gps_under_two_seconds_is_dropped_silently(ws_env: Callable[..., Env]) -> None:
    env = ws_env()  # default GPS_MIN_INTERVAL_S = 2
    alert = env.alert()
    console = env.console()
    ws, _ = env.track(alert.id)
    ws.send_json(gps(1))
    env.recv_type(console, "position")
    ws.send_json(gps(2))  # < 2 s later: dropped, no error frame, socket stays open
    ws.send_json({"type": "pong"})
    time.sleep(0.2)
    assert [p["seq"] for p in env.trail(alert.id)] == [0, 1]
    env.publish(dispatch.signal_back(alert.id))  # marker: the next console frame
    assert env.recv(console)["type"] == "signal.back"


def test_batch_goes_to_the_trail_in_order_and_only_the_newest_to_consoles(
    ws_env: Callable[..., Env],
) -> None:
    env = ws_env()
    alert = env.alert()
    console = env.console()
    ws, _ = env.track(alert.id)
    seqs = [4, 1, 12, 3, 2, 5, 6, 8, 7, 9, 11, 10]
    ws.send_json({"type": "gps_batch", "points": [gps(s) for s in seqs]})
    assert env.recv(ws) == {"type": "ack", "seq": 12}  # 12 points: crosses 5 and 10 → one ack
    position = env.recv_type(console, "position")
    env.publish(dispatch.signal_back(alert.id))
    assert env.recv(console)["type"] == "signal.back"  # no second position frame came first
    assert [p["seq"] for p in env.trail(alert.id)] == [0, *range(1, 13)]
    assert position["id"] == alert.id
    assert json.loads(env.redis.get(f"emergency:pos:{alert.id}") or "{}")["seq"] == 12


def test_batch_over_fifty_points_is_dropped(ws_env: Callable[..., Env]) -> None:
    env = ws_env()
    alert = env.alert()
    ws, _ = env.track(alert.id)
    ws.send_json({"type": "gps_batch", "points": [gps(s) for s in range(1, 52)]})
    ws.send_json({"type": "gps_batch", "points": [gps(s) for s in range(1, 51)]})
    assert env.recv(ws) == {"type": "ack", "seq": 50}
    assert len(env.trail(alert.id)) == 51  # intake point + the 50-point batch only


def test_ack_after_every_fifth_point(ws_env: Callable[..., Env]) -> None:
    env = ws_env(gps_min_interval_s=0)
    alert = env.alert()
    ws, _ = env.track(alert.id)
    for seq in range(1, 5):
        ws.send_json(gps(seq))
    ws.send_json({"type": "gps_batch", "points": [gps(5), gps(6)]})  # 5th point is in a batch
    assert env.recv(ws) == {"type": "ack", "seq": 6}
    for seq in range(7, 11):
        ws.send_json(gps(seq))
    assert env.recv(ws) == {"type": "ack", "seq": 10}


def test_gps_for_an_alert_that_went_final_is_not_stored(ws_env: Callable[..., Env]) -> None:
    env = ws_env(gps_min_interval_s=0)
    alert = env.alert()
    ws, _ = env.track(alert.id)
    # final without the dispatch close (simulates a point racing the final transition)
    env.redis.hset(f"emergency:alert:{alert.id}", mapping={"status": "CLOSED"})
    ws.send_json(gps(1))
    code, frames = env.close_code(ws)
    assert code == 4000
    assert [f["type"] for f in frames] == ["status"]
    assert frames[0]["status"] == "CLOSED"
    assert len(env.trail(alert.id)) == 1
    assert env.redis.zscore("emergency:live", alert.id) is not None  # untouched (not re-added)


# ------------------------------------------------------------------ R4: delivery
def test_status_change_reaches_citizen_and_console_and_final_closes_4000(
    ws_env: Callable[..., Env],
) -> None:
    env = ws_env()
    alert = env.alert()
    console = env.console("karim")
    ws, _ = env.track(alert.id)
    assert env.act("dina", alert.id, "acknowledge").status_code == 200
    status = env.recv(ws)
    assert status["type"] == "status"
    assert status["status"] == "ACKNOWLEDGED"
    updated = env.recv_type(console, "alert.updated")
    assert updated["status"] == "ACKNOWLEDGED"
    assert updated["sub_type"] == "HEART_BREATHING"
    assert updated["handled_by"] == env.users["dina"].sub
    assert "reporter_phone" not in updated
    assert "reporter_id" not in updated

    assert env.act("dina", alert.id, "false-alarm", {"reason": "test"}).status_code == 200
    code, frames = env.close_code(ws)
    assert code == 4000
    assert [f["type"] for f in frames] == ["status"]
    assert frames[0]["status"] == AlertStatus.FALSE_ALARM.value
    assert env.recv_type(console, "alert.updated")["status"] == "FALSE_ALARM"


def test_citizen_frames_go_only_to_that_alerts_sockets(ws_env: Callable[..., Env]) -> None:
    env = ws_env()
    one, two = env.alert("sara"), env.alert("nour")
    ws_one, _ = env.track(one.id, "sara")
    ws_two, _ = env.track(two.id, "nour")
    env.publish(dispatch.call_incoming(one.id, "call-1", []))
    assert env.recv(ws_one)["type"] == "call.incoming"
    env.publish(dispatch.call_incoming(two.id, "call-2", []))
    assert env.recv(ws_two)["call_id"] == "call-2"  # call-1 never reached the other alert


def test_call_incoming_marks_delivered_after_it_was_sent(ws_env: Callable[..., Env]) -> None:
    env = ws_env()
    alert = env.alert()
    ws, _ = env.track(alert.id)
    ice = [{"urls": "stun:stun.l.google.com:19302"}]
    env.publish(dispatch.call_incoming(alert.id, "call-1", ice))
    frame = env.recv(ws)
    assert frame == {
        "type": "call.incoming",
        "call_id": "call-1",
        "emergency_id": alert.id,
        "ice_servers": ice,
    }
    deadline = time.monotonic() + 2
    while ("delivered", alert.id, "call-1", None) not in env.calls.calls:
        assert time.monotonic() < deadline, env.calls.calls
        time.sleep(0.01)


def test_call_incoming_without_a_track_socket_is_not_delivered(
    ws_env: Callable[..., Env],
) -> None:
    env = ws_env()
    alert = env.alert()
    console = env.console()
    env.publish(dispatch.call_incoming(alert.id, "call-1", []))
    env.publish(dispatch.signal_back(alert.id))
    assert env.recv(console)["type"] == "signal.back"
    assert not [c for c in env.calls.calls if c[0] == "delivered"]


def test_app_call_frames_go_to_citizen_frame(ws_env: Callable[..., Env]) -> None:
    env = ws_env()
    alert = env.alert()
    ws, _ = env.track(alert.id)
    ws.send_json({"type": "call.answer", "call_id": "call-1", "sdp": "v=0 secret-sdp"})
    ws.send_json({"type": "call.ice", "call_id": "call-1"})  # malformed: dropped
    ws.send_json({"type": "call.reject", "call_id": "call-1"})
    deadline = time.monotonic() + 2
    while len(env.calls.calls) < 2:
        assert time.monotonic() < deadline, env.calls.calls
        time.sleep(0.01)
    sara = env.users["sara"].sub
    assert env.calls.calls == [
        (
            "citizen_frame",
            alert.id,
            sara,
            {"type": "call.answer", "call_id": "call-1", "sdp": "v=0 secret-sdp"},
        ),
        ("citizen_frame", alert.id, sara, {"type": "call.reject", "call_id": "call-1"}),
    ]


# ------------------------------------------------------------------ R7: limits and keep-alive
def test_frame_over_16_kb_closes_1009(ws_env: Callable[..., Env]) -> None:
    env = ws_env()
    alert = env.alert()
    ws, _ = env.track(alert.id)
    # 16 385 bytes in UTF-8 (multi-byte characters count as bytes, not characters)
    padding = "é" * ((16_385 - len('{"type":"pong","x":""}')) // 2 + 1)
    text = json.dumps({"type": "pong", "x": padding}, ensure_ascii=False)
    assert len(text.encode("utf-8")) > 16_384
    assert len(text) <= 16_384
    ws.send_text(text)
    assert env.close_code(ws)[0] == 1009


def test_more_than_20_bad_frames_in_a_minute_closes_1008(ws_env: Callable[..., Env]) -> None:
    env = ws_env()
    alert = env.alert()
    ws, _ = env.track(alert.id)
    for _ in range(20):
        ws.send_text("garbage")
    ws.send_json({"type": "pong"})
    env.publish(dispatch.alert_updated(alert, status_at=alert.created_at))
    assert env.recv(ws)["type"] == "status"  # 20 bad frames: still open
    ws.send_json({"type": "unknown"})
    assert env.close_code(ws)[0] == 1008


def test_ping_pong_keeps_the_socket_and_missed_pongs_close_1001(
    ws_env: Callable[..., Env],
) -> None:
    env = ws_env(ws_ping_interval_s=0.2)
    alert = env.alert()
    ws, _ = env.track(alert.id)
    for _ in range(5):  # answered pings never close
        assert env.recv(ws) == {"type": "ping"}
        ws.send_json({"type": "pong"})
    code, frames = env.close_code(ws)
    assert code == 1001
    assert [f["type"] for f in frames] == ["ping", "ping", "ping"]
