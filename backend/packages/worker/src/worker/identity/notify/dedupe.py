"""Notify dedupe (architecture.md §15): ``identity:notify:{dedupe_key}``, 24 h.

Checked with ``EXISTS`` before sending; set with ``SET … NX EX 86400`` only **after** a
successful send, so a failed send is retried and a redelivered success is not sent twice.
"""

from __future__ import annotations

from typing import Final

from redis.asyncio import Redis

PREFIX: Final = "identity:notify:"
TTL_S: Final = 86_400


def dedupe_key(key: str) -> str:
    return f"{PREFIX}{key}"


async def already_sent(redis: Redis, key: str) -> bool:
    return bool(await redis.exists(dedupe_key(key)))


async def mark_sent(redis: Redis, key: str) -> None:
    await redis.set(dedupe_key(key), "1", nx=True, ex=TTL_S)


__all__ = ["PREFIX", "TTL_S", "already_sent", "dedupe_key", "mark_sent"]
