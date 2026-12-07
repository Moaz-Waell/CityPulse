"""Identity Job Publisher (SAD Table 4.8; task P2-01 R7): jobs on Redis Streams.

Envelope ``producer = identity``; ``trace_id`` = the current request's ``X-Request-ID`` (read
from the tracing context by :class:`~citypulse_common.streams.Envelope`). ``params`` of an OTP
message hold the code: it exists only in this stream entry (the worker ``XDEL``s it, D6-8) and is
never logged here.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from redis.exceptions import RedisError

from citypulse_common.streams import KYC_VERIFY, NOTIFY_OUTBOUND, Envelope, StreamWriter, publish
from identity.domain.jobs import JobPublishError, KycKeys, Liveness

PRODUCER = "identity"
NOTIFY_SMS = "notify.sms"
NOTIFY_PUSH = "notify.push"
KYC_SUBMITTED = "kyc.submitted"


def _iso(value: datetime) -> str:
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


class RedisJobPublisher:
    """Implements ``identity.domain.jobs.Jobs``."""

    def __init__(self, redis: StreamWriter) -> None:
        self._redis = redis

    async def _publish(self, stream: str, type_: str, data: dict[str, Any]) -> str:
        try:
            return await publish(
                self._redis, stream, Envelope(type=type_, producer=PRODUCER, data=data)
            )
        except (RedisError, OSError) as exc:
            raise JobPublishError(f"could not publish {type_} to {stream}") from exc

    async def send_sms(
        self,
        *,
        template: str,
        params: Mapping[str, Any],
        dedupe_key: str,
        phone_number: str | None = None,
        user_id: UUID | None = None,
    ) -> str:
        if (phone_number is None) == (user_id is None):
            raise ValueError("send_sms needs exactly one of phone_number or user_id")
        to: dict[str, str]
        if phone_number is not None:
            to = {"phone_number": phone_number}
        else:
            to = {"user_id": str(user_id)}
        return await self._publish(
            NOTIFY_OUTBOUND,
            NOTIFY_SMS,
            {"to": to, "template": template, "params": dict(params), "dedupe_key": dedupe_key},
        )

    async def send_push(
        self,
        *,
        user_id: UUID,
        template: str,
        params: Mapping[str, Any],
        deep_link: str | None = None,
        dedupe_key: str,
    ) -> str:
        return await self._publish(
            NOTIFY_OUTBOUND,
            NOTIFY_PUSH,
            {
                "user_id": str(user_id),
                "template": template,
                "params": dict(params),
                "deep_link": deep_link,
                "dedupe_key": dedupe_key,
            },
        )

    async def submit_kyc(
        self,
        *,
        kyc_record_id: UUID,
        user_id: UUID,
        keys: KycKeys,
        liveness: Liveness,
        submitted_at: datetime,
    ) -> str:
        return await self._publish(
            KYC_VERIFY,
            KYC_SUBMITTED,
            {
                "kyc_record_id": str(kyc_record_id),
                "user_id": str(user_id),
                "keys": {
                    "id_front": keys["id_front"],
                    "id_back": keys["id_back"],
                    "selfie": keys["selfie"],
                },
                "liveness": {
                    "challenge": liveness["challenge"],
                    "completed_at": liveness["completed_at"],
                },
                "submitted_at": _iso(submitted_at),
            },
        )
