"""Worker skeleton: starts, idles, stops cleanly on a stop signal (task R5 / R8)."""

from __future__ import annotations

import json
import os
import queue
import signal
import subprocess
import sys
import threading
import time
from typing import IO

from worker import healthcheck

START_TIMEOUT_S = 20.0
STOP_TIMEOUT_S = 10.0


def _reader(stream: IO[str], lines: queue.Queue[str]) -> None:
    for line in stream:
        lines.put(line)


def _wait_for(lines: queue.Queue[str], needle: str, timeout: float) -> list[str]:
    seen: list[str] = []
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            line = lines.get(timeout=0.2)
        except queue.Empty:
            continue
        seen.append(line)
        if needle in line:
            return seen
    raise AssertionError(f"{needle!r} not logged within {timeout}s; got: {seen}")


def _send_stop(proc: subprocess.Popen[str]) -> None:
    if sys.platform == "win32":
        # Windows has no deliverable SIGTERM; CTRL_BREAK reaches the worker as SIGBREAK.
        proc.send_signal(signal.CTRL_BREAK_EVENT)
    else:
        proc.send_signal(signal.SIGTERM)


def test_worker_starts_and_stops_on_signal() -> None:
    env = {**os.environ, "PYTHONUNBUFFERED": "1", "LOG_LEVEL": "INFO"}
    creationflags = 0
    if sys.platform == "win32":  # own process group, so CTRL_BREAK reaches only the worker
        creationflags = subprocess.CREATE_NEW_PROCESS_GROUP
    proc = subprocess.Popen(
        [sys.executable, "-m", "worker.main"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        env=env,
        creationflags=creationflags,
    )
    lines: queue.Queue[str] = queue.Queue()
    assert proc.stdout is not None
    threading.Thread(target=_reader, args=(proc.stdout, lines), daemon=True).start()
    try:
        started = _wait_for(lines, "worker started", START_TIMEOUT_S)
        record = json.loads(started[-1])
        assert record["service"] == "worker"
        assert record["modules"] == ["civic", "identity", "emergency"]

        time.sleep(0.5)
        assert proc.poll() is None, "worker must keep running until signalled"

        _send_stop(proc)
        _wait_for(lines, "worker stopped", STOP_TIMEOUT_S)
        assert proc.wait(timeout=STOP_TIMEOUT_S) == 0
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()


def test_healthcheck_exits_zero() -> None:
    assert healthcheck.main() == 0
    result = subprocess.run([sys.executable, "-m", "worker.healthcheck"], check=False, timeout=30)
    assert result.returncode == 0
