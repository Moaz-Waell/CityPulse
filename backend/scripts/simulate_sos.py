"""SOS simulator (P4-02 R9): a seeded citizen raises an SOS and walks while streaming GPS.

Usage (from ``backend/``, with the stack up)::

    uv run python scripts/simulate_sos.py --citizen sara --branch AMBULANCE \\
        --sub-type HEART_BREATHING --points 40 --pause-after 10 --pause-s 20 \\
        [--gateway http://localhost:8080] [--answer-calls] [--linger 10] [--cancel]

1. Logs in through the gateway as the seeded citizen (phone from ``infra/seed/seed_manifest.json``,
   password ``SEED_USER_PASSWORD``, else the documented local default).
2. ``POST /api/emergency/sos`` (new ``Idempotency-Key``; a ``200`` re-attaches to the citizen's
   active alert).
3. Opens ``/ws/emergency/{id}/track``, authenticates with the first frame, waits for ``ready``.
4. Walks a straight line north from Tahrir Square, about 5 m per point, one point every 3 s.
   After ``--pause-after`` points it stops sending for ``--pause-s`` seconds (the server's
   ``emergency:pos`` key expires after 15 s → consoles get ``signal.lost``), buffering the points
   it keeps generating; then it sends them as one ``gps_batch`` and continues live.
   Total stored points = ``--points``, so ``LLEN emergency:trail:<id>`` = points + 1 (intake).
   ``seq`` starts after ``ready.last_seq`` (a re-attach continues the trail like the app).
5. Prints every frame it receives (type plus ``status``/``seq``/``call_id`` — never coordinates,
   SDP, tokens or phone numbers), answers ``ping`` with ``pong``, and stops on close ``4000``.
   With ``--answer-calls`` it answers ``call.incoming`` with ``call.reject``.
6. After the last point it waits ``--linger`` seconds (``-1`` = until the server closes it);
   ``--cancel`` cancels the alert at the end (citizen ``POST /cancel``).

Each sent point is printed with its wall-clock time in ms (``sent gps seq=N t=…``) so a console
client on the same laptop can measure send → receive latency (P4-02 AC4).

A dev tool only: never imported by the services. Uses ``httpx`` and ``websockets`` (both already in
``uv.lock``).
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import math
import os
import sys
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import ConnectionClosed

REPO_ROOT = Path(__file__).resolve().parents[2]
MANIFEST = REPO_ROOT / "infra" / "seed" / "seed_manifest.json"
LOCAL_DEFAULT_PASSWORD = "CityPulse-dev-2026"  # noqa: S105 - documented local-only seed default
CITIZENS = ("sara", "nour", "ali")
TAHRIR = (30.0444, 31.2357)
STEP_M = 5.0
EARTH_RADIUS_M = 6_371_008.8
INTERVAL_S = 3.0
BATCH_MAX = 50
CLOSE_ALERT_FINAL = 4000


def stamp() -> str:
    return datetime.now(UTC).strftime("%H:%M:%S.%f")[:-3]


def say(text: str) -> None:
    print(f"[{stamp()}] {text}", flush=True)


def iso_now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def citizen_phone(name: str) -> str:
    """The seeded citizen's phone (kept in memory only, never printed)."""
    users = json.loads(MANIFEST.read_text(encoding="utf-8"))["users"]
    wanted = f"{name.capitalize()} Citizen"
    for user in users:
        if user["full_name"] == wanted and user["role"] == "CITIZEN":
            return str(user["phone_number"])
    raise SystemExit(f"no seeded citizen named {name!r} in {MANIFEST.name}")


def point(seq: int) -> dict[str, Any]:
    """``seq`` times 5 m north of Tahrir (geodesic step along a meridian)."""
    lat = TAHRIR[0] + math.degrees(seq * STEP_M / EARTH_RADIUS_M)
    return {
        "type": "gps",
        "seq": seq,
        "lat": round(lat, 7),
        "lng": TAHRIR[1],
        "acc": 6,
        "spd": round(STEP_M / INTERVAL_S, 2),
        "hdg": 0,
        "ts": iso_now(),
    }


def describe(frame: dict[str, Any]) -> str:
    """Frame type plus non-sensitive fields only."""
    kind = str(frame.get("type"))
    extras = [f"{k}={frame[k]}" for k in ("status", "seq", "last_seq", "call_id") if k in frame]
    return " ".join([kind, *extras])


class Simulator:
    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.gateway = args.gateway.rstrip("/")
        self.closed_code: int | None = None
        self.done = asyncio.Event()
        self.ready = asyncio.Event()
        self.first_seq = 1  # ready.last_seq + 1, so a re-attach continues the trail

    # ------------------------------------------------------------------ REST
    async def login(self, http: httpx.AsyncClient) -> str:
        password = os.environ.get("SEED_USER_PASSWORD") or LOCAL_DEFAULT_PASSWORD
        response = await http.post(
            "/api/identity/auth/login",
            json={"phone_number": citizen_phone(self.args.citizen), "password": password},
        )
        if response.status_code != 200:
            raise SystemExit(f"login failed: HTTP {response.status_code}")
        say(f"logged in as {self.args.citizen}")
        return str(response.json()["access_token"])

    async def sos(self, http: httpx.AsyncClient, token: str) -> tuple[str, str]:
        sub_type = None if self.args.branch == "UNCLASSIFIED" else self.args.sub_type
        body = {
            "branch": self.args.branch,
            "sub_type": sub_type,
            "location": {"lat": TAHRIR[0], "lng": TAHRIR[1], "accuracy_m": 8},
            "client_time": iso_now(),
        }
        headers = {"Authorization": f"Bearer {token}", "Idempotency-Key": str(uuid.uuid4())}
        response = await http.post("/api/emergency/sos", json=body, headers=headers)
        if response.status_code not in (200, 201):
            problem = response.json() if response.content else {}
            raise SystemExit(f"SOS failed: HTTP {response.status_code} {problem.get('code')}")
        data = response.json()
        kind = "created" if response.status_code == 201 else "re-attached (already active)"
        say(f"SOS {kind}: id={data['emergency_id']} status={data['status']}")
        return str(data["emergency_id"]), str(data["track_url"])

    async def cancel(self, http: httpx.AsyncClient, token: str, alert_id: str) -> None:
        response = await http.post(
            f"/api/emergency/{alert_id}/cancel",
            json={"reason": "simulator finished"},
            headers={"Authorization": f"Bearer {token}"},
        )
        say(f"cancel → HTTP {response.status_code}")

    # ------------------------------------------------------------------ WebSocket
    async def reader(self, ws: ClientConnection) -> None:
        try:
            async for raw in ws:
                try:
                    frame = json.loads(raw)
                except ValueError:
                    say("recv (not JSON)")
                    continue
                say(f"recv {describe(frame)}")
                if frame.get("type") == "ready":
                    self.first_seq = int(frame.get("last_seq") or 0) + 1
                    self.ready.set()
                elif frame.get("type") == "ping":
                    await ws.send(json.dumps({"type": "pong"}))
                elif frame.get("type") == "call.incoming" and self.args.answer_calls:
                    await ws.send(json.dumps({"type": "call.reject", "call_id": frame["call_id"]}))
                    say(f"sent call.reject call_id={frame['call_id']}")
        except ConnectionClosed:
            pass
        finally:
            self.closed_code = ws.close_code
            say(f"socket closed code={ws.close_code}")
            self.done.set()

    async def send(self, ws: ClientConnection, frame: dict[str, Any]) -> bool:
        if self.done.is_set():
            return False
        try:
            await ws.send(json.dumps(frame))
        except ConnectionClosed:
            return False
        return True

    async def walk(self, ws: ClientConnection) -> None:
        args = self.args
        buffered: list[dict[str, Any]] = []
        pause_until: float | None = None
        first = self.first_seq
        for seq in range(first, first + args.points):
            if self.done.is_set():
                return
            p = point(seq)
            if pause_until is None and args.pause_after and seq == first + args.pause_after:
                pause_until = time.monotonic() + args.pause_s
                say(f"pausing {args.pause_s:g} s (buffering points)")
            if pause_until is not None and time.monotonic() < pause_until:
                buffered.append(p)
                say(f"buffered gps seq={seq}")
            else:
                if buffered:
                    for start in range(0, len(buffered), BATCH_MAX):
                        chunk = buffered[start : start + BATCH_MAX]
                        batch = {"type": "gps_batch", "points": chunk}
                        if not await self.send(ws, batch):
                            return
                        seqs = f"{chunk[0]['seq']}..{chunk[-1]['seq']}"
                        say(f"sent gps_batch seq={seqs} t={int(time.time() * 1000)}")
                    buffered.clear()
                    pause_until = None
                    await asyncio.sleep(INTERVAL_S)  # keep ≥ 2 s before the next live gps
                    p = point(seq)
                if not await self.send(ws, p):
                    return
                say(f"sent gps seq={seq} t={int(time.time() * 1000)}")
            if seq < first + args.points - 1:
                await asyncio.sleep(INTERVAL_S)
        if buffered and not self.done.is_set():  # the walk ended inside the pause
            await self.send(ws, {"type": "gps_batch", "points": buffered[:BATCH_MAX]})
            say(f"sent gps_batch seq={buffered[0]['seq']}..{buffered[-1]['seq']}")

    async def run(self) -> int:
        async with httpx.AsyncClient(base_url=self.gateway, timeout=10) as http:
            token = await self.login(http)
            alert_id, track_url = await self.sos(http, token)
            ws_url = self.gateway.replace("http", "ws", 1) + track_url
            async with connect(ws_url, max_size=2**20) as ws:
                await ws.send(json.dumps({"type": "auth", "token": token}))
                reader = asyncio.create_task(self.reader(ws))
                waiters = {
                    asyncio.create_task(self.ready.wait()),
                    asyncio.create_task(self.done.wait()),
                }
                await asyncio.wait(waiters, timeout=10, return_when=asyncio.FIRST_COMPLETED)
                for waiter in waiters:
                    waiter.cancel()
                if self.ready.is_set():
                    await self.walk(ws)
                elif not self.done.is_set():
                    say("no ready frame within 10 s")
                if not self.done.is_set():
                    linger = None if self.args.linger < 0 else self.args.linger
                    say(
                        "walk finished; waiting "
                        + ("for close" if linger is None else f"{linger:g} s")
                    )
                    with contextlib.suppress(TimeoutError):
                        await asyncio.wait_for(self.done.wait(), linger)
                if not self.done.is_set():
                    await ws.close()
                await reader
            if self.args.cancel and self.closed_code != CLOSE_ALERT_FINAL:
                await self.cancel(http, token, alert_id)
        say(f"done: alert {alert_id}, close code {self.closed_code}")
        return 0


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="CityPulse SOS + live tracking simulator")
    parser.add_argument("--citizen", choices=CITIZENS, default="sara")
    parser.add_argument(
        "--branch", choices=("POLICE", "AMBULANCE", "FIRE", "UNCLASSIFIED"), default="AMBULANCE"
    )
    parser.add_argument("--sub-type", default="HEART_BREATHING")
    parser.add_argument("--points", type=int, default=40)
    parser.add_argument("--pause-after", type=int, default=10, help="0 = no pause")
    parser.add_argument("--pause-s", type=float, default=20.0)
    parser.add_argument("--gateway", default="http://localhost:8080")
    parser.add_argument("--answer-calls", action="store_true", help="reject call.incoming")
    parser.add_argument("--linger", type=float, default=10.0, help="-1 = wait for close")
    parser.add_argument("--cancel", action="store_true", help="cancel the alert at the end")
    args = parser.parse_args(argv)
    if args.points < 1:
        parser.error("--points must be at least 1")
    return args


def main(argv: list[str] | None = None) -> int:
    try:
        return asyncio.run(Simulator(parse_args(argv)).run())
    except KeyboardInterrupt:
        return 130
    except (httpx.HTTPError, OSError) as exc:
        print(f"simulator error: {type(exc).__name__}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
