"""Black-box client for the running stack: the gateway and the storage endpoint, nothing else.

Used by ``tests/e2e`` and by ``tests/resilience/checks.py`` (P6-05). Rules it enforces
(CLAUDE.md §1 rule 5, P6-05 R1):

* seeded accounts only (:data:`ACCOUNTS`), phone numbers read from the seed manifest into memory;
* errors name method, path, status, problem ``code`` and ``trace_id`` — never a token, a phone
  number, a request body or a presigned URL;
* one login per account, then ``/auth/refresh`` (the gateway allows 10 logins a minute per IP);
* a report goes to a random Downtown point at least 40 m from every other point of this run and
  with no open ticket of its category within 30 m, so the dedup never merges it by accident.
"""

from __future__ import annotations

import contextlib
import json
import logging
import math
import os
import secrets
import threading
import time
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol
from uuid import uuid4

import httpx
from websockets.exceptions import ConnectionClosed, WebSocketException
from websockets.sync.client import connect

REPO = Path(__file__).resolve().parents[3]
MANIFEST = REPO / "infra" / "seed" / "seed_manifest.json"
PHOTO = REPO / "tests" / "load" / "fixtures" / "report.jpg"

DEFAULT_BASE_URL = "http://localhost:8080"
DEFAULT_STORAGE_URL = "http://localhost:9000"
LOCAL_SEED_PASSWORD = "CityPulse-dev-2026"  # the documented default in compose.yaml

IDENTITY = "/api/identity"
CIVIC = "/api/civic"
EMERGENCY = "/api/emergency"

ROADS_CATEGORY = 1
ROADS_CREW = 1
PARKS_CREW = 5

#: The only accounts these suites may use (seed manifest ids; never a phone number here).
ACCOUNTS: Mapping[str, str] = {
    "mona": "7c1a0000-0000-4000-8000-000000000001",
    "dina": "7c1a0000-0000-4000-8000-000000000002",
    "karim": "7c1a0000-0000-4000-8000-000000000003",
    "omar": "7c1a0000-0000-4000-8000-000000000004",
    "sara": "7c1a0000-0000-4000-8000-000000000009",
    "ali": "7c1a0000-0000-4000-8000-000000000010",
    "nour": "7c1a0000-0000-4000-8000-000000000011",
}

FINAL_RECEIPTS = frozenset({"ACCEPTED", "MERGED", "FAILED"})
MIN_SEPARATION_M = 40.0
_TOKEN_MARGIN_S = 120.0
_RANDOM = secrets.SystemRandom()

for _name in ("httpx", "httpcore", "websockets"):  # their INFO/DEBUG lines carry full URLs
    logging.getLogger(_name).setLevel(logging.WARNING)


class StackError(AssertionError):
    """An unexpected answer. The text is safe to print and to commit."""


class Record(Protocol):
    """Fixture ``record(flow, **measured)``: one result line per test."""

    def __call__(self, flow: str, **measured: Any) -> None: ...


# ---------------------------------------------------------------- small helpers
def iso_z(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def poll(check: Callable[[], bool], *, timeout_s: float, every_s: float) -> bool:
    """``check`` until it is true or ``timeout_s`` is over."""
    deadline = time.perf_counter() + timeout_s
    while True:
        if check():
            return True
        if time.perf_counter() + every_s > deadline:
            return False
        time.sleep(every_s)


@dataclass(frozen=True, slots=True)
class Point:
    lat: float
    lng: float

    def json(self) -> dict[str, float]:
        return {"lat": self.lat, "lng": self.lng}


def _radii(lat: float) -> tuple[float, float]:
    """WGS 84 meridional and prime-vertical radii (m): PostGIS ``geography`` is geodesic, and a
    flat "metres / 111 000" step would be off by up to 0.5 %."""
    a, e2 = 6_378_137.0, 6.694_379_990_14e-3
    w = 1 - e2 * math.sin(math.radians(lat)) ** 2
    return a * (1 - e2) / w**1.5, a / math.sqrt(w)


def north_of(origin: Point, metres: float) -> Point:
    return Point(origin.lat + math.degrees(metres / _radii(origin.lat)[0]), origin.lng)


def distance_m(a: Point, b: Point) -> float:
    lat = (a.lat + b.lat) / 2
    meridional, vertical = _radii(lat)
    dy = math.radians(b.lat - a.lat) * meridional
    dx = math.radians(b.lng - a.lng) * vertical * math.cos(math.radians(lat))
    return math.hypot(dx, dy)


def _downtown() -> tuple[float, float, float, float]:
    """The Downtown bbox, shrunk by about 100 m so an offset point stays inside the zone."""
    zones = json.loads(MANIFEST.read_text(encoding="utf-8"))["zones"]
    box = next(z["bbox"] for z in zones if z["name"] == "Downtown")
    m = 0.001
    return box["min_lat"] + m, box["max_lat"] - m, box["min_lng"] + m, box["max_lng"] - m


# ---------------------------------------------------------------- results
@dataclass(frozen=True)
class Reply:
    status: int
    body: Any = field(repr=False)
    ms: float
    retry_after: str | None = None

    @property
    def code(self) -> str | None:
        return self.body.get("code") if isinstance(self.body, dict) else None


@dataclass(frozen=True)
class Report:
    ticket_id: str
    point: Point
    receipt: dict[str, Any]
    intake_ms: float
    settle_s: float


@dataclass(frozen=True)
class Sos:
    reply: Reply
    sent_at: float  # perf_counter just before the POST


@dataclass
class _Session:
    access: str = field(repr=False)
    refresh: str = field(repr=False)
    expires_at: float


class StackClient:
    def __init__(self, base_url: str | None = None, storage_url: str | None = None) -> None:
        env = os.environ
        self.base_url = (base_url or env.get("CP_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
        storage = storage_url or env.get("CP_STORAGE_URL") or DEFAULT_STORAGE_URL
        self.storage_url = storage.rstrip("/")
        timeout = httpx.Timeout(15.0, connect=5.0)
        self._http = httpx.Client(base_url=self.base_url, timeout=timeout)
        self._storage = httpx.Client(timeout=timeout)
        self._sessions: dict[str, _Session] = {}
        self._session_lock = threading.Lock()
        self._points: list[Point] = []

    def close(self) -> None:
        self._http.close()
        self._storage.close()

    # ------------------------------------------------------------ readiness and sessions
    def wait_ready(self, timeout_s: float = 180) -> None:
        """Until the gateway answers for all three services (``make reset`` returns earlier)."""

        def up() -> bool:
            try:
                return all(
                    self._http.get(f"{prefix}/openapi.json").status_code == 200
                    for prefix in (IDENTITY, CIVIC, EMERGENCY)
                )
            except httpx.TransportError:
                return False

        if not poll(up, timeout_s=timeout_s, every_s=2):
            raise StackError(f"the stack is not ready after {timeout_s:g} s (docker compose ps)")

    def token(self, who: str) -> str:
        """A valid access token: login once, then rotate. Never print the return value."""
        with self._session_lock:
            session = self._sessions.get(who)
            if session is None:
                session = self._login(who)
            elif time.monotonic() > session.expires_at - _TOKEN_MARGIN_S:
                reply = self._send(
                    "POST", f"{IDENTITY}/auth/refresh", json={"refresh_token": session.refresh}
                )
                session = self._session(reply, f"{IDENTITY}/auth/refresh")
            self._sessions[who] = session
            return session.access

    def renew(self, who: str) -> None:
        """A token good for its full lifetime, e.g. before a fault that stops logins."""
        self.token(who)
        with self._session_lock:
            self._sessions[who].expires_at = 0.0
        self.token(who)

    def _login(self, who: str) -> _Session:
        users = json.loads(MANIFEST.read_text(encoding="utf-8"))["users"]
        phone = next(u["phone_number"] for u in users if u["id"] == ACCOUNTS[who])
        password = os.environ.get("SEED_USER_PASSWORD") or LOCAL_SEED_PASSWORD
        path = f"{IDENTITY}/auth/login"
        for _ in range(4):
            reply = self._send("POST", path, json={"phone_number": phone, "password": password})
            if reply.status != 429:
                break
            time.sleep(float(reply.retry_after or 7))
        return self._session(reply, path)

    @staticmethod
    def _session(reply: Reply, path: str) -> _Session:
        if reply.status != 200:
            raise StackError(f"POST {path} -> {reply.status} {reply.code}")
        body = reply.body
        lifetime = float(body.get("expires_in", 900))
        return _Session(body["access_token"], body["refresh_token"], time.monotonic() + lifetime)

    # ------------------------------------------------------------ HTTP
    def _send(self, method: str, path: str, **kwargs: Any) -> Reply:
        started = time.perf_counter()
        try:
            response = self._http.request(method, path, **kwargs)
        except httpx.TransportError as exc:
            raise StackError(f"{method} {path} -> {type(exc).__name__}") from None
        ms = round((time.perf_counter() - started) * 1000, 1)
        body: Any = None
        if response.content:
            with contextlib.suppress(ValueError):
                body = response.json()
        return Reply(response.status_code, body, ms, response.headers.get("Retry-After"))

    def call(
        self,
        who: str,
        method: str,
        path: str,
        *,
        json: Any = None,
        params: Mapping[str, Any] | None = None,
        headers: Mapping[str, str] | None = None,
        ok: tuple[int, ...] | None = (200,),
    ) -> Reply:
        """One request as ``who``. A status outside ``ok`` raises (``ok=None``: never)."""
        sent = {**(headers or {}), "Authorization": f"Bearer {self.token(who)}"}
        reply = self._send(method, path, json=json, params=params, headers=sent)
        if ok is not None and reply.status not in ok:
            trace = reply.body.get("trace_id") if isinstance(reply.body, dict) else None
            raise StackError(
                f"{method} {path} as {who} -> {reply.status} {reply.code} (trace {trace})"
            )
        return reply

    # ------------------------------------------------------------ media
    def upload_photo(self, who: str, media_type: str, *, ticket_id: str | None = None) -> str:
        """Presign + ``PUT`` the synthetic JPEG straight to storage; returns the media key."""
        body: dict[str, Any] = {"media_type": media_type, "count": 1}
        if ticket_id is not None:
            body["ticket_id"] = ticket_id
        [item] = self.call(who, "POST", f"{CIVIC}/media/upload-urls", json=body).body["items"]
        self._expect_storage(item["url"])
        try:
            response = self._storage.put(
                item["url"], content=PHOTO.read_bytes(), headers=item["headers"]
            )
        except httpx.TransportError as exc:
            raise StackError(f"PUT to storage -> {type(exc).__name__}") from None
        if response.status_code != 200:
            raise StackError(f"PUT to storage -> {response.status_code}")
        return str(item["key"])

    def photo_status(self, url: str) -> int:
        self._expect_storage(url)
        try:
            return self._storage.get(url).status_code
        except httpx.TransportError as exc:
            raise StackError(f"GET from storage -> {type(exc).__name__}") from None

    def _expect_storage(self, url: str) -> None:
        if not url.startswith(f"{self.storage_url}/"):
            raise StackError("a presigned URL does not point at CP_STORAGE_URL")

    # ------------------------------------------------------------ civic
    def free_point(
        self, who: str, category_id: int, *, separation_m: float = MIN_SEPARATION_M
    ) -> Point:
        lat0, lat1, lng0, lng1 = _downtown()
        for _ in range(200):
            point = Point(
                round(_RANDOM.uniform(lat0, lat1), 7), round(_RANDOM.uniform(lng0, lng1), 7)
            )
            if any(distance_m(point, used) < separation_m for used in self._points):
                continue
            near = self.call(
                who,
                "GET",
                f"{CIVIC}/tickets/nearby",
                params={**point.json(), "category_id": category_id},
            )
            if near.body["match"] is None:
                self._points.append(point)
                return point
        raise StackError("no free point left in Downtown (run make reset)")

    def submit(
        self,
        who: str,
        category_id: int,
        point: Point,
        media_key: str,
        *,
        idempotency_key: str | None = None,
        ok: tuple[int, ...] | None = (202,),
    ) -> Reply:
        return self.call(
            who,
            "POST",
            f"{CIVIC}/tickets",
            json={
                "category_id": category_id,
                "location": point.json(),
                "landmark_text": "P6-05 test report",
                "media_keys": [media_key],
            },
            headers={"Idempotency-Key": idempotency_key or str(uuid4())},
            ok=ok,
        )

    def wait_receipt(self, who: str, receipt_id: str, *, timeout_s: float) -> dict[str, Any]:
        """The receipt once it is final, or as it is after ``timeout_s`` (then still QUEUED)."""
        receipt: dict[str, Any] = {}

        def final() -> bool:
            nonlocal receipt
            receipt = self.call(who, "GET", f"{CIVIC}/receipts/{receipt_id}").body
            return receipt["status"] in FINAL_RECEIPTS

        poll(final, timeout_s=timeout_s, every_s=0.25)
        return receipt

    def report(self, who: str, category_id: int, *, timeout_s: float = 30) -> Report:
        """Photo → ``POST /tickets`` → final receipt, at a fresh free point."""
        key = self.upload_photo(who, "INITIAL")
        point = self.free_point(who, category_id)
        reply = self.submit(who, category_id, point, key)
        started = time.perf_counter()
        receipt = self.wait_receipt(who, reply.body["receipt_id"], timeout_s=timeout_s)
        settle = round(time.perf_counter() - started, 2)
        return Report(str(receipt["ticket_id"]), point, receipt, reply.ms, settle)

    def ticket(self, who: str, ticket_id: str) -> dict[str, Any]:
        body: dict[str, Any] = self.call(who, "GET", f"{CIVIC}/tickets/{ticket_id}").body
        return body

    def assign(self, ticket_id: str, crew_id: int, *, triage: bool) -> dict[str, Any]:
        """As Mona: triage (optional), then assign. Returns the ``WorkOrderOut``."""
        path = f"{CIVIC}/tickets/{ticket_id}"
        if triage:
            view = self.call("mona", "POST", f"{path}/triage", json={"severity": "HIGH"}).body
            if view["status"] != "TRIAGED":
                raise StackError(f"triage ended in {view['status']}")
        order: dict[str, Any] = self.call(
            "mona", "POST", f"{path}/assignments", json={"crew_id": crew_id}, ok=(201,)
        ).body
        return order

    def start_work(self, work_order_id: str) -> None:
        """As Omar: START_TRAVEL, START_WORK."""
        for action, status in (("START_TRAVEL", "EN_ROUTE"), ("START_WORK", "IN_PROGRESS")):
            view = self.call(
                "omar",
                "POST",
                f"{CIVIC}/work-orders/{work_order_id}/status",
                json={"action": action},
            ).body
            if view["ticket_status"] != status:
                raise StackError(f"{action} ended in {view['ticket_status']}")

    def complete(
        self,
        who: str,
        work_order_id: str,
        report: Report,
        *,
        metres: float,
        ok: tuple[int, ...] = (200,),
    ) -> Reply:
        """Completion photo taken ``metres`` north of the ticket, just now."""
        key = self.upload_photo(who, "COMPLETION", ticket_id=report.ticket_id)
        where = north_of(report.point, metres)
        return self.call(
            who,
            "POST",
            f"{CIVIC}/work-orders/{work_order_id}/completion",
            json={
                "media_key": key,
                "capture_location": {**where.json(), "accuracy_m": 5},
                "captured_at": iso_z(datetime.now(UTC)),
            },
            ok=ok,
        )

    def crew_rating_count(self, crew_id: int, since: str) -> int:
        rows = self.call(
            "mona", "GET", f"{CIVIC}/analytics/crew-ratings", params={"from": since}
        ).body["rows"]
        return next((int(r["count"]) for r in rows if r["crew_id"] == crew_id), 0)

    # ------------------------------------------------------------ emergency
    def sos(self, who: str, *, ok: tuple[int, ...] | None = (201,)) -> Sos:
        """The panic button: UNCLASSIFIED, always P1."""
        lat0, lat1, lng0, lng1 = _downtown()
        body = {
            "branch": "UNCLASSIFIED",
            "sub_type": None,
            "location": {
                "lat": round(_RANDOM.uniform(lat0, lat1), 7),
                "lng": round(_RANDOM.uniform(lng0, lng1), 7),
                "accuracy_m": 8,
            },
            "client_time": iso_z(datetime.now(UTC)),
        }
        self.token(who)  # outside the measurement
        sent_at = time.perf_counter()
        reply = self.call(
            who,
            "POST",
            f"{EMERGENCY}/sos",
            json=body,
            headers={"Idempotency-Key": str(uuid4())},
            ok=ok,
        )
        return Sos(reply, sent_at)

    def cancel_sos(self, who: str, alert_id: str) -> Reply:
        return self.call(
            who, "POST", f"{EMERGENCY}/{alert_id}/cancel", json={"reason": "P6-05 test"}
        )

    def clear_active_alert(self, who: str) -> None:
        """A citizen has one active alert; a leftover would turn the next ``201`` into ``200``."""
        active = self.call(who, "GET", f"{EMERGENCY}/mine/active", ok=(200, 204))
        if active.status == 204:
            return
        alert = active.body["alert"]
        if alert["status"] in ("RECEIVED", "ACKNOWLEDGED"):
            self.cancel_sos(who, alert["id"])
            return
        steps = ("on-scene", "close") if alert["status"] == "DISPATCHED" else ("close",)
        for action in steps:
            self.call("dina", "POST", f"{EMERGENCY}/{alert['id']}/{action}", json={})

    @contextlib.contextmanager
    def console(self, who: str, *, reconnect: bool = False) -> Iterator[Socket]:
        with self._socket(who, "/ws/emergency/console", reconnect) as socket:
            # The console channel sends no `ready`: give the server time to register the socket.
            time.sleep(0.5)
            if not socket.connected:
                raise StackError(f"console socket closed at once ({socket.closes})")
            yield socket

    @contextlib.contextmanager
    def tracker(self, who: str, track_url: str) -> Iterator[Socket]:
        with self._socket(who, track_url, False) as socket:
            yield socket

    @contextlib.contextmanager
    def _socket(self, who: str, path: str, reconnect: bool) -> Iterator[Socket]:
        url = self.base_url.replace("http", "ws", 1) + path
        socket = Socket(url, lambda: self.token(who), reconnect=reconnect)
        try:
            socket.start()
            yield socket
        finally:
            socket.stop()


# ---------------------------------------------------------------- WebSocket
@dataclass(frozen=True)
class FrameAt:
    at: float  # perf_counter on arrival
    data: dict[str, Any] = field(repr=False)

    @property
    def type(self) -> str:
        return str(self.data.get("type"))

    def is_new_alert(self, alert_id: str) -> bool:
        return self.type == "alert.new" and self.data["alert"]["id"] == alert_id


class Socket:
    """One ``/ws/emergency`` socket read by a thread: first-frame auth (never a token in the URL),
    ``pong`` for every ``ping``, every other frame kept with its arrival time.

    ``closes`` lists ``(perf_counter, close code)``. With ``reconnect`` any close that
    :meth:`stop` did not ask for is followed by a new connection (back-off 0.5 s to 5 s, the
    client rule of CLAUDE.md §5); ``opens`` lists the connection times."""

    def __init__(self, url: str, token: Callable[[], str], *, reconnect: bool) -> None:
        self._url = url
        self._token = token
        self._reconnect = reconnect
        self._ws: Any = None
        self._stopping = threading.Event()
        self._changed = threading.Condition()
        self._thread = threading.Thread(target=self._run, name="e2e-socket", daemon=True)
        self.frames: list[FrameAt] = []
        self.opens: list[float] = []
        self.closes: list[tuple[float, int | None]] = []
        self.connected = False

    def start(self) -> None:
        self._thread.start()
        with self._changed:
            if not self._changed.wait_for(lambda: bool(self.opens or self.closes), timeout=10):
                raise StackError("WebSocket did not open within 10 s")

    def stop(self) -> None:
        self._stopping.set()
        if self._ws is not None:
            with contextlib.suppress(Exception):
                self._ws.close()
        self._thread.join(timeout=10)

    def wait_for(self, match: Callable[[FrameAt], bool], *, timeout_s: float) -> FrameAt | None:
        def found() -> FrameAt | None:
            return next((f for f in self.frames if match(f)), None)

        with self._changed:
            return self._changed.wait_for(found, timeout=timeout_s)

    def wait_closed(self, *, timeout_s: float) -> int | None:
        """The first close code, or ``None`` if the socket is still open after ``timeout_s``."""
        with self._changed:
            self._changed.wait_for(lambda: self.closes, timeout=timeout_s)
            return self.closes[0][1] if self.closes else None

    # ------------------------------------------------------------ the reader thread
    def _run(self) -> None:
        delay = 0.5
        while not self._stopping.is_set():
            code: int | None = None
            try:
                with connect(self._url, open_timeout=5, close_timeout=2) as ws:
                    self._ws = ws
                    ws.send(json.dumps({"type": "auth", "token": self._token()}))
                    self._mark(opened=True)
                    delay = 0.5
                    self._read(ws)
                    code = ws.close_code
            except OSError, TimeoutError, WebSocketException, StackError:
                pass  # not connected, or the handshake was refused: code stays None
            self._mark(opened=False, code=code)
            if not self._reconnect or self._stopping.wait(delay):
                return
            delay = min(delay * 2, 5.0)

    def _read(self, ws: Any) -> None:
        while True:
            try:
                frame = json.loads(ws.recv())
            except ConnectionClosed:
                return
            if frame.get("type") == "ping":
                with contextlib.suppress(ConnectionClosed):
                    ws.send(json.dumps({"type": "pong"}))
                continue
            with self._changed:
                self.frames.append(FrameAt(time.perf_counter(), frame))
                self._changed.notify_all()

    def _mark(self, *, opened: bool, code: int | None = None) -> None:
        with self._changed:
            self.connected = opened
            if opened:
                self.opens.append(time.perf_counter())
            elif not self._stopping.is_set():
                self.closes.append((time.perf_counter(), code))
            self._changed.notify_all()
