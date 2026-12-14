"""Atomic intake on Redis: idempotency claim + ``QUEUED`` receipt + ``XADD civic.intake``.

One Lua script (architecture.md §17, D6-10, D7-1 style), run with ``EVALSHA`` (loaded at start,
best effort) and ``EVAL`` when the server answers ``NOSCRIPT``. ``KEYS``:
``civic:idem:{sub}:{key}``, ``civic:receipt:{receipt_id}``, ``civic.intake``. Return values:

* ``{"new", receipt_id}``: key claimed (``{receipt_id, body_hash}``, 24 h), receipt ``QUEUED``
  (24 h), one stream entry added (``MAXLEN ~ 100000``);
* ``{"replay", first_receipt_id}``: same key + same body hash, nothing written;
* ``{"reused", ""}``: same key + another body hash, nothing written.

The ``#!lua`` shebang makes Redis treat the script as a write script, so it is refused up front
(not half-run) when Redis is out of memory; ``XADD`` comes first anyway. Any Redis error →
:class:`IntakeQueueError` (the API answers ``503 INTAKE_UNAVAILABLE``) and marks the shared
:class:`RedisHealth` memo down; while it is down the script is not sent at all, so a stopped
Redis answers in milliseconds after the first failure (P3-06).
"""

from __future__ import annotations

import logging
from typing import Any
from uuid import UUID

from redis.asyncio import Redis
from redis.exceptions import NoScriptError, RedisError

from citypulse_common.idempotency import IDEMPOTENCY_TTL_S, IdempotencyRecord
from citypulse_common.streams import Envelope
from civic.adapters.receipt_store import RedisReceiptStore, iso_z, receipt_key
from civic.adapters.redis_health import RedisHealth
from civic.domain.intake import (
    MESSAGE_TYPE,
    PRODUCER,
    STREAM,
    STREAM_MAXLEN,
    VERSION,
    IntakeMessage,
)
from civic.domain.intake_service import EnqueueOutcome, EnqueueResult, IntakeQueueError
from civic.domain.receipts import Receipt

logger = logging.getLogger("civic.intake")

IDEM_PREFIX = "civic:idem:"
#: Field name of the resource id in the stored idempotency record (architecture.md §4.4).
IDEM_ID_FIELD = "receipt_id"

INTAKE_SCRIPT = """#!lua
local claimed = redis.call('GET', KEYS[1])
if claimed then
  local record = cjson.decode(claimed)
  if record['body_hash'] == ARGV[1] then
    return {'replay', record['receipt_id']}
  end
  return {'reused', ''}
end
redis.call('XADD', KEYS[3], 'MAXLEN', '~', ARGV[5], '*', unpack(ARGV, 8))
redis.call('SET', KEYS[1], ARGV[2], 'EX', ARGV[4])
redis.call('HSET', KEYS[2], 'status', 'QUEUED', 'reporter_id', ARGV[3],
           'created_at', ARGV[6], 'updated_at', ARGV[6])
redis.call('EXPIRE', KEYS[2], ARGV[4])
return {'new', ARGV[7]}
"""


def idem_key(user_id: UUID, idempotency_key: UUID) -> str:
    """``civic:idem:{sub}:{key}``; ``key`` in canonical lower-case UUID form."""
    return f"{IDEM_PREFIX}{user_id}:{UUID(str(idempotency_key))}"


def _text(value: Any) -> str:
    return value.decode() if isinstance(value, bytes) else str(value)


class RedisIntakeQueue:
    """:class:`civic.domain.intake_service.IntakeQueue` on Redis."""

    def __init__(self, redis: Redis, *, health: RedisHealth | None = None) -> None:
        self._redis = redis
        self._health = health or RedisHealth()
        self._sha: str | None = None

    async def load(self) -> None:
        """``SCRIPT LOAD`` at start-up; best effort (Redis may still be starting)."""
        try:
            self._sha = _text(await self._redis.script_load(INTAKE_SCRIPT))
        except RedisError:
            logger.warning("intake script not loaded at start; it will be sent with EVAL")

    async def enqueue(
        self,
        *,
        user_id: UUID,
        idempotency_key: UUID,
        body_hash: str,
        message: IntakeMessage,
    ) -> EnqueueResult:
        if self._health.is_down():
            raise IntakeQueueError("redis marked down")
        # Built before we know whether the key is new; on "replay"/"reused" it is discarded.
        envelope = Envelope(type=MESSAGE_TYPE, producer=PRODUCER, v=VERSION, data=message.to_data())
        fields: list[str] = []
        for name, value in envelope.to_fields().items():
            fields += [name, value]
        record = IdempotencyRecord(resource_id=str(message.receipt_id), body_hash=body_hash)
        keys = [
            idem_key(user_id, idempotency_key),
            receipt_key(message.receipt_id),
            STREAM,
        ]
        # One TTL serves both keys: IDEMPOTENCY_TTL_S == RECEIPT_TTL_S == 24 h.
        args: list[str | int] = [
            body_hash,
            record.dumps(IDEM_ID_FIELD),
            str(user_id),
            IDEMPOTENCY_TTL_S,
            STREAM_MAXLEN,
            iso_z(message.submitted_at),
            str(message.receipt_id),
            *fields,
        ]
        attempt = self._health.attempt()
        try:
            reply = await self._run(keys, args)
        except RedisError as exc:
            self._health.mark_down(attempt)
            raise IntakeQueueError(type(exc).__name__) from None
        outcome = EnqueueOutcome(_text(reply[0]))
        receipt = _text(reply[1]) if len(reply) > 1 else ""
        return EnqueueResult(outcome=outcome, receipt_id=UUID(receipt) if receipt else None)

    async def _run(self, keys: list[str], args: list[str | int]) -> Any:
        if self._sha is not None:
            try:
                return await self._redis.evalsha(self._sha, len(keys), *keys, *args)
            except NoScriptError:
                self._sha = None  # server restarted or flushed its script cache
        return await self._redis.eval(INTAKE_SCRIPT, len(keys), *keys, *args)


class ApiReceiptReader:
    """Receipt reads for ``GET /receipts/{id}``: Redis errors → :class:`IntakeQueueError`."""

    def __init__(self, store: RedisReceiptStore) -> None:
        self._store = store

    async def get(self, receipt_id: UUID) -> Receipt | None:
        try:
            return await self._store.get(receipt_id)
        except RedisError as exc:
            raise IntakeQueueError(type(exc).__name__) from None
