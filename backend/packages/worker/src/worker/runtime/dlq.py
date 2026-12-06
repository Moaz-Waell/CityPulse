"""Dead-letter streams (D6-7): write, trim after 7 days, list and replay.

A dead letter is the original entry plus :data:`DLQ_FIELDS`. ``error`` is only ever an exception
class name. The original ``data`` is kept for replay, so it may contain personal data: never log
or print it.
"""

from __future__ import annotations

import time
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from redis.asyncio import Redis

from citypulse_common.streams import default_maxlen, dlq

DLQ_FIELDS = ("failed_at", "error", "deliveries", "source_id")
DLQ_MAXLEN = 10_000
DLQ_RETENTION_S = 7 * 24 * 3600
_PAGE = 100


@dataclass(frozen=True, slots=True)
class DeadLetter:
    """Metadata of one dead letter; deliberately without ``data``."""

    id: str
    type: str
    failed_at: str
    error: str
    deliveries: str
    source_id: str


async def dead_letter(
    redis: Redis,
    *,
    stream: str,
    group: str,
    entry_id: str,
    fields: Mapping[str, str],
    error: str,
    deliveries: int,
    delete_source: bool = False,
) -> None:
    """Copy the entry to ``<stream>.dlq`` and ACK the original, in one transaction.

    ``delete_source`` also ``XDEL``s the original in the same ``MULTI``: used when the copy was
    redacted, so the unredacted entry does not stay in the stream."""
    dead: dict[Any, Any] = {
        **fields,
        "failed_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "error": error,
        "deliveries": str(deliveries),
        "source_id": entry_id,
    }
    async with redis.pipeline(transaction=True) as pipe:
        pipe.xadd(dlq(stream), dead, maxlen=DLQ_MAXLEN, approximate=True)
        pipe.xack(stream, group, entry_id)
        if delete_source:
            pipe.xdel(stream, entry_id)
        await pipe.execute()


async def trim_expired(redis: Redis, streams: Iterable[str], *, now: float | None = None) -> int:
    """Drop dead letters older than 7 days; return how many were removed."""
    cutoff_ms = int(((time.time() if now is None else now) - DLQ_RETENTION_S) * 1000)
    removed = 0
    for stream in streams:
        removed += int(await redis.xtrim(dlq(stream), minid=f"{cutoff_ms}-0", approximate=False))
    return removed


async def list_dead(redis: Redis, stream: str) -> list[DeadLetter]:
    found: list[DeadLetter] = []
    start = "-"
    client: Any = redis  # redis-py types replies as broad unions; this client decodes to str
    while page := await client.xrange(dlq(stream), min=start, max="+", count=_PAGE):
        for entry_id, fields in page:
            found.append(
                DeadLetter(
                    id=entry_id,
                    type=fields.get("type", "?"),
                    **{name: fields.get(name, "?") for name in DLQ_FIELDS},
                )
            )
        start = f"({page[-1][0]}"
    return found


async def replay(redis: Redis, stream: str, entry_id: str) -> str | None:
    """Move one dead letter back to ``stream``; return its new id, or ``None`` if it is gone."""
    page: Any = await redis.xrange(dlq(stream), min=entry_id, max=entry_id, count=1)
    if not page:
        return None
    fields: dict[Any, Any] = {k: v for k, v in page[0][1].items() if k not in DLQ_FIELDS}
    async with redis.pipeline(transaction=True) as pipe:
        pipe.xadd(stream, fields, maxlen=default_maxlen(stream), approximate=True)
        pipe.xdel(dlq(stream), entry_id)
        new_id, _deleted = await pipe.execute()
    return str(new_id)


__all__ = [
    "DLQ_FIELDS",
    "DLQ_MAXLEN",
    "DLQ_RETENTION_S",
    "DeadLetter",
    "dead_letter",
    "list_dead",
    "replay",
    "trim_expired",
]
