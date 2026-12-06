"""``SqlKycRepository`` against PostgreSQL as ``identity_svc`` (P2-02 R3, R4, R12).

Shared ``postgres`` fixture (``tests/support/pg_harness.py``; skips without Docker on a laptop).
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
from alembic import command
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from identity.adapters.kyc_repository import SqlKycRepository
from identity.adapters.user_repository import NewUser, SqlUserRepository
from identity.domain.kyc import object_keys
from identity.domain.kyc_ports import NewKycRecord, SubmitOutcome
from identity.domain.users import KycStatus, Role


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


async def citizen(
    sessions: async_sessionmaker[AsyncSession], kyc: KycStatus = KycStatus.UNVERIFIED
) -> UUID:
    return await SqlUserRepository(sessions).create(
        NewUser(
            id=None,
            phone_number="+2015" + str(uuid4().int)[:8],
            full_name="KYC PG Citizen",
            password_hash="x",
            role=Role.CITIZEN,
            kyc_status=kyc,
        )
    )


def record(user_id: UUID, record_id: UUID | None = None) -> NewKycRecord:
    rid = record_id or uuid4()
    keys = object_keys(user_id, rid)
    return NewKycRecord(
        id=rid,
        user_id=user_id,
        id_front_key=keys["id_front"],
        id_back_key=keys["id_back"],
        selfie_key=keys["selfie"],
        submitted_at=datetime.now(UTC),
    )


async def published() -> None:
    return None


async def scalar(sessions: async_sessionmaker[AsyncSession], sql: str, **params: Any) -> Any:
    async with sessions() as session:
        return (await session.execute(text(sql), params)).scalar()


async def test_submit_writes_record_status_and_audit(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    repo = SqlKycRepository(sessions)
    user = await citizen(sessions)
    rec = record(user)
    assert await repo.submit(rec, ip_address="10.0.0.5", publish=published) is (
        SubmitOutcome.SUBMITTED
    )
    assert await repo.owner_of(rec.id) == user
    row = await repo.status(user)
    assert row is not None
    assert row.status is KycStatus.PENDING
    assert row.latest_rejection_reason is None
    assert await scalar(sessions, "SELECT status::text FROM kyc_records WHERE id=:i", i=rec.id) == (
        "PENDING"
    )
    audits = await scalar(
        sessions,
        "SELECT count(*) FROM audit_log WHERE action='KYC_SUBMITTED' AND target_id=:t "
        "AND details IS NULL",
        t=str(rec.id),
    )
    assert audits == 1


async def test_publish_failure_writes_nothing(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    repo = SqlKycRepository(sessions)
    user = await citizen(sessions)
    rec = record(user)

    async def boom() -> None:
        raise ConnectionError("redis down")

    with pytest.raises(ConnectionError):
        await repo.submit(rec, ip_address=None, publish=boom)
    assert await repo.owner_of(rec.id) is None
    row = await repo.status(user)
    assert row is not None
    assert row.status is KycStatus.UNVERIFIED
    assert (
        await scalar(sessions, "SELECT count(*) FROM audit_log WHERE target_id=:t", t=str(rec.id))
        == 0
    )


@pytest.mark.parametrize("status", [KycStatus.PENDING, KycStatus.VERIFIED])
async def test_status_conflict_writes_nothing(
    sessions: async_sessionmaker[AsyncSession], status: KycStatus
) -> None:
    repo = SqlKycRepository(sessions)
    user = await citizen(sessions, status)
    rec = record(user)
    assert await repo.submit(rec, ip_address=None, publish=published) is (
        SubmitOutcome.STATUS_CONFLICT
    )
    assert await repo.owner_of(rec.id) is None


async def test_concurrent_submits_only_one_wins(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    repo = SqlKycRepository(sessions)
    user = await citizen(sessions)
    outcomes = await asyncio.gather(
        repo.submit(record(user), ip_address=None, publish=published),
        repo.submit(record(user), ip_address=None, publish=published),
    )
    assert sorted(outcomes) == sorted([SubmitOutcome.SUBMITTED, SubmitOutcome.STATUS_CONFLICT])


async def test_pk_clash_is_record_id_taken(sessions: async_sessionmaker[AsyncSession]) -> None:
    repo = SqlKycRepository(sessions)
    first = await citizen(sessions)
    rec = record(first)
    assert await repo.submit(rec, ip_address=None, publish=published) is SubmitOutcome.SUBMITTED
    second = await citizen(sessions)
    clash = record(second, rec.id)
    assert await repo.submit(clash, ip_address=None, publish=published) is (
        SubmitOutcome.RECORD_ID_TAKEN
    )
    row = await repo.status(second)
    assert row is not None
    assert row.status is KycStatus.UNVERIFIED  # rolled back


async def test_status_reports_latest_rejection(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    repo = SqlKycRepository(sessions)
    user = await citizen(sessions)
    rec = record(user)
    await repo.submit(rec, ip_address=None, publish=published)
    # identity_svc may update kyc_records (the worker's identity module uses the same login).
    async with sessions.begin() as session:
        await session.execute(
            text(
                "UPDATE kyc_records SET status='REJECTED', rejection_reason='ID_UNREADABLE' "
                "WHERE id=:i"
            ),
            {"i": rec.id},
        )
        await session.execute(
            text("UPDATE users SET kyc_status='REJECTED' WHERE id=:u"), {"u": user}
        )
    row = await repo.status(user)
    assert row is not None
    assert row.status is KycStatus.REJECTED
    assert row.latest_rejection_reason == "ID_UNREADABLE"
    assert await repo.status(uuid4()) is None
