"""R2: the template registry (en/ar, missing param or unknown name → permanent failure)."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from identity.domain.jobs import KYC_REJECTED, KYC_VERIFIED, OTP_RESET, OTP_SIGNUP
from worker.identity.notify.templates import (
    KYC_REJECTION_REASONS,
    PUSH_TEMPLATES,
    SMS_TEMPLATES,
    TemplateError,
    render_push,
    render_sms,
)
from worker.runtime import PermanentError

OTP = {"code": "482913", "expires_in_min": 5}


def test_otp_signup_english_is_the_default() -> None:
    assert render_sms(OTP_SIGNUP, OTP) == (
        "CityPulse code: 482913. Valid 5 minutes. Do not share it."
    )


def test_otp_reset_english() -> None:
    assert render_sms(OTP_RESET, {**OTP, "lang": "en"}) == (
        "CityPulse password reset code: 482913. Valid 5 minutes."
    )


@pytest.mark.parametrize("name", [OTP_SIGNUP, OTP_RESET])
def test_otp_arabic(name: str) -> None:
    text = render_sms(name, {**OTP, "lang": "ar"})
    assert "482913" in text
    assert "CityPulse" in text
    assert "دقائق" in text


def test_unknown_language_falls_back_to_english() -> None:
    assert render_sms(OTP_SIGNUP, {**OTP, "lang": "fr"}).startswith("CityPulse code:")


def test_kyc_verified_push() -> None:
    push = render_push(KYC_VERIFIED, {})
    assert (push.title, push.body) == ("Identity verified", "You can now report city problems.")
    assert render_push(KYC_VERIFIED, {"lang": "ar"}).title == "تم التحقق من هويتك"


@pytest.mark.parametrize("code", sorted(KYC_REJECTION_REASONS))
def test_kyc_rejected_push_explains_every_rejection_code(code: str) -> None:
    push = render_push(KYC_REJECTED, {"rejection_code": code})
    assert push.title == "We couldn't verify your ID"
    assert push.body.endswith("Open the app to try again.")
    assert push.body != "Open the app to try again."
    ar = render_push(KYC_REJECTED, {"rejection_code": code, "lang": "ar"})
    assert ar.body.endswith("افتح التطبيق للمحاولة مرة أخرى.")


def test_rejection_codes_are_exactly_table_4_11() -> None:
    assert set(KYC_REJECTION_REASONS) == {
        "ID_UNREADABLE",
        "FACE_MISMATCH",
        "LIVENESS_FAILED",
        "UPLOAD_MISSING",
        "DUPLICATE_IDENTITY",
    }


@pytest.mark.parametrize(
    ("render", "name", "params"),
    [
        (render_sms, OTP_SIGNUP, {"expires_in_min": 5}),  # code missing
        (render_sms, OTP_RESET, {"code": "1", "expires_in_min": None}),
        (render_sms, "NO_SUCH_TEMPLATE", OTP),
        (render_push, "NO_SUCH_TEMPLATE", {}),
        (render_push, KYC_REJECTED, {}),  # rejection_code missing
        (render_push, KYC_REJECTED, {"rejection_code": "SOMETHING_ELSE"}),
    ],
)
def test_bad_template_input_is_permanent(
    render: Callable[[str, dict[str, object]], object], name: str, params: dict[str, object]
) -> None:
    with pytest.raises(TemplateError) as raised:
        render(name, params)
    assert isinstance(raised.value, PermanentError)
    assert "482913" not in str(raised.value)


def test_every_template_has_english_and_arabic() -> None:
    for texts in SMS_TEMPLATES.values():
        assert set(texts) == {"en", "ar"}
    for push in PUSH_TEMPLATES.values():
        assert set(push.title) == set(push.body) == {"en", "ar"}
