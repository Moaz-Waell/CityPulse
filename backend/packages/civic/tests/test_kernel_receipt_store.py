"""P3-01 R0: ``RedisReceiptStore`` on a real Redis (the session container of conftest)."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from redis.asyncio import Redis

from civic.adapters.receipt_store import RedisReceiptStore, receipt_key
from civic.domain.ports import ReceiptStore
from civic.domain.receipts import (
    INTAKE_FAILED,
    MEDIA_MISSING,
    RECEIPT_TTL_S,
    Receipt,
    ReceiptStatus,
)

REPORTER = UUID("abcdef11-2222-4333-8444-555555555555")
CREATED = "2026-12-07T10:00:00Z"
LATER = datetime(2026, 12, 7, 10, 5, tzinfo=UTC)


def store(redis: Redis) -> RedisReceiptStore:
    return RedisReceiptStore(redis, clock=lambda: LATER)


async def queued(redis: Redis) -> UUID:
    """A receipt as the intake script writes it (QUEUED, 24 h)."""
    receipt_id = uuid4()
    key = receipt_key(receipt_id)
    await redis.hset(
        key,
        mapping={
            "status": "QUEUED",
            "reporter_id": str(REPORTER),
            "created_at": CREATED,
            "updated_at": CREATED,
        },
    )
    await redis.expire(key, RECEIPT_TTL_S)
    return receipt_id


def test_is_a_receipt_store(redis: Redis) -> None:
    _: ReceiptStore = store(redis)


async def test_get_unknown_is_none(redis: Redis) -> None:
    assert await store(redis).get(uuid4()) is None


async def test_get_queued(redis: Redis) -> None:
    receipt_id = await queued(redis)
    assert await store(redis).get(receipt_id) == Receipt(
        receipt_id=receipt_id,
        status=ReceiptStatus.QUEUED,
        reporter_id=REPORTER,
        ticket_id=None,
        failure_code=None,
        created_at=datetime(2026, 12, 7, 10, 0, tzinfo=UTC),
        updated_at=datetime(2026, 12, 7, 10, 0, tzinfo=UTC),
    )


async def test_mark_accepted_and_merged_reset_the_ttl(redis: Redis) -> None:
    receipts = store(redis)
    for mark, status in (
        (receipts.mark_accepted, ReceiptStatus.ACCEPTED),
        (receipts.mark_merged, ReceiptStatus.MERGED),
    ):
        receipt_id = await queued(redis)
        await redis.expire(receipt_key(receipt_id), 60)
        ticket_id = uuid4()
        await mark(receipt_id, ticket_id)
        got = await receipts.get(receipt_id)
        assert got is not None
        assert (got.status, got.ticket_id, got.failure_code) == (status, ticket_id, None)
        assert got.reporter_id == REPORTER
        assert got.created_at == datetime(2026, 12, 7, 10, 0, tzinfo=UTC)  # kept
        assert got.updated_at == LATER
        assert RECEIPT_TTL_S - 5 <= await redis.ttl(receipt_key(receipt_id)) <= RECEIPT_TTL_S


async def test_mark_failed_sets_the_code_and_drops_a_ticket(redis: Redis) -> None:
    receipts = store(redis)
    receipt_id = await queued(redis)
    await receipts.mark_accepted(receipt_id, uuid4())
    await receipts.mark_failed(receipt_id, INTAKE_FAILED)
    got = await receipts.get(receipt_id)
    assert got is not None
    assert (got.status, got.ticket_id, got.failure_code) == (
        ReceiptStatus.FAILED,
        None,
        INTAKE_FAILED,
    )
    assert await redis.ttl(receipt_key(receipt_id)) > RECEIPT_TTL_S - 5


async def test_an_expired_receipt_is_recreated(redis: Redis) -> None:
    receipts = store(redis)
    receipt_id = uuid4()  # nothing in Redis: the QUEUED receipt expired during a long backlog
    await receipts.mark_failed(receipt_id, MEDIA_MISSING)
    got = await receipts.get(receipt_id)
    assert got is not None
    assert got.status is ReceiptStatus.FAILED
    assert got.failure_code == MEDIA_MISSING
    assert got.reporter_id is None
    assert got.created_at == got.updated_at == LATER
    assert await redis.ttl(receipt_key(receipt_id)) > RECEIPT_TTL_S - 5
