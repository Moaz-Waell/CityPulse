"""In-memory fakes of the identity ports + fixtures for the Identity API tests (P1-03 R6, P2-01).

The real adapters are covered against PostgreSQL in ``test_repository_pg.py`` and
``test_cli_seed.py``;
here the use cases and controllers run against fakes, with the **real** RS256 token signer.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable, Iterator, Mapping
from contextlib import asynccontextmanager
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
from identity.domain.address import AddressLookup, AddressService, HomeAddress
from identity.domain.devices import DeviceService, DeviceToken
from identity.domain.jobs import JobPublishError
from identity.domain.otp import OtpRecord, OtpService, OtpUsage
from identity.domain.ports import Rotation, RotationStatus
from identity.domain.session import SessionService
from identity.domain.signup import SignupService
from identity.domain.staff import StaffCursor, StaffMember, StaffService
from identity.domain.users import (
    STAFF_ROLES,
    KycStatus,
    NewUser,
    PhoneAlreadyRegisteredError,
    Role,
    User,
)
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
    """Users + the P2-01 account, address and staff writes."""

    def __init__(self, clock: FakeClock | None = None) -> None:
        self.by_id: dict[UUID, User] = {}
        self.created_at: dict[UUID, datetime] = {}
        self.phone_verified_at: dict[UUID, datetime | None] = {}
        self.clock = clock or FakeClock()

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
        self.created_at[user.id] = self.clock.now() + timedelta(microseconds=len(self.by_id))
        return user

    def update(self, user_id: UUID, **changes: Any) -> None:
        self.by_id[user_id] = replace(self.by_id[user_id], **changes)

    async def get_by_phone(self, phone_number: str) -> User | None:
        return next((u for u in self.by_id.values() if u.phone_number == phone_number), None)

    async def get_by_id(self, user_id: UUID) -> User | None:
        return self.by_id.get(user_id)

    # --- AccountRepository
    async def create(self, user: NewUser) -> UUID:
        if any(u.phone_number == user.phone_number for u in self.by_id.values()):
            raise PhoneAlreadyRegisteredError
        new = User(
            id=user.id or uuid4(),
            phone_number=user.phone_number,
            full_name=user.full_name,
            password_hash=user.password_hash,
            role=user.role,
            kyc_status=user.kyc_status,
            is_active=True,
        )
        self.by_id[new.id] = new
        self.created_at[new.id] = self.clock.now() + timedelta(microseconds=len(self.by_id))
        self.phone_verified_at[new.id] = user.phone_verified_at
        return new.id

    async def set_password_hash(self, user_id: UUID, password_hash: str) -> bool:
        if user_id not in self.by_id:
            return False
        self.update(user_id, password_hash=password_hash)
        return True

    # --- AddressRepository
    async def set_home_address(self, user_id: UUID, address: HomeAddress) -> bool:
        if user_id not in self.by_id:
            return False
        self.update(user_id, address=address.to_view())
        return True

    # --- StaffRepository
    def _member(self, user: User) -> StaffMember:
        return StaffMember(
            id=user.id,
            full_name=user.full_name,
            phone_number=user.phone_number,
            role=user.role,
            is_active=user.is_active,
            created_at=self.created_at[user.id],
        )

    async def list_staff(
        self, *, role: Role | None, limit: int, after: StaffCursor | None
    ) -> list[StaffMember]:
        members = sorted(
            (self._member(u) for u in self.by_id.values() if u.role in STAFF_ROLES),
            key=lambda m: (m.created_at, m.id),
        )
        if role is not None:
            members = [m for m in members if m.role == role]
        if after is not None:
            members = [m for m in members if (m.created_at, m.id) > (after.created_at, after.id)]
        return members[:limit]

    async def get_member(self, user_id: UUID) -> StaffMember | None:
        user = self.by_id.get(user_id)
        return self._member(user) if user else None

    async def update_member(
        self, user_id: UUID, *, role: Role | None, is_active: bool | None
    ) -> StaffMember | None:
        if user_id not in self.by_id:
            return None
        changes: dict[str, Any] = {}
        if role is not None:
            changes["role"] = role
        if is_active is not None:
            changes["is_active"] = is_active
        self.update(user_id, **changes)
        return self._member(self.by_id[user_id])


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
class FakeOtpRow:
    id: UUID
    phone_number: str
    purpose: str
    code_hash: str
    attempt_count: int
    expires_at: datetime
    consumed_at: datetime | None
    created_at: datetime

    def record(self) -> OtpRecord:
        return OtpRecord(**self.__dict__)


class FakeOtpPhoneSession:
    def __init__(self, store: FakeOtps, phone: str) -> None:
        self.store = store
        self.phone = phone
        self.pending: list[FakeOtpRow] = []

    async def usage(self, purpose: str, now: datetime) -> OtpUsage:
        rows = [r for r in self.store.rows.values() if r.phone_number == self.phone]
        same = [r.created_at for r in rows if r.purpose == purpose]
        hour = [r.created_at for r in rows if r.created_at > now - timedelta(hours=1)]
        return OtpUsage(
            last_same_purpose_at=max(same) if same else None,
            sent_last_hour=len(hour),
            oldest_last_hour_at=min(hour) if hour else None,
        )

    async def add(
        self,
        *,
        otp_id: UUID,
        purpose: str,
        code_hash: str,
        created_at: datetime,
        expires_at: datetime,
    ) -> None:
        self.pending.append(
            FakeOtpRow(otp_id, self.phone, purpose, code_hash, 0, expires_at, None, created_at)
        )


class FakeOtps:
    """``otp_attempts`` with commit-on-exit / rollback-on-error, like the SQL adapter."""

    def __init__(self) -> None:
        self.rows: dict[UUID, FakeOtpRow] = {}

    @asynccontextmanager
    async def for_phone(self, phone_number: str) -> AsyncIterator[FakeOtpPhoneSession]:
        tx = FakeOtpPhoneSession(self, phone_number)
        yield tx  # an exception propagates here and the pending rows are dropped
        for row in tx.pending:
            self.rows[row.id] = row

    async def get(self, otp_id: UUID) -> OtpRecord | None:
        row = self.rows.get(otp_id)
        return row.record() if row else None

    async def reserve_attempt(self, otp_id: UUID, max_attempts: int) -> int | None:
        row = self.rows.get(otp_id)
        if row is None or row.consumed_at is not None or row.attempt_count >= max_attempts:
            return None
        row.attempt_count += 1
        return row.attempt_count

    async def consume(self, otp_id: UUID, now: datetime) -> bool:
        row = self.rows.get(otp_id)
        if row is None or row.consumed_at is not None:
            return False
        row.consumed_at = now
        return True


@dataclass
class Job:
    kind: str
    fields: dict[str, Any]


class FakeJobs:
    def __init__(self) -> None:
        self.jobs: list[Job] = []
        self.fail = False

    def _add(self, kind: str, fields: dict[str, Any]) -> str:
        if self.fail:
            raise JobPublishError("redis down")
        self.jobs.append(Job(kind, fields))
        return f"{len(self.jobs)}-0"

    async def send_sms(self, **kwargs: Any) -> str:
        return self._add("sms", kwargs)

    async def send_push(self, **kwargs: Any) -> str:
        return self._add("push", kwargs)

    async def submit_kyc(self, **kwargs: Any) -> str:
        return self._add("kyc", kwargs)

    def codes_for(self, phone: str) -> list[str]:
        return [
            j.fields["params"]["code"]
            for j in self.jobs
            if j.kind == "sms" and j.fields.get("phone_number") == phone
        ]


class FakeDevices:
    def __init__(self) -> None:
        self.rows: dict[str, tuple[UUID, str]] = {}

    async def upsert(self, user_id: UUID, fcm_token: str, platform: str) -> None:
        self.rows[fcm_token] = (user_id, platform)

    async def delete_for_user(self, user_id: UUID, fcm_token: str) -> None:
        if self.rows.get(fcm_token, (None,))[0] == user_id:
            del self.rows[fcm_token]

    async def list_for_user(self, user_id: UUID) -> list[DeviceToken]:
        return [DeviceToken(t, p) for t, (u, p) in self.rows.items() if u == user_id]

    async def delete_token(self, fcm_token: str) -> None:
        self.rows.pop(fcm_token, None)


class StubGeocoder:
    def __init__(self) -> None:
        self.calls = 0
        self.error: Exception | None = None
        self.result = AddressLookup("Cairo", "Qasr El Nil", "Tahrir Square")

    async def reverse(self, lat: float, lng: float) -> AddressLookup:
        self.calls += 1
        if self.error is not None:
            raise self.error
        return self.result


@dataclass
class World:
    clock: FakeClock = field(default_factory=FakeClock)
    users: FakeUsers = field(init=False)
    tokens: FakeRefreshTokens = field(default_factory=FakeRefreshTokens)
    hasher: FakeHasher = field(default_factory=FakeHasher)
    audit: FakeAudit = field(default_factory=FakeAudit)
    otps: FakeOtps = field(default_factory=FakeOtps)
    jobs: FakeJobs = field(default_factory=FakeJobs)
    devices: FakeDevices = field(default_factory=FakeDevices)
    geocoder: StubGeocoder = field(default_factory=StubGeocoder)
    signer: RsaTokenSigner | None = None

    def __post_init__(self) -> None:
        self.users = FakeUsers(self.clock)

    @property
    def otp_service(self) -> OtpService:
        return OtpService(
            otps=self.otps, users=self.users, hasher=self.hasher, jobs=self.jobs, clock=self.clock
        )

    def services(self) -> IdentityServices:
        assert self.signer is not None
        sessions = self.service
        otp = self.otp_service
        return IdentityServices(
            sessions=sessions,
            keys=StaticKeySource(self.signer.public_keys),
            otp=otp,
            signup=SignupService(
                otp=otp,
                accounts=self.users,
                refresh_tokens=self.tokens,
                sessions=sessions,
                hasher=self.hasher,
                audit=self.audit,
                clock=self.clock,
            ),
            address=AddressService(geocoder=self.geocoder, repository=self.users),
            devices=DeviceService(self.devices),
            staff=StaffService(
                staff=self.users, refresh_tokens=self.tokens, audit=self.audit, clock=self.clock
            ),
            jobs=self.jobs,
        )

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
    """Fails the test if any JSON response leaks ``phone_number``, ``password_hash`` or a phone.

    ``/staff`` responses are the one exception for the phone: a manager sees staff numbers.
    """

    def request(self, *args: Any, **kwargs: Any) -> Any:
        response = super().request(*args, **kwargs)
        path = response.request.url.path
        if path.endswith("/openapi.json"):
            return response  # the login request schema legitimately names phone_number
        text = response.text
        ok = response.status_code < 400
        staff = path.startswith("/api/identity/staff") and ok
        # A 422 may name the field "phone_number" in errors[]; it never carries the value.
        banned: tuple[str, ...] = ("password_hash", "token_hash")
        if not staff:
            banned += ("+2010000000",) + (("phone_number",) if ok else ())
        for forbidden in banned:
            assert forbidden not in text, f"{forbidden!r} in {response.request.url.path} response"
        return response


@pytest.fixture
def api(world: World) -> Iterator[TestClient]:
    with ScanningClient(create_app(services=world.services())) as client:
        yield client


@pytest.fixture
def bearer(world: World) -> Callable[[User], dict[str, str]]:
    """``bearer(user)`` → an Authorization header with a fresh access token for ``user``."""

    def make(user: User) -> dict[str, str]:
        assert world.signer is not None
        token = world.signer.issue_access_token(user, world.clock.now())
        return {"Authorization": f"Bearer {token}"}

    return make
