"""Job Publisher envelope shapes (task P2-01 R7, R10; SAD Table 4.8)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
from redis.exceptions import ConnectionError as RedisConnectionError

from citypulse_common.streams import Envelope
from citypulse_common.tracing import set_trace_id
from identity.adapters.job_publisher import RedisJobPublisher
from identity.domain.jobs import JobPublishError


class RecordingRedis:
    def __init__(self, fail: bool = False) -> None:
        self.entries: list[tuple[str, dict[str, str], int | None]] = []
        self.fail = fail

    async def xadd(
        self,
        name: str,
        fields: dict[Any, Any],
        *,
        maxlen: int | None = None,
        approximate: bool = True,
    ) -> bytes:
        if self.fail:
            raise RedisConnectionError("down")
        self.entries.append((name, fields, maxlen))
        return f"{len(self.entries)}-0".encode()


@pytest.fixture(autouse=True)
def trace() -> Any:
    set_trace_id("req-abc123")
    yield
    set_trace_id(None)


async def test_send_sms_by_phone_envelope() -> None:
    redis = RecordingRedis()
    entry = await RedisJobPublisher(redis).send_sms(
        phone_number="+201000000099",
        template="OTP_SIGNUP",
        params={"code": "123456", "expires_in_min": 5},
        dedupe_key="otp-1",
    )
    assert entry == "1-0"
    stream, fields, maxlen = redis.entries[0]
    assert stream == "notify.outbound"
    assert maxlen == 10_000
    envelope = Envelope.from_fields(fields)
    assert envelope.type == "notify.sms"
    assert envelope.v == 1
    assert envelope.producer == "identity"
    assert envelope.trace_id == "req-abc123"  # the request's X-Request-ID
    assert envelope.data == {
        "to": {"phone_number": "+201000000099"},
        "template": "OTP_SIGNUP",
        "params": {"code": "123456", "expires_in_min": 5},
        "dedupe_key": "otp-1",
    }
    assert set(fields) == {"type", "v", "producer", "trace_id", "occurred_at", "data"}


async def test_send_sms_by_user_and_exactly_one_recipient() -> None:
    redis = RecordingRedis()
    publisher = RedisJobPublisher(redis)
    user_id = uuid4()
    await publisher.send_sms(user_id=user_id, template="X", params={}, dedupe_key="d")
    assert json.loads(redis.entries[0][1]["data"])["to"] == {"user_id": str(user_id)}
    with pytest.raises(ValueError, match="exactly one"):
        await publisher.send_sms(template="X", params={}, dedupe_key="d")
    with pytest.raises(ValueError, match="exactly one"):
        await publisher.send_sms(
            template="X", params={}, dedupe_key="d", phone_number="+201000000099", user_id=user_id
        )


async def test_send_push_envelope() -> None:
    redis = RecordingRedis()
    user_id = uuid4()
    await RedisJobPublisher(redis).send_push(
        user_id=user_id,
        template="KYC_REJECTED",
        params={"rejection_code": "FACE_MISMATCH"},
        deep_link="citypulse://kyc",
        dedupe_key="kyc-1",
    )
    stream, fields, _ = redis.entries[0]
    envelope = Envelope.from_fields(fields)
    assert (stream, envelope.type, envelope.v) == ("notify.outbound", "notify.push", 1)
    assert envelope.data == {
        "user_id": str(user_id),
        "template": "KYC_REJECTED",
        "params": {"rejection_code": "FACE_MISMATCH"},
        "deep_link": "citypulse://kyc",
        "dedupe_key": "kyc-1",
    }


async def test_submit_kyc_envelope() -> None:
    redis = RecordingRedis()
    record_id, user_id = uuid4(), uuid4()
    prefix = f"{user_id}/{record_id}"
    await RedisJobPublisher(redis).submit_kyc(
        kyc_record_id=record_id,
        user_id=user_id,
        keys={
            "id_front": f"{prefix}/id_front.jpg",
            "id_back": f"{prefix}/id_back.jpg",
            "selfie": f"{prefix}/selfie.jpg",
        },
        liveness={"challenge": "BLINK", "completed_at": "2026-12-06T10:00:00Z"},
        submitted_at=datetime(2026, 12, 6, 10, 0, 5, tzinfo=UTC),
    )
    stream, fields, _ = redis.entries[0]
    envelope = Envelope.from_fields(fields)
    assert (stream, envelope.type, envelope.v) == ("kyc.verify", "kyc.submitted", 1)
    assert envelope.data == {
        "kyc_record_id": str(record_id),
        "user_id": str(user_id),
        "keys": {
            "id_front": f"{prefix}/id_front.jpg",
            "id_back": f"{prefix}/id_back.jpg",
            "selfie": f"{prefix}/selfie.jpg",
        },
        "liveness": {"challenge": "BLINK", "completed_at": "2026-12-06T10:00:00Z"},
        "submitted_at": "2026-12-06T10:00:05Z",
    }


async def test_redis_down_is_job_publish_error_without_params() -> None:
    publisher = RedisJobPublisher(RecordingRedis(fail=True))
    with pytest.raises(JobPublishError) as info:
        await publisher.send_sms(
            phone_number="+201000000099",
            template="OTP_SIGNUP",
            params={"code": "123456"},
            dedupe_key="x",
        )
    assert "123456" not in str(info.value)
    assert "+20" not in str(info.value)
