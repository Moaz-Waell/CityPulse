"""QA 5.1 console listener (P7-01 R3): two dispatchers watch ``/ws/emergency/console``.

    uv run --project backend python tests/load/qa51_console.py --out FILE --stop-file FILE

Opens the console channel for Dina and Karim through the gateway and writes one JSON line per event:

* ``ready``  both consoles are open: k6 may start;
* ``alert``  an ``alert.new`` arrived: ``console``, ``emergency_id``, ``recv_ms`` (epoch ms);
* ``open`` / ``close``  every connection after the first and every lost one (``code``);
* ``end``    the listener stopped normally, with the number of reconnects per console.

It stops when ``--stop-file`` appears (a signal does not reach a native process from Git Bash).
Frames are never written: only the alert id and the time.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from tests.e2e.client import Socket, StackClient, StackError
from websockets.exceptions import WebSocketException
from websockets.sync.client import connect

CONSOLES = ("dina", "karim")
STABLE_S = 5.0  # the back-off resets only after a socket stayed open this long
MAX_BACKOFF_S = 30.0


class ConsoleSocket(Socket):
    """The client rule of CLAUDE.md §5: 0.5 s → 1 s → … → 30 s, reset after about 5 s open."""

    def _run(self) -> None:
        delay = 0.5
        while not self._stopping.is_set():
            code: int | None = None
            opened: float | None = None
            try:
                with connect(self._url, open_timeout=5, close_timeout=2) as ws:
                    self._ws = ws
                    ws.send(json.dumps({"type": "auth", "token": self._token()}))
                    opened = time.perf_counter()
                    self._mark(opened=True)
                    self._read(ws)
                    code = ws.close_code
            except OSError, TimeoutError, WebSocketException, StackError:
                pass  # no connection: the code stays None
            self._mark(opened=False, code=code)
            if code == 4403:  # wrong role: reconnecting cannot help
                return
            if opened is not None and time.perf_counter() - opened >= STABLE_S:
                delay = 0.5
            if self._stopping.wait(delay):
                return
            delay = min(delay * 2, MAX_BACKOFF_S)


class ConsoleClient(StackClient):
    @contextlib.contextmanager
    def _socket(self, who: str, path: str, reconnect: bool) -> Iterator[Socket]:
        url = self.base_url.replace("http", "ws", 1) + path
        socket = ConsoleSocket(url, lambda: self.token(who), reconnect=reconnect)
        try:
            socket.start()
            yield socket
        finally:
            socket.stop()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--stop-file", type=Path, required=True)
    parser.add_argument("--max-seconds", type=float, default=1800)
    args = parser.parse_args()

    stack = ConsoleClient()
    deadline = time.monotonic() + args.max_seconds
    with args.out.open("w", encoding="utf-8", newline="\n") as out:

        def write(event: str, **values: Any) -> None:
            out.write(json.dumps({"event": event, **values}) + "\n")
            out.flush()

        for who in CONSOLES:
            stack.token(who)
        with (
            stack.console("dina", reconnect=True) as dina,
            stack.console("karim", reconnect=True) as karim,
        ):
            sockets = dict(zip(CONSOLES, (dina, karim), strict=True))
            frames = dict.fromkeys(CONSOLES, 0)
            opens = dict.fromkeys(CONSOLES, 1)
            closes = dict.fromkeys(CONSOLES, 0)
            write("ready", at_ms=round(time.time() * 1000, 1))

            def drain() -> None:
                # Frames carry perf_counter times; read the offset to the wall clock each time, so
                # a clock correction during the run is followed.
                offset = time.time() - time.perf_counter()
                for who, socket in sockets.items():
                    for frame in socket.frames[frames[who] :]:
                        frames[who] += 1
                        if frame.type == "alert.new":
                            write(
                                "alert",
                                console=who,
                                emergency_id=frame.data["alert"]["id"],
                                recv_ms=round((frame.at + offset) * 1000, 1),
                            )
                    for at, code in socket.closes[closes[who] :]:
                        closes[who] += 1
                        write("close", console=who, at_ms=round((at + offset) * 1000), code=code)
                    for at in socket.opens[opens[who] :]:
                        opens[who] += 1
                        write("open", console=who, at_ms=round((at + offset) * 1000))

            while not args.stop_file.exists() and time.monotonic() < deadline:
                drain()
                time.sleep(0.05)
            drain()
            write("end", reconnects={who: opens[who] - 1 for who in CONSOLES})
    stack.close()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except StackError as exc:  # safe to print: method, path, status, code
        print(f"qa51_console: {exc}", file=sys.stderr)
        sys.exit(1)
