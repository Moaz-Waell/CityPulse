"""WebSocket harness for P4-02 (``/ws/emergency/{id}/track`` and ``/ws/emergency/console``).

* The app runs on the kernel's ``redis_server`` (real ``redis:8.10``) with signed test tokens;
  ``ws_env(**settings)`` builds it with short timers where a test needs them.
* :class:`WsEnv` helpers run coroutines in the TestClient's event loop (``env.run``), so alerts are
  created and mutated through the real :class:`RedisAlertStore` while sockets are open.
* :meth:`WsEnv.recv` reads one frame with a timeout (the plain TestClient call blocks forever);
  a server close raises ``WebSocketDisconnect`` with its code.
* :class:`FakeCalls` records every ``CallSignalling`` call (installed after startup).
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Coroutine, Iterator
from contextlib import ExitStack
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import anyio
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey
from fastapi.testclient import TestClient
from redis import Redis as SyncRedis
from starlette.websockets import WebSocketDisconnect

from citypulse_common.auth import AUDIENCE, ISSUER, StaticKeySource, rsa_public_jwk
from emergency.config import Settings
from emergency.domain.alerts import Alert, AlertStatus, Branch, Priority
from emergency.domain.dispatch import DispatchMessage, Frame
from emergency.main import create_app

PHONES = {"sara": "+201000000003", "nour": "+201000000011"}


@dataclass(frozen=True)
class User:
    name: str
    sub: str
    role: str
    phone: str


@dataclass
class FakeCalls:
    """Records ``CallSignalling`` calls: ``(method, alert_id, user_id | call_id, frame | None)``."""

    calls: list[tuple[str, str, str, Frame | None]] = field(default_factory=list)

    async def console_frame(self, alert_id: str, user_id: str, frame: Frame) -> None:
        self.calls.append(("console_frame", alert_id, user_id, frame))

    async def citizen_frame(self, alert_id: str, user_id: str, frame: Frame) -> None:
        self.calls.append(("citizen_frame", alert_id, user_id, frame))

    async def delivered(self, alert_id: str, call_id: str) -> None:
        self.calls.append(("delivered", alert_id, call_id, None))


def _users() -> dict[str, User]:
    def user(name: str, role: str, phone: str) -> User:
        return User(name, str(uuid4()), role, phone)

    return {
        "sara": user("sara", "CITIZEN", PHONES["sara"]),
        "nour": user("nour", "CITIZEN", PHONES["nour"]),
        "dina": user("dina", "DISPATCHER", "+201000000021"),
        "karim": user("karim", "DISPATCHER", "+201000000022"),
        "mona": user("mona", "MANAGER", "+201000000023"),
        "worker": user("worker", "WORKER", "+201000000024"),
    }


@dataclass
class WsEnv:
    client: TestClient
    redis: SyncRedis
    key: RSAPrivateKey
    users: dict[str, User]
    calls: FakeCalls
    stack: ExitStack

    # ------------------------------------------------------------------ plumbing
    @property
    def app(self) -> Any:
        return self.client.app

    def run(self, fn: Callable[..., Coroutine[Any, Any, Any]], *args: Any) -> Any:
        return self.client.portal.call(fn, *args)  # type: ignore[union-attr]

    def token(self, name: str, **over: Any) -> str:
        user = self.users[name]
        now = int(time.time())
        claims = {
            "sub": user.sub,
            "role": user.role,
            "kyc_status": "VERIFIED",
            "phone": user.phone,
            "iss": ISSUER,
            "aud": AUDIENCE,
            "iat": now,
            "exp": now + 600,
            **over,
        }
        kid = rsa_public_jwk(self.key.public_key())["kid"]
        return jwt.encode(claims, self.key, algorithm="RS256", headers={"kid": kid})

    # ------------------------------------------------------------------ alerts
    def alert(self, owner: str = "sara", **over: Any) -> Alert:
        values: dict[str, Any] = {
            "id": str(uuid4()),
            "reporter_id": self.users[owner].sub,
            "reporter_phone": self.users[owner].phone,
            "reporter_kyc_status": "VERIFIED",
            "branch": Branch.AMBULANCE,
            "sub_type": "HEART_BREATHING",
            "priority": Priority.P1,
            "status": AlertStatus.RECEIVED,
            "lat": 30.0444,
            "lng": 31.2357,
            "accuracy_m": 8.0,
            "created_at": datetime.now(UTC),
        }
        values.update(over)
        alert = Alert(**values)
        result = self.run(self.app.state.alert_store.create, alert, str(uuid4()), "hash")
        assert result.emergency_id == alert.id
        return alert

    def act(self, name: str, alert_id: str, action: str, body: Any = None) -> Any:
        return self.client.post(
            f"/api/emergency/{alert_id}/{action}",
            json=body or {},
            headers={"Authorization": f"Bearer {self.token(name)}"},
        )

    def publish(self, message: DispatchMessage) -> None:
        self.redis.publish("emergency:dispatch", message.to_json())

    def trail(self, alert_id: str) -> list[dict[str, Any]]:
        raw: Any = self.redis.lrange(f"emergency:trail:{alert_id}", 0, -1)
        return [json.loads(p) for p in raw]

    # ------------------------------------------------------------------ sockets
    def connect(self, path: str) -> Any:
        ws = self.stack.enter_context(self.client.websocket_connect(path))
        self.stack.callback(self._close_and_wait, ws)  # runs before the session's own exit
        return ws

    def _close_and_wait(self, ws: Any, timeout: float = 3.0) -> None:
        """Close from the client side and let the server handler finish, so the TestClient's
        session teardown (which cancels the app task at once) never lands mid-handler."""
        ws.close(1000)
        hub = self.app.state.ws_hub  # every handler removes its socket in its ``finally``
        deadline = time.monotonic() + timeout
        while (hub.consoles or hub.tracks) and time.monotonic() < deadline:
            time.sleep(0.01)

    def track(self, alert_id: str, as_user: str = "sara") -> tuple[Any, dict[str, Any]]:
        """Open + auth a track socket; returns it with its first frame (``ready``)."""
        ws = self.connect(f"/ws/emergency/{alert_id}/track")
        ws.send_json({"type": "auth", "token": self.token(as_user)})
        return ws, self.recv(ws)

    def console(self, as_user: str = "dina") -> Any:
        ws = self.connect("/ws/emergency/console")
        ws.send_json({"type": "auth", "token": self.token(as_user)})
        # no ready frame on the console: prove the socket is registered with a marker
        self.wait_registered(as_user)
        return ws

    def wait_registered(self, name: str, timeout: float = 2.0) -> None:
        hub = self.app.state.ws_hub
        deadline = time.monotonic() + timeout
        while self.users[name].sub not in hub.consoles:
            assert time.monotonic() < deadline, "console socket was not registered"
            time.sleep(0.01)

    def recv(self, ws: Any, timeout: float = 3.0) -> dict[str, Any]:
        async def receive() -> Any:
            with anyio.fail_after(timeout):
                return await ws._send_rx.receive()

        message = ws.portal.call(receive)
        if message["type"] == "websocket.close":
            raise WebSocketDisconnect(code=message.get("code", 1000))
        frame: dict[str, Any] = json.loads(message["text"])
        return frame

    def recv_type(self, ws: Any, kind: str, timeout: float = 3.0) -> dict[str, Any]:
        """Next frame of ``kind`` (skips pings and other types)."""
        deadline = time.monotonic() + timeout
        while True:
            frame = self.recv(ws, max(0.05, deadline - time.monotonic()))
            if frame["type"] == kind:
                return frame

    def close_code(self, ws: Any, timeout: float = 3.0) -> tuple[int, list[dict[str, Any]]]:
        """Read until the server closes; returns the code and the frames before it."""
        frames: list[dict[str, Any]] = []
        while True:
            try:
                frames.append(self.recv(ws, timeout))
            except WebSocketDisconnect as exc:
                return exc.code, frames

    def subscribed(self, timeout: float = 3.0) -> None:
        """Redis counts the subscriber before the listener has read the reply, and a console that
        connects in between is refused (P6-07): wait for both."""
        hub = self.app.state.ws_hub
        deadline = time.monotonic() + timeout
        while True:
            counts: Any = self.redis.pubsub_numsub("emergency:dispatch")
            if counts and counts[0][1] >= 1 and hub.feed_is_up:
                return
            assert time.monotonic() < deadline, "dispatch listener did not subscribe"
            time.sleep(0.02)


@pytest.fixture(scope="session")
def ws_signing_key() -> RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def ws_env(
    redis_server: Any, ws_signing_key: RSAPrivateKey, tmp_path: Path
) -> Iterator[Callable[..., WsEnv]]:
    """Factory: ``ws_env(gps_min_interval_s=0, ...)`` → a running :class:`WsEnv`."""
    sync = SyncRedis(host=redis_server.host, port=redis_server.port, decode_responses=True)
    sync.flushdb()
    stack = ExitStack()

    def make(**overrides: Any) -> WsEnv:
        values: dict[str, Any] = {
            "redis_host": redis_server.host,
            "redis_port": redis_server.port,
            "secrets_dir": tmp_path,
            "signal_sweep_interval_s": 0.2,
            **overrides,
        }
        app = create_app(Settings(**values), keys=StaticKeySource([ws_signing_key.public_key()]))
        client = stack.enter_context(TestClient(app))
        calls = FakeCalls()
        app.state.call_signalling = calls
        env = WsEnv(client, sync, ws_signing_key, _users(), calls, ExitStack())
        stack.callback(env.stack.close)  # sockets close before the app stops
        env.subscribed()
        return env

    yield make
    stack.close()
    sync.close()
