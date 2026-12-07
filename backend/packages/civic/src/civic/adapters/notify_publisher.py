"""``notify.push`` v1 producer ``civic`` (SAD Table 4.8, architecture.md §15, §17).

The worker's notify consumer renders the template and finds the user's devices. Params hold
only ``ticket_ref`` / ``ticket_id`` / ``failure_code`` (never a phone number). A Redis error is
raised: the intake handler must not ACK a message whose push was not queued.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Final
from uuid import UUID

from citypulse_common.streams import NOTIFY_OUTBOUND, Envelope, StreamWriter, publish

PRODUCER: Final = "civic"
NOTIFY_PUSH: Final = "notify.push"


class RedisCivicNotifier:
    """:class:`civic.domain.dedup.CivicNotifier` on ``notify.outbound``."""

    def __init__(self, redis: StreamWriter) -> None:
        self._redis = redis

    async def push(
        self,
        *,
        user_id: UUID,
        template: str,
        params: Mapping[str, str],
        deep_link: str,
        dedupe_key: str,
    ) -> None:
        data = {
            "user_id": str(user_id),
            "template": template,
            "params": dict(params),
            "deep_link": deep_link,
            "dedupe_key": dedupe_key,
        }
        await publish(
            self._redis, NOTIFY_OUTBOUND, Envelope(type=NOTIFY_PUSH, producer=PRODUCER, data=data)
        )


__all__ = ["NOTIFY_PUSH", "PRODUCER", "RedisCivicNotifier"]
