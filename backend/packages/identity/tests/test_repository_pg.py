"""PostgreSQL adapters + session use cases end to end, as ``identity_svc`` (task P1-03 R3, R6).

Uses the shared ``postgres`` fixture of ``tests/support/pg_harness.py`` (skips without Docker on a
laptop, fails in CI) with ``identity_db`` migrated to head by the real Alembic revisions.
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
from identity.adapters.password_hasher import Argon2PasswordHasher
from identity.adapters.token_signer import RsaTokenSigner
from identity.adapters.user_repository import (
    NewUser,
    PhoneAlreadyRegisteredError,
    SqlRefreshTokenRepository,
    SqlUserRepository,
)
from identity.domain.ports import RotationStatus
from identity.domain.session import (
    AccountDisabledError,
    InvalidCredentialsError,
    RefreshTokenExpiredError,
    RefreshTokenReusedError,
    SessionService,
    hash_refresh_token,
)
from identity.domain.users import KycStatus, Role

PASSWORD = "Pg-test-pass-2026"
# Cheap Argon2id parameters for tests only (production uses the RFC 9106 low-memory profile).
FAST = {"time_cost": 1, "memory_cost_kib": 1024, "parallelism": 1}


class Clock:
    def __init__(self) -> None:
        self.current = datetime.now(UTC)

    def now(self) -> datetime:
        return self.current


@pytest.fixture(scope="module")
def identity_url(postgres: Any) -> str:
    db = postgres.package("identity")
    db.alembic(command.upgrade, "head")
    url: str = db.url("identity_svc")  # the runtime login: DML only
    return url


@pytest.fixture
async def sessions(identity_url: str) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(identity_url)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


@pytest.fixture
def hasher() -> Argon2PasswordHasher:
    return Argon2PasswordHasher(**FAST)


def unique_phone() -> str:
    # +2015 + 8 random digits: never collides with the +2010000000NN seed users.
    return "+2015" + str(uuid4().int)[:8]


async def new_user(
    sessions: async_sessionmaker[AsyncSession],
    hasher: Argon2PasswordHasher,
    *,
    role: Role = Role.DISPATCHER,
) -> tuple[UUID, str]:
    phone = unique_phone()
    user_id = await SqlUserRepository(sessions).create(
        NewUser(
            id=None,
            phone_number=phone,
            full_name="PG Test User",
            password_hash=await hasher.hash(PASSWORD),
            role=role,
            kyc_status=KycStatus.VERIFIED,
        )
    )
    return user_id, phone


def service(
    sessions: async_sessionmaker[AsyncSession],
    hasher: Argon2PasswordHasher,
    key: RSAPrivateKey,
    clock: Clock | None = None,
) -> SessionService:
    return SessionService(
        users=SqlUserRepository(sessions),
        refresh_tokens=SqlRefreshTokenRepository(sessions),
        issuer=RsaTokenSigner(key),
        hasher=hasher,
        audit=SqlAuditLog(sessions),
        clock=clock or Clock(),
    )


async def scalar(sessions: async_sessionmaker[AsyncSession], sql: str, **params: Any) -> Any:
    async with sessions() as s:
        return (await s.execute(text(sql), params)).scalar()


async def test_login_refresh_reuse_against_postgres(
    sessions: async_sessionmaker[AsyncSession], hasher: Argon2PasswordHasher, rsa_key: RSAPrivateKey
) -> None:
    user_id, phone = await new_user(sessions, hasher)
    svc = service(sessions, hasher, rsa_key)

    first = await svc.login("0" + phone[3:], PASSWORD, ip_address="172.18.0.5")
    stored = await scalar(
        sessions,
        "SELECT count(*) FROM refresh_tokens WHERE user_id = :u AND token_hash = :h",
        u=user_id,
        h=hash_refresh_token(first.tokens.refresh_token),
    )
    assert stored == 1
    plain = await scalar(
        sessions,
        "SELECT count(*) FROM refresh_tokens WHERE token_hash = :t",
        t=first.tokens.refresh_token,
    )
    assert plain == 0  # only the SHA-256 is stored

    second = await svc.refresh(first.tokens.refresh_token)
    active = "SELECT count(*) FROM refresh_tokens WHERE user_id = :u AND revoked_at IS NULL"
    assert await scalar(sessions, active, u=user_id) == 1

    with pytest.raises(RefreshTokenReusedError):
        await svc.refresh(first.tokens.refresh_token)
    assert await scalar(sessions, active, u=user_id) == 0  # reuse revoked all, and committed
    with pytest.raises(RefreshTokenReusedError):
        await svc.refresh(second.refresh_token)


async def test_failed_login_audit_row_is_committed(
    sessions: async_sessionmaker[AsyncSession], hasher: Argon2PasswordHasher, rsa_key: RSAPrivateKey
) -> None:
    user_id, phone = await new_user(sessions, hasher)
    svc = service(sessions, hasher, rsa_key)
    with pytest.raises(InvalidCredentialsError):
        await svc.login(phone, "wrong-password-1", ip_address="10.1.2.3")
    async with sessions() as s:
        row = (
            await s.execute(
                text(
                    "SELECT action, target_type, host(ip_address) AS ip, details FROM audit_log "
                    "WHERE actor_id = :u ORDER BY id DESC LIMIT 1"
                ),
                {"u": user_id},
            )
        ).one()
    assert (row.action, row.target_type, row.ip) == ("LOGIN_FAILED", "user", "10.1.2.3")
    assert row.details["reason"] == "WRONG_PASSWORD"
    assert phone not in str(row.details)
    assert "wrong-password-1" not in str(row.details)


async def test_disabled_user_cannot_login_or_refresh(
    sessions: async_sessionmaker[AsyncSession], hasher: Argon2PasswordHasher, rsa_key: RSAPrivateKey
) -> None:
    user_id, phone = await new_user(sessions, hasher)
    svc = service(sessions, hasher, rsa_key)
    tokens = (await svc.login(phone, PASSWORD)).tokens
    async with sessions.begin() as s:
        await s.execute(text("UPDATE users SET is_active = false WHERE id = :u"), {"u": user_id})
    with pytest.raises(AccountDisabledError):
        await svc.refresh(tokens.refresh_token)
    with pytest.raises(AccountDisabledError):
        await svc.login(phone, PASSWORD)


async def test_expired_refresh_token(
    sessions: async_sessionmaker[AsyncSession], hasher: Argon2PasswordHasher, rsa_key: RSAPrivateKey
) -> None:
    _, phone = await new_user(sessions, hasher)
    clock = Clock()
    svc = service(sessions, hasher, rsa_key, clock)
    tokens = (await svc.login(phone, PASSWORD)).tokens
    clock.current += timedelta(days=30, seconds=1)
    with pytest.raises(RefreshTokenExpiredError):
        await svc.refresh(tokens.refresh_token)


async def test_concurrent_refresh_with_one_token_has_one_winner(
    sessions: async_sessionmaker[AsyncSession], hasher: Argon2PasswordHasher
) -> None:
    user_id, _ = await new_user(sessions, hasher)
    repo = SqlRefreshTokenRepository(sessions)
    now = datetime.now(UTC)
    await repo.add(user_id, "a" * 64, now + timedelta(days=30))
    results = await asyncio.gather(
        *(repo.rotate("a" * 64, f"{i:064d}", now + timedelta(days=30), now) for i in range(5))
    )
    statuses = sorted(r.status for r in results)
    assert statuses.count(RotationStatus.ROTATED) == 1
    assert statuses.count(RotationStatus.REVOKED) == 4


async def test_create_rejects_duplicate_phone(
    sessions: async_sessionmaker[AsyncSession], hasher: Argon2PasswordHasher
) -> None:
    _, phone = await new_user(sessions, hasher)
    with pytest.raises(PhoneAlreadyRegisteredError):
        await SqlUserRepository(sessions).create(
            NewUser(None, phone, "Dup", "x", Role.WORKER, KycStatus.VERIFIED)
        )


async def test_revoke_is_owner_scoped(
    sessions: async_sessionmaker[AsyncSession], hasher: Argon2PasswordHasher
) -> None:
    owner, _ = await new_user(sessions, hasher)
    other, _ = await new_user(sessions, hasher)
    repo = SqlRefreshTokenRepository(sessions)
    now = datetime.now(UTC)
    token_hash = uuid4().hex * 2
    await repo.add(owner, token_hash, now + timedelta(days=1))
    await repo.revoke(other, token_hash, now)
    assert (
        await repo.rotate(token_hash, uuid4().hex * 2, now, now)
    ).status is RotationStatus.ROTATED
