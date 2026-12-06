"""R1, R3 (to.user_id), R5, R6 logging: the notify.outbound handler with fakes (no Redis, no DB).

Log checks read the raw ``LogRecord``s, not the formatted lines: the JSON formatter masks
``+20…`` numbers and ``code``/``token`` keys and would hide a leak.
"""

from __future__ import annotations

import io
import json
from typing import Any
from uuid import UUID

import pytest

from citypulse_common.streams import Envelope
from worker.identity.notify.handler import (
    REDACTED_CODE,
    InvalidNotifyJobError,
    NotifyHandler,
    scrub_dead_letter,
)
from worker.identity.notify.resilience import CircuitOpenError
from worker.identity.notify.sms_console import ConsoleSmsSender
from worker.identity.notify.templates import TemplateError
from worker.runtime import PermanentError

PHONE = "+201012345678"
USER_PHONE = "+201112345699"
USER = UUID("9d1a0000-0000-4000-8000-000000000001")
OTP_ID = "0d3c0000-0000-4000-8000-0000000000aa"
ENTRY = "1700000000000-0"


def otp_sms(**data: Any) -> Envelope:
    body = {
        "to": {"phone_number": PHONE},
        "template": "OTP_SIGNUP",
        "params": {"code": "482913", "expires_in_min": 5},
        "dedupe_key": OTP_ID,
    }
    return Envelope(type="notify.sms", producer="identity", data=body | data)


def push(**data: Any) -> Envelope:
    body = {
        "user_id": str(USER),
        "template": "KYC_REJECTED",
        "params": {"rejection_code": "FACE_MISMATCH"},
        "deep_link": "citypulse://kyc",
        "dedupe_key": "kyc-1",
    }
    return Envelope(type="notify.push", producer="identity", data=body | data)


class Setup:
    def __init__(self, fx: Any, *, sms: Any = None, users: Any = None) -> None:
        self.redis = fx.Redis()
        self.sms = sms or fx.Sms()
        self.push = fx.Push()
        self.users = users or fx.Users(fx.user(USER, phone=USER_PHONE))
        self.handler = NotifyHandler(sms=self.sms, push=self.push, users=self.users)
        self.ctx = fx.ctx(self.redis, ENTRY)

    async def run(self, envelope: Envelope) -> None:
        await self.handler(envelope, self.ctx)


# ---------------------------------------------------------------- SMS by phone (OTP)
async def test_otp_is_sent_marked_and_deleted(fx: Any) -> None:
    s = Setup(fx)
    await s.run(otp_sms())
    [sent] = s.sms.sent
    assert (sent.phone_number, sent.otp_code, sent.template) == (PHONE, "482913", "OTP_SIGNUP")
    assert sent.text == "CityPulse code: 482913. Valid 5 minutes. Do not share it."
    assert s.redis.keys == {f"identity:notify:{OTP_ID}": ("1", 86400)}
    assert s.redis.deleted == [("notify.outbound", ENTRY)]


async def test_second_delivery_is_not_sent_again(fx: Any) -> None:
    s = Setup(fx)
    await s.run(otp_sms())
    await s.run(otp_sms())
    assert len(s.sms.sent) == 1
    assert s.redis.deleted == [("notify.outbound", ENTRY)] * 2  # the duplicate is deleted too


async def test_failed_send_is_not_marked_and_not_deleted(fx: Any) -> None:
    s = Setup(fx, sms=fx.Sms(error=CircuitOpenError("android_gateway")))
    with pytest.raises(CircuitOpenError):
        await s.run(otp_sms())
    assert s.redis.keys == {}
    assert s.redis.deleted == []


async def test_replayed_redacted_otp_is_dropped_not_sent(fx: Any) -> None:
    s = Setup(fx)
    await s.run(otp_sms(params={"code": REDACTED_CODE, "expires_in_min": 5}))
    assert s.sms.sent == []
    assert s.redis.deleted == [("notify.outbound", ENTRY)]


async def test_local_console_otp_line_is_the_only_place_the_code_appears(
    fx: Any, caplog: pytest.LogCaptureFixture
) -> None:
    out = io.StringIO()
    s = Setup(fx, sms=ConsoleSmsSender(is_local=True, stream=out))
    await s.run(otp_sms())
    assert out.getvalue() == "OTP for +20…78: 482913\n"
    raw = fx.raw_logs(caplog)
    for secret in ("482913", PHONE, "Do not share", "expires_in_min"):
        assert secret not in raw
    assert "sms sent" in raw


# ---------------------------------------------------------------- SMS by user id
async def test_user_id_is_resolved_to_the_users_phone(fx: Any) -> None:
    s = Setup(fx)
    await s.run(otp_sms(to={"user_id": str(USER)}, template="OTP_RESET", dedupe_key="later-1"))
    [sent] = s.sms.sent
    assert sent.phone_number == USER_PHONE
    assert s.users.asked == [USER]
    assert s.redis.deleted == []  # only OTPs addressed by phone are XDEL'd


@pytest.mark.parametrize("known", [False, True])
async def test_unknown_or_inactive_user_is_dropped_and_acked(fx: Any, known: bool) -> None:
    users = fx.Users(fx.user(USER, active=False)) if known else fx.Users()
    s = Setup(fx, users=users)
    await s.run(otp_sms(to={"user_id": str(USER)}, dedupe_key="later-2"))
    assert s.sms.sent == []
    assert s.redis.keys == {}


# ---------------------------------------------------------------- push
async def test_push_is_rendered_with_data_and_marked(fx: Any) -> None:
    s = Setup(fx)
    await s.run(push())
    [sent] = s.push.sent
    assert sent.user_id == USER
    assert sent.title == "We couldn't verify your ID"
    assert sent.body.startswith("Your selfie didn't match")
    assert dict(sent.data) == {
        "rejection_code": "FACE_MISMATCH",
        "template": "KYC_REJECTED",
        "deep_link": "citypulse://kyc",
    }
    assert "identity:notify:kyc-1" in s.redis.keys
    await s.run(push())
    assert len(s.push.sent) == 1


# ---------------------------------------------------------------- permanent failures
@pytest.mark.parametrize(
    ("envelope", "error"),
    [
        (Envelope(type="notify.fax", producer="identity", data={}), InvalidNotifyJobError),
        (otp_sms(to={}), InvalidNotifyJobError),
        (otp_sms(to={"phone_number": PHONE, "user_id": str(USER)}), InvalidNotifyJobError),
        (otp_sms(dedupe_key=""), InvalidNotifyJobError),
        (push(user_id="not-a-uuid"), InvalidNotifyJobError),
        (otp_sms(template="NOPE"), TemplateError),
        (otp_sms(params={"expires_in_min": 5}), TemplateError),
        (push(params={}), TemplateError),
    ],
)
async def test_bad_jobs_are_permanent_and_never_quote_the_payload(
    fx: Any, envelope: Envelope, error: type[Exception]
) -> None:
    s = Setup(fx)
    with pytest.raises(error) as raised:
        await s.run(envelope)
    assert isinstance(raised.value, PermanentError)
    assert PHONE not in str(raised.value)
    assert "482913" not in str(raised.value)
    assert s.sms.sent == s.push.sent == []


# ---------------------------------------------------------------- DLQ scrub (R5)
def test_scrub_redacts_the_code_masks_the_phone_and_deletes_the_source() -> None:
    fields = otp_sms().to_fields()
    scrubbed, delete = scrub_dead_letter(fields)
    assert delete is True
    data = json.loads(scrubbed["data"])
    assert data["params"] == {"code": "***", "expires_in_min": 5}
    assert data["to"] == {"phone_number": "+20…78"}
    assert data["dedupe_key"] == OTP_ID
    assert "482913" not in json.dumps(scrubbed)
    assert PHONE not in json.dumps(scrubbed, ensure_ascii=False)
    assert {k: v for k, v in scrubbed.items() if k != "data"} == {
        k: v for k, v in fields.items() if k != "data"
    }


def test_scrub_leaves_a_push_untouched() -> None:
    fields = push().to_fields()
    assert scrub_dead_letter(fields) == (fields, False)


def test_scrub_drops_unreadable_data() -> None:
    fields = {**otp_sms().to_fields(), "data": "{not json 482913"}
    scrubbed, delete = scrub_dead_letter(fields)
    assert "data" not in scrubbed
    assert delete is True
