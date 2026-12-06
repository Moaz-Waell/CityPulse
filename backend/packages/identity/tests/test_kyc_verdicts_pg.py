"""``SqlKycVerdicts`` (worker identity module) against PostgreSQL as ``identity_svc`` (P2-02 R9)."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
from alembic import command
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from identity.adapters.kyc_repository import SqlKycRepository
from identity.adapters.kyc_verdicts import FinishOutcome, SqlKycVerdicts, StoredAttempt
from identity.adapters.user_repository import NewUser, SqlUserRepository
from identity.domain.kyc import KycRecordStatus, KycRejection, KycVerdict, object_keys
from identity.domain.kyc_ports import NewKycRecord
from identity.domain.users import KycStatus, Role


@pytest.fixture(scope="module")
def identity_url(postgres: Any) -> str:
    db = postgres.package("identity")
    db.alembic(command.upgrade, "head")
    url: str = db.url("identity_svc")
    return url


@pytest.fixture
async def engine(identity_url: str) -> AsyncIterator[AsyncEngine]:
    eng = create_async_engine(identity_url)
    yield eng
    await eng.dispose()


async def pending_attempt(engine: AsyncEngine) -> StoredAttempt:
    from sqlalchemy.ext.asyncio import async_sessionmaker

    sessions = async_sessionmaker(engine, expire_on_commit=False)
    user = await SqlUserRepository(sessions).create(
        NewUser(
            id=None,
            phone_number="+2015" + str(uuid4().int)[:8],
            full_name="KYC Verdict Citizen",
            password_hash="x",
            role=Role.CITIZEN,
            kyc_status=KycStatus.UNVERIFIED,
        )
    )
    rid = uuid4()
    keys = object_keys(user, rid)

    async def published() -> None:
        return None

    await SqlKycRepository(sessions).submit(
        NewKycRecord(rid, user, keys["id_front"], keys["id_back"], keys["selfie"],
                     datetime.now(UTC)),
        ip_address=None,
        publish=published,
    )  # fmt: skip
    attempt = await SqlKycVerdicts(engine).get(rid)
    assert attempt is not None
    return attempt


def verified(mac: bytes) -> KycVerdict:
    return KycVerdict(
        KycRecordStatus.VERIFIED,
        None,
        national_id_encrypted=os.urandom(42),
        national_id_hmac=mac,
        ocr_fields_encrypted=os.urandom(60),
        face_match_score=0.512,
        liveness_passed=True,
    )


async def row(engine: AsyncEngine, record: UUID) -> Any:
    async with engine.connect() as conn:
        return (
            await conn.execute(
                text(
                    "SELECT r.status::text AS status, r.national_id_hmac, r.national_id_encrypted,"
                    " r.face_match_score, r.liveness_passed, r.rejection_reason, r.verified_at,"
                    " u.kyc_status::text AS user_status"
                    " FROM kyc_records r JOIN users u ON u.id = r.user_id WHERE r.id = :id"
                ),
                {"id": record},
            )
        ).one()


async def audit_actions(engine: AsyncEngine, record: UUID) -> list[tuple[str, Any]]:
    async with engine.connect() as conn:
        rows = await conn.execute(
            text("SELECT action, details FROM audit_log WHERE target_id = :t ORDER BY id"),
            {"t": str(record)},
        )
        return [(r.action, r.details) for r in rows]


async def test_verified_is_written_once(engine: AsyncEngine) -> None:
    store = SqlKycVerdicts(engine)
    attempt = await pending_attempt(engine)
    mac = os.urandom(32)
    now = datetime.now(UTC)
    assert await store.finish(attempt, verified(mac), now=now) is FinishOutcome.WRITTEN
    r = await row(engine, attempt.id)
    assert (r.status, r.user_status) == ("VERIFIED", "VERIFIED")
    assert bytes(r.national_id_hmac) == mac
    assert len(r.national_id_hmac) == 32
    assert str(r.face_match_score) == "0.512"
    assert r.liveness_passed is True
    assert r.verified_at is not None
    assert await audit_actions(engine, attempt.id) == [
        ("KYC_SUBMITTED", None),
        ("KYC_VERIFIED", None),
    ]
    # redelivery: nothing more is written
    assert await store.finish(attempt, verified(mac), now=now) is FinishOutcome.ALREADY_FINAL
    assert len(await audit_actions(engine, attempt.id)) == 2
    assert await store.hmac_verified_elsewhere(mac, attempt.user_id) is False
    assert await store.hmac_verified_elsewhere(mac, uuid4()) is True


async def test_rejected_keeps_no_hmac(engine: AsyncEngine) -> None:
    attempt = await pending_attempt(engine)
    verdict = KycVerdict(
        KycRecordStatus.REJECTED,
        KycRejection.FACE_MISMATCH,
        national_id_encrypted=os.urandom(42),
        face_match_score=0.2,
        liveness_passed=True,
    )
    assert (
        await SqlKycVerdicts(engine).finish(attempt, verdict, now=datetime.now(UTC))
        is FinishOutcome.WRITTEN
    )
    r = await row(engine, attempt.id)
    assert (r.status, r.user_status, r.rejection_reason) == (
        "REJECTED", "REJECTED", "FACE_MISMATCH",
    )  # fmt: skip
    assert r.national_id_hmac is None
    assert r.verified_at is None
    assert r.national_id_encrypted is not None
    assert (await audit_actions(engine, attempt.id))[-1] == (
        "KYC_REJECTED",
        {"rejection_code": "FACE_MISMATCH"},
    )


async def test_unique_index_race_is_duplicate(engine: AsyncEngine) -> None:
    store = SqlKycVerdicts(engine)
    mac = os.urandom(32)
    first, second = await pending_attempt(engine), await pending_attempt(engine)
    assert await store.finish(first, verified(mac), now=datetime.now(UTC)) is (
        FinishOutcome.WRITTEN
    )
    # second skipped the pre-check (race): the partial unique index fires
    assert await store.finish(second, verified(mac), now=datetime.now(UTC)) is (
        FinishOutcome.DUPLICATE
    )
    r = await row(engine, second.id)
    assert (r.status, r.user_status) == ("PENDING", "PENDING")  # rolled back
    assert len(await audit_actions(engine, second.id)) == 1
