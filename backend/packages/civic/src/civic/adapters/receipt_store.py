"""``civic:receipt:{receipt_id}`` in Redis (architecture.md §4.4, §17).

Hash fields: ``status``, ``reporter_id``, ``ticket_id``, ``failure_code``, ``created_at``,
``updated_at`` (UTC ISO 8601 with ``Z``). TTL 24 h, reset on every change. The ``QUEUED``
receipt is created by the atomic intake script of ``POST /tickets``, not here. Every ``mark_*``
runs ``HSET`` (+ ``HDEL`` of the field that no longer applies) and ``EXPIRE`` in one
``MULTI … EXEC``; a receipt that already expired is re-created, so a slow backlog still ends with
a readable result.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from redis.asyncio import Redis

from civic.domain.receipts import RECEIPT_TTL_S, Receipt, ReceiptStatus

KEY_PREFIX = "civic:receipt:"


def receipt_key(receipt_id: UUID) -> str:
    return f"{KEY_PREFIX}{receipt_id}"


def iso_z(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _text(value: Any) -> str:
    return value.decode() if isinstance(value, bytes) else str(value)


def _uuid_or_none(value: str | None) -> UUID | None:
    return UUID(value) if value else None


def _moment_or_none(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


class RedisReceiptStore:
    """:class:`civic.domain.ports.ReceiptStore` on Redis."""

    def __init__(self, redis: Redis, *, clock: Callable[[], datetime] | None = None) -> None:
        self._redis = redis
        self._clock = clock or (lambda: datetime.now(UTC))

    async def get(self, receipt_id: UUID) -> Receipt | None:
        raw: Any = await self._redis.hgetall(receipt_key(receipt_id))
        if not raw:
            return None
        fields = {_text(k): _text(v) for k, v in raw.items()}
        return Receipt(
            receipt_id=receipt_id,
            status=ReceiptStatus(fields["status"]),
            reporter_id=_uuid_or_none(fields.get("reporter_id")),
            ticket_id=_uuid_or_none(fields.get("ticket_id")),
            failure_code=fields.get("failure_code") or None,
            created_at=_moment_or_none(fields.get("created_at")),
            updated_at=_moment_or_none(fields.get("updated_at")),
        )

    async def mark_accepted(self, receipt_id: UUID, ticket_id: UUID) -> None:
        await self._mark(receipt_id, ReceiptStatus.ACCEPTED, {"ticket_id": str(ticket_id)})

    async def mark_merged(self, receipt_id: UUID, ticket_id: UUID) -> None:
        await self._mark(receipt_id, ReceiptStatus.MERGED, {"ticket_id": str(ticket_id)})

    async def mark_failed(self, receipt_id: UUID, failure_code: str) -> None:
        await self._mark(receipt_id, ReceiptStatus.FAILED, {"failure_code": failure_code})

    async def _mark(self, receipt_id: UUID, status: ReceiptStatus, extra: dict[str, str]) -> None:
        key = receipt_key(receipt_id)
        now = iso_z(self._clock())
        stale = "failure_code" if "ticket_id" in extra else "ticket_id"
        mapping: dict[str | bytes, str] = {"status": status.value, "updated_at": now}
        mapping.update(extra)
        async with self._redis.pipeline(transaction=True) as pipe:
            pipe.hset(key, mapping=mapping)  # type: ignore[arg-type]
            pipe.hsetnx(key, "created_at", now)  # only when the receipt expired and is re-created
            pipe.hdel(key, stale)
            pipe.expire(key, RECEIPT_TTL_S)
            await pipe.execute()
