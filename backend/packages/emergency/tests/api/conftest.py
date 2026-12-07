"""The emergency API on a real ``redis:8.10``, signed tokens and a fake History Reader (P4-01 B).

* :class:`CheckedClient` asserts on **every** JSON response that no key ``reporter_phone`` /
  ``reporter_id`` appears at any depth and that no citizen phone number appears anywhere (R11).
* The app creates its own Redis client in the lifespan (inside the TestClient's event loop);
  tests inspect Redis with a sync client on the same server.
* Presigning is real (local SigV4) with throw-away storage credentials in a tmp ``secrets_dir``.
"""

from __future__ import annotations

import json
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey
from fastapi.testclient import TestClient
from redis import Redis as SyncRedis

from citypulse_common.auth import AUDIENCE, ISSUER, StaticKeySource, rsa_public_jwk
from emergency.config import Settings
from emergency.domain.alerts import AlertView
from emergency.domain.ports import CallRecord, HistoryEntry, HistoryPage, HistoryQuery
from emergency.main import create_app

Response = Any  # TestClient returns httpx2 responses in this environment

PHONES = {
    "sara": "+201000000003",
    "ali": "+201000000004",
    "nour": "+201000000011",
}
SOS_BODY: dict[str, Any] = {
    "branch": "UNCLASSIFIED",
    "sub_type": None,
    "location": {"lat": 30.0444, "lng": 31.2357, "accuracy_m": 8},
    "client_time": "2026-12-07T10:00:00Z",
}


def walk(value: Any) -> Iterator[tuple[str, Any]]:
    if isinstance(value, dict):
        for key, inner in value.items():
            yield key, inner
            yield from walk(inner)
    elif isinstance(value, list):
        for inner in value:
            yield from walk(inner)


def assert_no_reporter(payload: Any, raw: str) -> None:
    keys = {k for k, _ in walk(payload)}
    assert "reporter_phone" not in keys, "reporter_phone in a response"
    assert "reporter_id" not in keys, "reporter_id in a response"
    for phone in PHONES.values():
        assert phone not in raw, "a phone number in a response"


class CheckedClient(TestClient):
    """``TestClient`` that runs :func:`assert_no_reporter` on every JSON response."""

    checked = 0

    def request(self, *args: Any, **kwargs: Any) -> Any:
        response = super().request(*args, **kwargs)
        if "json" in response.headers.get("content-type", ""):
            assert_no_reporter(response.json(), response.text)
            CheckedClient.checked += 1
        return response


@dataclass
class FakeHistory:
    """In-memory :class:`~emergency.domain.ports.HistoryReader` (the archive is P4-03's)."""

    alerts: dict[str, AlertView] = field(default_factory=dict)
    audio_keys: dict[str, str] = field(default_factory=dict)
    entries: dict[str, list[HistoryEntry]] = field(default_factory=dict)
    call_rows: dict[str, list[CallRecord]] = field(default_factory=dict)
    page: HistoryPage = field(default_factory=lambda: HistoryPage([], None))
    queries: list[HistoryQuery] = field(default_factory=list)

    async def alert(self, alert_id: str) -> AlertView | None:
        return self.alerts.get(alert_id)

    async def audio_key(self, alert_id: str) -> str | None:
        return self.audio_keys.get(alert_id)

    async def history(self, alert_id: str) -> list[HistoryEntry]:
        return self.entries.get(alert_id, [])

    async def calls(self, alert_id: str) -> list[CallRecord]:
        return self.call_rows.get(alert_id, [])

    async def search(self, query: HistoryQuery) -> HistoryPage:
        self.queries.append(query)
        return self.page


@dataclass(frozen=True)
class User:
    name: str
    sub: str
    role: str
    kyc_status: str
    phone: str


@dataclass
class Api:
    client: CheckedClient
    redis: SyncRedis
    key: RSAPrivateKey
    history: FakeHistory
    users: dict[str, User]

    def token(self, user: User) -> str:
        now = int(time.time())
        claims = {
            "sub": user.sub,
            "role": user.role,
            "kyc_status": user.kyc_status,
            "phone": user.phone,
            "iss": ISSUER,
            "aud": AUDIENCE,
            "iat": now,
            "exp": now + 600,
        }
        kid = rsa_public_jwk(self.key.public_key())["kid"]
        return jwt.encode(claims, self.key, algorithm="RS256", headers={"kid": kid})

    def auth(self, name: str, **extra: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token(self.users[name])}", **extra}

    def sos(
        self,
        name: str = "sara",
        body: dict[str, Any] | None = None,
        key: str | None = None,
    ) -> Response:
        headers = self.auth(name, **{"Idempotency-Key": key or str(uuid4())})
        return self.client.post("/api/emergency/sos", json=body or SOS_BODY, headers=headers)

    def new_alert(self, name: str = "sara", body: dict[str, Any] | None = None) -> str:
        response = self.sos(name, body)
        assert response.status_code == 201, response.text
        alert_id: str = response.json()["emergency_id"]
        return alert_id

    def act(self, name: str, alert_id: str, action: str, body: Any = None) -> Response:
        return self.client.post(
            f"/api/emergency/{alert_id}/{action}", json=body, headers=self.auth(name)
        )

    def get(self, name: str | None, path: str, **params: Any) -> Response:
        headers = self.auth(name) if name else {}
        return self.client.get(f"/api/emergency{path}", headers=headers, params=params)

    def hash(self, alert_id: str) -> dict[str, str]:
        raw: Any = self.redis.hgetall(f"emergency:alert:{alert_id}")
        return dict(raw)

    def archive(self) -> list[dict[str, Any]]:
        entries: Any = self.redis.xrange("emergency.archive", "-", "+")
        return [{"type": fields["type"], **json.loads(fields["data"])} for _, fields in entries]


@pytest.fixture(scope="session")
def signing_key() -> RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def storage_secrets(tmp_path: Path) -> Path:
    (tmp_path / "minio_root_user").write_text("test-access-key", encoding="utf-8")
    (tmp_path / "minio_root_password").write_text("test-secret-key-0123456789", encoding="utf-8")
    return tmp_path


def make_users() -> dict[str, User]:
    def user(name: str, role: str, phone: str, kyc: str = "VERIFIED") -> User:
        return User(name, str(uuid4()), role, kyc, phone)

    # every token carries a phone claim (the guard requires it); only citizens' phones are
    # reporter phones that must never appear in a response
    return {
        "sara": user("sara", "CITIZEN", PHONES["sara"]),
        "ali": user("ali", "CITIZEN", PHONES["ali"], kyc="UNVERIFIED"),
        "nour": user("nour", "CITIZEN", PHONES["nour"]),
        "dina": user("dina", "DISPATCHER", "+201000000021"),
        "karim": user("karim", "DISPATCHER", "+201000000022"),
        "mona": user("mona", "MANAGER", "+201000000023"),
        "worker": user("worker", "WORKER", "+201000000024"),
    }


def api_settings(redis_host: str, redis_port: int, secrets_dir: Path) -> Settings:
    return Settings(redis_host=redis_host, redis_port=redis_port, secrets_dir=secrets_dir)


@pytest.fixture
def api(redis_server: Any, signing_key: RSAPrivateKey, storage_secrets: Path) -> Iterator[Api]:
    sync = SyncRedis(host=redis_server.host, port=redis_server.port, decode_responses=True)
    sync.flushdb()
    history = FakeHistory()
    app = create_app(
        api_settings(redis_server.host, redis_server.port, storage_secrets),
        keys=StaticKeySource([signing_key.public_key()]),
        history=history,
    )
    with CheckedClient(app) as client:
        yield Api(client, sync, signing_key, history, make_users())
    sync.close()


NOW = datetime(2026, 12, 7, 10, 0, 0, tzinfo=UTC)
