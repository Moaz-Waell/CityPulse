"""Dispatcher Feed Hub ``/ws/emergency/console``, the signal-lost sweep and the dispatch listener
(P4-02 R1, R4-R6, R10) on a real Redis."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import Callable
from typing import Any

import pytest
from redis.asyncio import Redis

from emergency.adapters.realtime.pubsub import listen_dispatch
from emergency.adapters.realtime.signal import RedisSignalStore
from emergency.api import console_ws
from emergency.config import Settings
from emergency.domain import dispatch
from emergency.domain.dispatch import DispatchMessage
from emergency.domain.ports import RealtimeUnavailable
from emergency.domain.tracking import SignalState

Env = Any


# ------------------------------------------------------------------ R5: access
@pytest.mark.parametrize("name", ["sara", "worker"])
def test_non_dispatcher_roles_close_4403(ws_env: Callable[..., Env], name: str) -> None:
    env = ws_env()
    ws = env.connect("/ws/emergency/console")
    ws.send_json({"type": "auth", "token": env.token(name)})
    assert env.close_code(ws)[0] == 4403


def test_bad_token_closes_4401_and_silence_closes_4408(ws_env: Callable[..., Env]) -> None:
    env = ws_env(ws_auth_timeout_s=0.3)
    bad = env.connect("/ws/emergency/console")
    bad.send_json({"type": "auth", "token": "eyJ.not.valid"})
    assert env.close_code(bad)[0] == 4401
    silent = env.connect("/ws/emergency/console")
    assert env.close_code(silent)[0] == 4408


@pytest.mark.parametrize("name", ["dina", "mona"])
def test_dispatcher_and_manager_get_alert_new_without_a_ready_frame(
    ws_env: Callable[..., Env], name: str
) -> None:
    env = ws_env()
    console = env.console(name)
    alert = env.alert()
    frame = env.recv(console)  # the first frame is the alert, not a ready frame
    assert frame["type"] == "alert.new"
    assert frame["alert"]["id"] == alert.id
    assert "reporter_phone" not in json.dumps(frame)


def test_console_call_frames_go_to_console_frame(ws_env: Callable[..., Env]) -> None:
    env = ws_env()
    alert = env.alert()
    console = env.console("dina")
    console.send_json({"type": "call.offer", "id": alert.id, "call_id": "c1", "sdp": "v=0 s"})
    console.send_json({"type": "call.offer", "call_id": "c1", "sdp": "v=0"})  # no id: dropped
    console.send_json(
        {"type": "call.ice", "id": alert.id, "call_id": "c1", "candidate": {"candidate": "c"}}
    )
    deadline = time.monotonic() + 2
    while len(env.calls.calls) < 2:
        assert time.monotonic() < deadline, env.calls.calls
        time.sleep(0.01)
    dina = env.users["dina"].sub
    assert env.calls.calls == [
        (
            "console_frame",
            alert.id,
            dina,
            {"type": "call.offer", "id": alert.id, "call_id": "c1", "sdp": "v=0 s"},
        ),
        (
            "console_frame",
            alert.id,
            dina,
            {"type": "call.ice", "id": alert.id, "call_id": "c1", "candidate": {"candidate": "c"}},
        ),
    ]


def test_console_to_reaches_only_that_dispatcher(ws_env: Callable[..., Env]) -> None:
    env = ws_env()
    alert = env.alert()
    dina, karim = env.console("dina"), env.console("karim")
    env.publish(dispatch.call_hangup_to_console(alert.id, env.users["dina"].sub, "c1"))
    env.publish(dispatch.signal_back(alert.id))
    assert env.recv(dina) == {"type": "call.hangup", "id": alert.id, "call_id": "c1"}
    assert env.recv(dina)["type"] == "signal.back"
    assert env.recv(karim)["type"] == "signal.back"  # the hangup never reached karim


def test_console_ping_without_pong_closes_1001(ws_env: Callable[..., Env]) -> None:
    env = ws_env(ws_ping_interval_s=0.1)
    console = env.console()
    code, frames = env.close_code(console)
    assert code == 1001
    assert [f["type"] for f in frames] == ["ping", "ping", "ping"]


def test_console_frame_over_16_kb_closes_1009(ws_env: Callable[..., Env]) -> None:
    env = ws_env()
    console = env.console()
    console.send_text(json.dumps({"type": "pong", "x": "a" * 16_400}))
    assert env.close_code(console)[0] == 1009


# ------------------------------------------------------------------ R6: signal-lost sweep
def test_sweep_publishes_signal_lost_then_back_once_each(ws_env: Callable[..., Env]) -> None:
    env = ws_env(signal_sweep_interval_s=0.1, gps_min_interval_s=0)
    alert = env.alert()
    console = env.console()
    ws, _ = env.track(alert.id)
    env.redis.delete(f"emergency:pos:{alert.id}")  # = the 15 s expiry
    lost = env.recv_type(console, "signal.lost")
    assert lost == {"type": "signal.lost", "id": alert.id, "last_ts": lost["last_ts"]}
    assert lost["last_ts"].endswith("Z")
    assert env.redis.hget(f"emergency:alert:{alert.id}", "signal_lost") == "1"

    ws.send_json(
        {"type": "gps", "seq": 1, "lat": 30.05, "lng": 31.24, "ts": "2026-12-07T10:01:00Z"}
    )
    assert env.recv_type(console, "position")["id"] == alert.id
    assert env.recv_type(console, "signal.back") == {"type": "signal.back", "id": alert.id}
    assert env.redis.hget(f"emergency:alert:{alert.id}", "signal_lost") == "0"

    time.sleep(0.4)  # several more sweeps: nothing new to publish
    env.publish(dispatch.alert_new(alert))
    assert env.recv(console)["type"] == "alert.new"


async def test_signal_store_flips_once_and_never_touches_final_or_missing_alerts(
    store: Any, realtime: Any, redis: Redis, new_alert: Callable[..., Any]
) -> None:
    signals = RedisSignalStore(realtime)
    alert = new_alert()
    await store.create(alert, "k1", "h1")
    assert await signals.scan() == [SignalState(alert.id, True, False)]
    assert await signals.set_signal(alert.id, True) is True
    assert await signals.set_signal(alert.id, True) is False  # already lost: not published again
    assert await signals.set_signal(alert.id, False) is True

    assert await signals.set_signal("00000000-0000-0000-0000-000000000000", True) is False
    assert not await redis.exists("emergency:alert:00000000-0000-0000-0000-000000000000")

    await redis.hset(f"emergency:alert:{alert.id}", "status", "CLOSED")
    assert await signals.set_signal(alert.id, True) is False


async def test_sweep_once_only_flips_what_changed() -> None:
    class Store:
        def __init__(self) -> None:
            self.sets: list[tuple[str, bool]] = []

        async def scan(self) -> list[SignalState]:
            return [
                SignalState("a", pos_present=False, signal_lost=False),  # lost
                SignalState("b", pos_present=True, signal_lost=True),  # back
                SignalState("c", pos_present=True, signal_lost=False),  # fine
                SignalState("d", pos_present=False, signal_lost=True),  # still lost
            ]

        async def set_signal(self, alert_id: str, lost: bool) -> bool:
            self.sets.append((alert_id, lost))
            return alert_id != "b"  # "b" was flipped by another process first

    fake = Store()
    assert await console_ws.sweep_once(fake) == 1
    assert fake.sets == [("a", True), ("b", False)]


async def test_sweep_survives_redis_errors_and_logs_once_a_minute(
    caplog: pytest.LogCaptureFixture,
) -> None:
    class Down:
        scans = 0

        async def scan(self) -> list[SignalState]:
            Down.scans += 1
            raise RealtimeUnavailable("down")

        async def set_signal(self, alert_id: str, lost: bool) -> bool:
            return False

    class App:
        class state:  # noqa: N801 - mimics FastAPI app.state
            settings = Settings(signal_sweep_interval_s=0.01)
            signal_store = Down()

    caplog.set_level(logging.WARNING, logger="emergency.api.console_ws")
    task = asyncio.create_task(console_ws.signal_sweep(App()))  # type: ignore[arg-type]
    await asyncio.sleep(0.2)
    assert not task.done()  # still looping
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert Down.scans >= 5
    failures = [r for r in caplog.records if r.getMessage() == "signal sweep failed"]
    assert len(failures) == 1


# ------------------------------------------------------------------ dispatch listener
async def test_listener_hands_messages_over_and_reconnects(redis_server: Any, redis: Redis) -> None:
    settings = Settings(redis_host=redis_server.host, redis_port=redis_server.port)
    got: list[DispatchMessage] = []

    async def handler(message: DispatchMessage) -> None:
        got.append(message)

    async def subscribers() -> int:
        counts: Any = await redis.pubsub_numsub("emergency:dispatch")
        return int(counts[0][1])

    async def wait_for(check: Callable[[], Any]) -> None:
        deadline = time.monotonic() + 5.0
        while not await check():
            assert time.monotonic() < deadline
            await asyncio.sleep(0.02)

    task = asyncio.create_task(listen_dispatch(settings, handler))
    try:
        await wait_for(lambda: _gt(subscribers(), 0))
        await redis.publish("emergency:dispatch", "not json")  # dropped, listener keeps going
        await redis.publish("emergency:dispatch", dispatch.signal_back("a1").to_json())
        await wait_for(lambda: _true(len(got) == 1))
        assert got[0].emergency_id == "a1"

        killed: Any = await redis.client_kill_filter(_type="pubsub")  # Redis drops it
        assert killed >= 1
        # messages published while it reconnects are lost (Pub/Sub has no replay): keep
        # publishing until the re-subscribed listener hands one over
        deadline = time.monotonic() + 10
        while not any(m.emergency_id == "a2" for m in got):
            assert time.monotonic() < deadline, "listener did not reconnect"
            await redis.publish("emergency:dispatch", dispatch.signal_back("a2").to_json())
            await asyncio.sleep(0.1)
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task


async def _gt(value: Any, floor: int) -> bool:
    return bool(await value > floor)


async def _true(value: bool) -> bool:
    return value
