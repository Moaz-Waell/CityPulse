"""In-memory fakes of the session ports + fixtures for the Identity API tests (task P1-03 R6).

The real adapters are covered against PostgreSQL in ``test_repository_pg.py`` and
``test_cli_seed.py``;
here the use cases and controllers run against fakes, with the **real** RS256 token signer.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey
from fastapi.testclient import TestClient

from citypulse_common.auth import StaticKeySource
from identity.adapters.token_signer import RsaTokenSigner
from identity.domain.ports import Rotation, RotationStatus
from identity.domain.session import SessionService
from identity.domain.users import KycStatus, Role, User
from identity.main import IdentityServices, create_app

PASSWORD = "CityPulse-dev-2026"


class FakeClock:
    def __init__(self) -> None:
        # Real "now": the issued access tokens are verified against the wall clock by PyJWT.
        self.current = datetime.now(UTC).replace(microsecond=0)

    def now(self) -> datetime:
        return self.current

    def advance(self, delta: timedelta) -> None:
        self.current += delta


class FakeUsers:
    def __init__(self) -> None:
        self.by_id: dict[UUID, User] = {}

    def add(
        self,
        *,
        phone: str = "+201000000001",
        role: Role = Role.MANAGER,
        kyc: KycStatus = KycStatus.VERIFIED,
        active: bool = True,
        password: str = PASSWORD,
        name: str = "Mona Manager",
    ) -> User:
        user = User(
            id=uuid4(),
            phone_number=phone,
            full_name=name,
            password_hash="fake$" + password,
            role=role,
            kyc_status=kyc,
            is_active=active,
        )
        self.by_id[user.id] = user
        return user

    def update(self, user_id: UUID, **changes: Any) -> None:
        self.by_id[user_id] = replace(self.by_id[user_id], **changes)

    async def get_by_phone(self, phone_number: str) -> User | None:
        return next((u for u in self.by_id.values() if u.phone_number == phone_number), None)

    async def get_by_id(self, user_id: UUID) -> User | None:
        return self.by_id.get(user_id)


@dataclass
class StoredToken:
    user_id: UUID
    expires_at: datetime
    revoked_at: datetime | None = None


class FakeRefreshTokens:
    def __init__(self) -> None:
        self.rows: dict[str, StoredToken] = {}

    def active(self, user_id: UUID) -> int:
        return sum(1 for t in self.rows.values() if t.user_id == user_id and t.revoked_at is None)

    async def add(self, user_id: UUID, token_hash: str, expires_at: datetime) -> None:
        self.rows[token_hash] = StoredToken(user_id, expires_at)

    async def rotate(
        self, old_hash: str, new_hash: str, new_expires_at: datetime, now: datetime
    ) -> Rotation:
        row = self.rows.get(old_hash)
        if row is None:
            return Rotation(RotationStatus.UNKNOWN)
        if row.revoked_at is not None:
            return Rotation(RotationStatus.REVOKED, row.user_id)
        if row.expires_at <= now:
            return Rotation(RotationStatus.EXPIRED, row.user_id)
        row.revoked_at = now
        self.rows[new_hash] = StoredToken(row.user_id, new_expires_at)
        return Rotation(RotationStatus.ROTATED, row.user_id)

    async def revoke(self, user_id: UUID, token_hash: str, now: datetime) -> None:
        row = self.rows.get(token_hash)
        if row and row.user_id == user_id and row.revoked_at is None:
            row.revoked_at = now

    async def revoke_all(self, user_id: UUID, now: datetime) -> int:
        count = 0
        for row in self.rows.values():
            if row.user_id == user_id and row.revoked_at is None:
                row.revoked_at = now
                count += 1
        return count


class FakeHasher:
    """``fake$<password>``; counts verifies so tests can prove the dummy path runs."""

    def __init__(self) -> None:
        self.verifies = 0
        self.dummy_verifies = 0

    async def hash(self, password: str) -> str:
        return "fake$" + password

    async def verify(self, password_hash: str, password: str) -> bool:
        self.verifies += 1
        return password_hash == "fake$" + password

    async def verify_dummy(self, password: str) -> None:
        self.dummy_verifies += 1


@dataclass
class AuditEntry:
    action: str
    actor_id: UUID | None
    target_id: str | None
    ip_address: str | None
    details: Mapping[str, Any]


class FakeAudit:
    def __init__(self) -> None:
        self.entries: list[AuditEntry] = []

    async def record(
        self,
        action: str,
        *,
        actor_id: UUID | None,
        target_type: str,
        target_id: str | None,
        ip_address: str | None,
        details: Mapping[str, Any],
    ) -> None:
        self.entries.append(AuditEntry(action, actor_id, target_id, ip_address, dict(details)))


@dataclass
class World:
    users: FakeUsers = field(default_factory=FakeUsers)
    tokens: FakeRefreshTokens = field(default_factory=FakeRefreshTokens)
    hasher: FakeHasher = field(default_factory=FakeHasher)
    audit: FakeAudit = field(default_factory=FakeAudit)
    clock: FakeClock = field(default_factory=FakeClock)
    signer: RsaTokenSigner | None = None

    @property
    def service(self) -> SessionService:
        assert self.signer is not None
        return SessionService(
            users=self.users,
            refresh_tokens=self.tokens,
            issuer=self.signer,
            hasher=self.hasher,
            audit=self.audit,
            clock=self.clock,
        )


@pytest.fixture(scope="session")
def rsa_key() -> RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture(scope="session")
def previous_key() -> RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def world(rsa_key: RSAPrivateKey) -> World:
    return World(signer=RsaTokenSigner(rsa_key))


class ScanningClient(TestClient):
    """Fails the test if any JSON response leaks ``phone_number``, ``password_hash`` or a phone."""

    def request(self, *args: Any, **kwargs: Any) -> Any:
        response = super().request(*args, **kwargs)
        if response.request.url.path.endswith("/openapi.json"):
            return response  # the login request schema legitimately names phone_number
        text = response.text
        for forbidden in ("phone_number", "password_hash", "token_hash", "+2010000000"):
            assert forbidden not in text, f"{forbidden!r} in {response.request.url.path} response"
        return response


@pytest.fixture
def api(world: World) -> Iterator[TestClient]:
    assert world.signer is not None
    services = IdentityServices(
        sessions=world.service, keys=StaticKeySource(world.signer.public_keys)
    )
    with ScanningClient(create_app(services=services)) as client:
        yield client
