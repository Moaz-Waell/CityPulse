"""Known bug found by the P6-05 F3 run (``docs/m3/qa/resilience``): an SOS stored while the
``emergency:dispatch`` subscriber reconnects to Redis never reaches an open console.

Pub/Sub has no replay, and ``listen_dispatch`` relies on "consoles re-read ``GET /active`` on
reconnect". The console socket stays open during the gap, so the console never reconnects.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

import pytest
from starlette.websockets import WebSocketDisconnect

from emergency.adapters.realtime import pubsub


# ``raises=TimeoutError``: only "no frame and no close" is the known bug. A broken set-up raises
# AssertionError and fails the test. Strict: the fix turns this red until the marker is removed.
@pytest.mark.xfail(
    strict=True,
    raises=TimeoutError,
    reason="P4-02: an SOS sent while the dispatch subscriber reconnects is never shown live "
    "(P6-05 report §6)",
)
def test_sos_during_a_subscriber_gap_still_reaches_the_console(
    ws_env: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.setattr(pubsub, "BACKOFF_START_S", 2.0)  # a gap a slow machine cannot miss
    env = ws_env()

    def subscribers() -> int:
        return int(env.redis.pubsub_numsub("emergency:dispatch")[0][1])

    env.subscribed()
    console = env.console("dina")

    assert env.redis.client_kill_filter(_type="pubsub") >= 1  # what a Redis restart does to it
    deadline = time.monotonic() + 1.5
    # The count alone can flicker while the dead connection is torn down: the back-off starts once
    # the listener has logged the loss.
    while "dispatch subscriber lost redis" not in caplog.text or subscribers():
        assert time.monotonic() < deadline, "the subscriber was not dropped"
        time.sleep(0.01)
    alert = env.alert()  # stored, so the citizen has a 201
    assert subscribers() == 0, "not sent inside the gap"
    env.subscribed(timeout=10)

    # Either fix is fine: the alert is delivered, or the socket closes and the console re-reads.
    try:
        frame = env.recv_type(console, "alert.new")
    except WebSocketDisconnect:
        return
    assert frame["alert"]["id"] == alert.id
