"""P2-01 PostgreSQL adapters end to end as ``identity_svc`` (task P2-01 R1-R3, R5, R6, R8, R10).

Uses the shared ``postgres`` fixture of ``tests/support/pg_harness.py`` (skips without Docker on a
laptop, fails in CI) with ``identity_db`` migrated to head by the real Alembic revisions. Real
Argon2id (cheap parameters), real RS256 signer; only the Job Publisher is a recorder.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from alembic import command
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from identity.adapters.audit_log import SqlAuditLog
from identity.adapters.device_repository import DeviceTokenRepository
from identity.adapters.otp_repository import SqlOtpRepository
from identity.adapters.password_hasher import Argon2PasswordHasher
from identity.adapters.token_signer import RsaTokenSigner
from identity.adapters.user_repository import SqlRefreshTokenRepository, SqlUserRepository
from identity.domain.address import build_home_address
from identity.domain.jobs import JobPublishError
from identity.domain.otp import (
    OtpAttemptsExceededError,
    OtpInvalidError,
    OtpLimitError,
    OtpPurpose,
    OtpService,
)
from identity.domain.session import RefreshTokenReusedError, SessionService
from identity.domain.signup import SignupService
from identity.domain.staff import StaffService
from identity.domain.users import KycStatus, NewUser, Role

FAST = {"time_cost": 1, "memory_cost_kib": 1024, "parallelism": 1}
STRONG = "Pg-signup-2026"


class Clock:
    def __init__(self) -> None:
        self.current = datetime.now(UTC)

    def now(self) -> datetime:
        return self.current


class Jobs:
    def __init__(self) -> None:
        self.sms: list[dict[str, Any]] = []
        self.fail = False

    async def send_sms(self, **kwargs: Any) -> str:
        if self.fail:
            raise JobPublishError("down")
        self.sms.append(kwargs)
        return "1-0"

    async def send_push(self, **kwargs: Any) -> str:  # pragma: no cover - unused here
        return "1-0"

    async def submit_kyc(self, **kwargs: Any) -> str:  # pragma: no cover - unused here
        return "1-0"


@pytest.fixture(scope="module")
def identity_url(postgres: Any) -> str:
    db = postgres.package("identity")
    db.alembic(command.upgrade, "head")
    url: str = db.url("identity_svc")
    return url


@pytest.fixture
async def sessions(identity_url: str) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(identity_url)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


def unique_phone() -> str:
    return "+2015" + str(uuid4().int)[:8]


class Stack:
    def __init__(self, sessions: async_sessionmaker[AsyncSession], key: RSAPrivateKey) -> None:
        self.clock = Clock()
        self.jobs = Jobs()
        self.hasher = Argon2PasswordHasher(**FAST)
        self.users = SqlUserRepository(sessions)
        self.tokens = SqlRefreshTokenRepository(sessions)
        self.otps = SqlOtpRepository(sessions)
        audit = SqlAuditLog(sessions)
        self.sessions = SessionService(
            users=self.users,
            refresh_tokens=self.tokens,
            issuer=RsaTokenSigner(key),
            hasher=self.hasher,
            audit=audit,
            clock=self.clock,
        )
        self.otp = OtpService(
            otps=self.otps, users=self.users, hasher=self.hasher, jobs=self.jobs, clock=self.clock
        )
        self.signup = SignupService(
            otp=self.otp,
            accounts=self.users,
            refresh_tokens=self.tokens,
            sessions=self.sessions,
            hasher=self.hasher,
            audit=audit,
            clock=self.clock,
        )
        self.staff = StaffService(
            staff=self.users, refresh_tokens=self.tokens, audit=audit, clock=self.clock
        )

    def last_code(self) -> str:
        code: str = self.jobs.sms[-1]["params"]["code"]
        return code


@pytest.fixture
def stack(sessions: async_sessionmaker[AsyncSession], rsa_key: RSAPrivateKey) -> Stack:
    return Stack(sessions, rsa_key)


async def test_signup_end_to_end(stack: Stack, sessions: Any) -> None:
    phone = unique_phone()
    issued = await stack.otp.request(phone, OtpPurpose.SIGNUP)

    result = await stack.signup.signup(
        otp_id=issued.otp_id,
        code=stack.last_code(),
        full_name="Pg Citizen",
        phone_number=phone,
        password=STRONG,
    )

    assert result.user.role is Role.CITIZEN
    assert result.user.kyc_status is KycStatus.UNVERIFIED
    async with sessions() as session:
        row = (
            await session.execute(
                text(
                    "SELECT o.consumed_at, o.attempt_count, o.code_hash, u.phone_verified_at "
                    "FROM otp_attempts o JOIN users u ON u.phone_number = o.phone_number "
                    "WHERE o.id = :id"
                ),
                {"id": issued.otp_id},
            )
        ).one()
    assert row.consumed_at is not None
    assert row.attempt_count == 1
    assert row.code_hash.startswith("$argon2id$")
    assert row.phone_verified_at is not None
    assert (await stack.sessions.refresh(result.tokens.refresh_token)).access_token


async def test_limits_use_the_domain_clock_and_rollback_on_publish_failure(stack: Stack) -> None:
    phone = unique_phone()
    stack.jobs.fail = True
    with pytest.raises(JobPublishError):
        await stack.otp.request(phone, OtpPurpose.SIGNUP)
    stack.jobs.fail = False
    await stack.otp.request(phone, OtpPurpose.SIGNUP)  # no row was left behind: no 60 s limit
    with pytest.raises(OtpLimitError):
        await stack.otp.request(phone, OtpPurpose.SIGNUP)
    for _ in range(4):
        stack.clock.current += timedelta(seconds=61)
        await stack.otp.request(phone, OtpPurpose.SIGNUP)
    stack.clock.current += timedelta(seconds=61)
    with pytest.raises(OtpLimitError):  # 6th in the hour
        await stack.otp.request(phone, OtpPurpose.SIGNUP)


async def test_concurrent_requests_for_one_phone_issue_one_code(stack: Stack) -> None:
    phone = unique_phone()
    results = await asyncio.gather(
        *(stack.otp.request(phone, OtpPurpose.SIGNUP) for _ in range(5)), return_exceptions=True
    )
    ok = [r for r in results if not isinstance(r, BaseException)]
    assert len(ok) == 1
    assert all(isinstance(r, OtpLimitError) for r in results if isinstance(r, BaseException))


async def test_parallel_wrong_guesses_never_exceed_five(stack: Stack, sessions: Any) -> None:
    phone = unique_phone()
    issued = await stack.otp.request(phone, OtpPurpose.SIGNUP)
    code = stack.last_code()
    bad = f"{(int(code) + 1) % 1_000_000:06d}"

    async def guess() -> BaseException | None:
        try:
            await stack.otp.verify(issued.otp_id, bad, OtpPurpose.SIGNUP, phone)
        except (OtpInvalidError, OtpAttemptsExceededError) as exc:
            return exc
        return None

    await asyncio.gather(*(guess() for _ in range(12)))
    async with sessions() as session:
        count = await session.scalar(
            text("SELECT attempt_count FROM otp_attempts WHERE id = :id"), {"id": issued.otp_id}
        )
    assert count == 5
    with pytest.raises(OtpAttemptsExceededError):
        await stack.otp.verify(issued.otp_id, code, OtpPurpose.SIGNUP, phone)


async def test_reset_unknown_phone_stores_a_row_and_sends_nothing(stack: Stack) -> None:
    phone = unique_phone()
    issued = await stack.otp.request(phone, OtpPurpose.RESET)
    assert stack.jobs.sms == []
    record = await stack.otps.get(issued.otp_id)
    assert record is not None
    assert record.purpose == "RESET"
    with pytest.raises(OtpLimitError):
        await stack.otp.request(phone, OtpPurpose.RESET)


async def test_password_reset_revokes_tokens(stack: Stack) -> None:
    phone = unique_phone()
    user_id = await stack.users.create(
        NewUser(
            id=None,
            phone_number=phone,
            full_name="Pg Reset",
            password_hash=await stack.hasher.hash("Old-pass-2026"),
            role=Role.CITIZEN,
            kyc_status=KycStatus.UNVERIFIED,
        )
    )
    login = await stack.sessions.login(phone, "Old-pass-2026")
    issued = await stack.otp.request(phone, OtpPurpose.RESET)
    await stack.signup.reset_password(
        otp_id=issued.otp_id, code=stack.last_code(), new_password=STRONG
    )
    with pytest.raises(RefreshTokenReusedError):
        await stack.sessions.refresh(login.tokens.refresh_token)
    assert (await stack.sessions.login(phone, STRONG)).user.id == user_id


async def test_address_round_trip(stack: Stack) -> None:
    user_id = await stack.users.create(
        NewUser(
            id=None,
            phone_number=unique_phone(),
            full_name="Pg Address",
            password_hash="x",
            role=Role.CITIZEN,
            kyc_status=KycStatus.UNVERIFIED,
        )
    )
    address = build_home_address(
        lat=30.0444123,
        lng=31.2357,
        governorate="القاهرة",
        district="قصر النيل",
        street="ميدان التحرير",
        building="12",
        floor=None,
        apartment="4B",
    )
    assert await stack.users.set_home_address(user_id, address)
    user = await stack.users.get_by_id(user_id)
    assert user is not None
    assert user.address == {
        "home": {"lat": 30.044412, "lng": 31.2357},
        "governorate": "القاهرة",
        "district": "قصر النيل",
        "street": "ميدان التحرير",
        "building": "12",
        "floor": None,
        "apartment": "4B",
    }
    assert not await stack.users.set_home_address(uuid4(), address)


async def test_device_tokens(sessions: Any, stack: Stack) -> None:
    repo = DeviceTokenRepository(sessions)
    ids: list[UUID] = []
    for name in ("Pg Dev A", "Pg Dev B"):
        ids.append(
            await stack.users.create(
                NewUser(
                    id=None,
                    phone_number=unique_phone(),
                    full_name=name,
                    password_hash="x",
                    role=Role.CITIZEN,
                    kyc_status=KycStatus.UNVERIFIED,
                )
            )
        )
    a, b = ids
    token = "pg-token-" + uuid4().hex
    await repo.upsert(a, token, "ANDROID")
    assert [t.platform for t in await repo.list_for_user(a)] == ["ANDROID"]
    await repo.upsert(b, token, "IOS")  # moves
    assert await repo.list_for_user(a) == []
    assert [(t.fcm_token, t.platform) for t in await repo.list_for_user(b)] == [(token, "IOS")]
    await repo.delete_for_user(a, token)  # not a's: no-op
    assert len(await repo.list_for_user(b)) == 1
    await repo.delete_for_user(b, token)
    await repo.delete_for_user(b, token)  # idempotent
    assert await repo.list_for_user(b) == []
    await repo.upsert(a, token, "ANDROID")
    await repo.delete_token(token)
    assert await repo.list_for_user(a) == []


async def test_staff_create_list_update(stack: Stack) -> None:
    manager_id = await stack.users.create(
        NewUser(
            id=None,
            phone_number=unique_phone(),
            full_name="Pg Manager",
            password_hash="x",
            role=Role.MANAGER,
            kyc_status=KycStatus.VERIFIED,
        )
    )
    created = [
        await stack.staff.create(
            actor_id=manager_id,
            full_name=f"Pg Worker {i}",
            phone_number=unique_phone(),
            role=Role.WORKER,
        )
        for i in range(3)
    ]
    seen: list[UUID] = []
    cursor = None
    while True:
        page = await stack.staff.list_page(role=Role.WORKER, limit=2, cursor=cursor)
        seen.extend(m.id for m in page.items)
        assert all(m.role is Role.WORKER for m in page.items)
        if page.next_cursor is None:
            break
        cursor = page.next_cursor
    assert {m.id for m in created} <= set(seen)
    assert len(seen) == len(set(seen))

    target = created[0]
    login_hash = await stack.users.get_by_id(target.id)
    assert login_hash is not None
    assert login_hash.password_hash.startswith("!unusable!")
    updated = await stack.staff.update(
        actor_id=manager_id, user_id=target.id, role=Role.DISPATCHER, is_active=False
    )
    assert (updated.role, updated.is_active) == (Role.DISPATCHER, False)
