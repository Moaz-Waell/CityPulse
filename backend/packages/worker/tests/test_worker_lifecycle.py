"""Worker process: starts, keeps running without Redis, stops cleanly on a stop signal."""

from __future__ import annotations

import base64
import json
import os
import queue
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import IO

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


def test_worker_starts_and_stops_on_signal(tmp_path: Path) -> None:
    for name in ("identity_svc", "civic_svc", "emergency_archive"):
        (tmp_path / f"{name}_password").write_text("test")
    for name in ("aes_key", "hmac_key"):  # identity module: kyc.verify vault (P2-02)
        (tmp_path / name).write_text(base64.b64encode(os.urandom(32)).decode())
    (tmp_path / "minio_root_user").write_text("test-user")
    (tmp_path / "minio_root_password").write_text("test-password-123")
    env = {
        **os.environ,
        "PYTHONUNBUFFERED": "1",
        "LOG_LEVEL": "INFO",
        "SECRETS_DIR": str(tmp_path),
        "REDIS_HOST": "127.0.0.1",  # nothing listens on port 1: the worker must survive that
        "REDIS_PORT": "1",
    }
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
        # civic.intake (P3-02) + identity: kyc.verify (P2-02) + notify.outbound (P2-03)
        # + emergency.archive (P4-03)
        assert record["consumers"] == 4
        # + the civic timers (P5-02)
        assert record["timers"] == [
            "dlq-trim",
            "civic.auto_close",
            "civic.refresh_views",
            "emergency.purge_phone",
        ]

        time.sleep(0.5)
        assert proc.poll() is None, "worker must keep running until signalled"

        _send_stop(proc)
        _wait_for(lines, "worker stopped", STOP_TIMEOUT_S)
        assert proc.wait(timeout=STOP_TIMEOUT_S) == 0
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
