"""Hub and socket-loop units with a fake WebSocket (P4-02 R4, R7).

Queue bound + 1013, close marker after the frame, ``delivered`` only after the send,
``console_to`` targeting, cancellation."""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field
from typing import Any

import anyio
import pytest

from emergency.api.ws_hub import CONSOLE, TRACK, WsHub, serve
from emergency.domain import dispatch
from emergency.domain.dispatch import DispatchMessage, Frame
from emergency.domain.frames import parse_track

ALERT = "5743a1c2-7f3e-4c55-9f0a-1b2c3d4e5f60"


@dataclass
class FakeWs:
    """Records sent frames and the close code; ``gate`` (when set) blocks every send."""

    sent: list[dict[str, Any]] = field(default_factory=list)
    closed: int | None = None
    gate: asyncio.Event | None = None
    inbox: asyncio.Queue[dict[str, Any]] = field(default_factory=asyncio.Queue)

    async def send_text(self, text: str) -> None:
        if self.gate is not None:
            await self.gate.wait()
        self.sent.append(json.loads(text))

    async def close(self, code: int = 1000) -> None:
        self.closed = code

    async def receive(self) -> dict[str, Any]:
        return await self.inbox.get()


@dataclass
class Signalling:
    delivered_calls: list[tuple[str, str]] = field(default_factory=list)

    async def console_frame(self, alert_id: str, user_id: str, frame: Frame) -> None: ...

    async def citizen_frame(self, alert_id: str, user_id: str, frame: Frame) -> None: ...

    async def delivered(self, alert_id: str, call_id: str) -> None:
        self.delivered_calls.append((alert_id, call_id))


def make_hub(max_queue: int = 100) -> tuple[WsHub, Signalling]:
    signalling = Signalling()
    return WsHub(lambda: signalling, max_queue=max_queue), signalling


async def settle() -> None:
    for _ in range(20):
        await asyncio.sleep(0)


async def test_console_to_targets_one_dispatcher_and_none_targets_all() -> None:
    hub, _ = make_hub()
    dina, dina2, karim = FakeWs(), FakeWs(), FakeWs()
    conns = [
        hub.connection(dina, channel=CONSOLE, user_id="dina"),  # type: ignore[arg-type]
        hub.connection(dina2, channel=CONSOLE, user_id="dina"),  # type: ignore[arg-type]
        hub.connection(karim, channel=CONSOLE, user_id="karim"),  # type: ignore[arg-type]
    ]
    for conn in conns:
        hub.add(conn)
    writers = [asyncio.create_task(c.run_writer()) for c in conns]
    await hub.deliver(dispatch.call_hangup_to_console(ALERT, "dina", "call-1"))
    await hub.deliver(dispatch.signal_back(ALERT))
    await settle()
    assert [f["type"] for f in dina.sent] == ["call.hangup", "signal.back"]
    assert [f["type"] for f in dina2.sent] == ["call.hangup", "signal.back"]  # both of her tabs
    assert [f["type"] for f in karim.sent] == ["signal.back"]
    for task in writers:
        task.cancel()


async def test_close_citizen_sends_the_frame_then_closes() -> None:
    hub, _ = make_hub()
    ws = FakeWs()
    conn = hub.connection(ws, channel=TRACK, user_id="sara", alert_id=ALERT)  # type: ignore[arg-type]
    hub.add(conn)
    writer = asyncio.create_task(conn.run_writer())
    message = DispatchMessage(
        ALERT, citizen={"type": "status", "status": "CLOSED", "at": "x"}, close_citizen=4000
    )
    await hub.deliver(message)
    assert ws.closed is None  # deliver() itself never closes
    await asyncio.wait_for(writer, 1)
    assert ws.sent == [{"type": "status", "status": "CLOSED", "at": "x"}]
    assert ws.closed == 4000


async def test_delivered_is_called_only_after_call_incoming_was_sent() -> None:
    hub, signalling = make_hub()
    ws = FakeWs(gate=asyncio.Event())
    conn = hub.connection(ws, channel=TRACK, user_id="sara", alert_id=ALERT)  # type: ignore[arg-type]
    hub.add(conn)
    writer = asyncio.create_task(conn.run_writer())
    await hub.deliver(dispatch.call_incoming(ALERT, "call-1", []))
    await settle()
    assert signalling.delivered_calls == []  # queued, not sent yet
    assert ws.gate is not None
    ws.gate.set()
    await settle()
    assert signalling.delivered_calls == [(ALERT, "call-1")]
    # a second socket of the same alert sending the same call does not report it twice
    other = hub.connection(FakeWs(), channel=TRACK, user_id="sara", alert_id=ALERT)  # type: ignore[arg-type]
    hub.add(other)
    other_writer = asyncio.create_task(other.run_writer())
    await hub.deliver(dispatch.call_incoming(ALERT, "call-1", []))
    await settle()
    assert signalling.delivered_calls == [(ALERT, "call-1")]
    writer.cancel()
    other_writer.cancel()


@pytest.mark.parametrize("channel", [CONSOLE, TRACK])
async def test_a_full_queue_closes_the_socket_1013(channel: str) -> None:
    hub, _ = make_hub(max_queue=100)
    slow = FakeWs(gate=asyncio.Event())
    fast = FakeWs()
    alert = ALERT if channel == TRACK else None
    conn = hub.connection(slow, channel=channel, user_id="u1", alert_id=alert)  # type: ignore[arg-type]
    healthy = hub.connection(fast, channel=CONSOLE, user_id="u2")  # type: ignore[arg-type]
    hub.add(conn)
    hub.add(healthy)
    writers = [asyncio.create_task(c.run_writer()) for c in (conn, healthy)]
    await settle()
    frame: Frame = {"type": "status", "status": "ACKNOWLEDGED", "at": "x"}
    # one message per loop turn, like the listener; the slow writer holds frame 0 in send_text,
    # its queue takes 100 more, the 102nd overflows
    for i in range(102):
        if channel == TRACK:
            await hub.deliver(DispatchMessage(ALERT, citizen={**frame, "n": i}))
        else:
            await hub.deliver(DispatchMessage(ALERT, console={**frame, "n": i}))
        await asyncio.sleep(0)
    assert conn.closing == 1013
    assert slow.gate is not None
    slow.gate.set()
    await asyncio.wait_for(writers[0], 1)
    assert slow.closed == 1013
    assert len(slow.sent) == 1  # only the in-flight frame: the queue was dropped, not flushed
    if channel == CONSOLE:
        assert len(fast.sent) == 102  # the slow console never slowed the others
    writers[1].cancel()


async def test_serve_propagates_cancellation_and_stops_its_tasks() -> None:
    """Server shutdown cancels the handler: the cancel must not be swallowed (anyio scope)."""
    hub, _ = make_hub()
    ws = FakeWs()
    conn = hub.connection(ws, channel=TRACK, user_id="sara", alert_id=ALERT)  # type: ignore[arg-type]

    async def on_frame(frame: Any) -> None: ...

    finished = False
    task = asyncio.current_task()
    assert task is not None
    with anyio.CancelScope() as scope:
        asyncio.get_running_loop().call_later(0.05, scope.cancel)
        await serve(conn, parse_track, on_frame, ping_interval_s=10, max_frame_bytes=16_384)
        finished = True
    assert not finished
    assert scope.cancelled_caught
    assert task.cancelling() == 0
