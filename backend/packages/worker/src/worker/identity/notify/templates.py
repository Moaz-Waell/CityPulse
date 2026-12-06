"""The one notify template registry (architecture.md §15, D-M3-25).

Producers send only a template name and its params (``notify.sms`` / ``notify.push`` v1); the
worker renders the text here. ``params.lang`` picks the language (``en`` or ``ar``; anything else
falls back to ``en``).

**Adding a template (later phases):** add one entry to :data:`SMS_TEMPLATES` or
:data:`PUSH_TEMPLATES` with an ``en`` and an ``ar`` text, using ``{param}`` placeholders, and put
its name constant next to the producer's other job names. An unknown name or a missing param is
a permanent failure: the message is dead-lettered without retries.
"""

from __future__ import annotations

import string
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Final

from identity.domain.jobs import KYC_REJECTED, KYC_VERIFIED, OTP_RESET, OTP_SIGNUP
from worker.runtime import PermanentError

DEFAULT_LANG: Final = "en"
LANGS: Final = frozenset({"en", "ar"})

_Texts = Mapping[str, str]  # lang -> text


@dataclass(frozen=True, slots=True)
class PushTemplate:
    title: _Texts
    body: _Texts
    #: For push bodies chosen by a param (KYC_REJECTED): param name -> value -> lang -> text.
    body_by: tuple[str, Mapping[str, _Texts]] | None = None


@dataclass(frozen=True, slots=True)
class RenderedPush:
    title: str
    body: str


class TemplateError(PermanentError):
    """Unknown template, missing param or unknown choice value. The message never repeats
    params (they may hold an OTP code)."""


def _texts(en: str, ar: str) -> _Texts:
    return MappingProxyType({"en": en, "ar": ar})


SMS_TEMPLATES: Mapping[str, _Texts] = MappingProxyType(
    {
        OTP_SIGNUP: _texts(
            "CityPulse code: {code}. Valid {expires_in_min} minutes. Do not share it.",
            "رمز CityPulse: {code}. صالح لمدة {expires_in_min} دقائق. لا تشاركه مع أحد.",
        ),
        OTP_RESET: _texts(
            "CityPulse password reset code: {code}. Valid {expires_in_min} minutes.",
            "رمز إعادة تعيين كلمة مرور CityPulse: {code}. صالح لمدة {expires_in_min} دقائق.",
        ),
    }
)

_TRY_AGAIN = _texts("Open the app to try again.", "افتح التطبيق للمحاولة مرة أخرى.")

#: SAD Table 4.11 rejection codes, in plain words.
KYC_REJECTION_REASONS: Mapping[str, _Texts] = MappingProxyType(
    {
        "ID_UNREADABLE": _texts(
            "We couldn't read your ID card. Take clear photos in good light.",
            "لم نتمكن من قراءة بطاقتك. التقط صورًا واضحة في إضاءة جيدة.",
        ),
        "FACE_MISMATCH": _texts(
            "Your selfie didn't match the photo on your ID card.",
            "صورتك الشخصية لا تطابق الصورة الموجودة على بطاقتك.",
        ),
        "LIVENESS_FAILED": _texts(
            "The selfie check didn't pass. Blink when the app asks you to.",
            "لم ينجح فحص الصورة الشخصية. ارمش عندما يطلب منك التطبيق ذلك.",
        ),
        "UPLOAD_MISSING": _texts(
            "Some of your photos didn't upload.",
            "لم يكتمل رفع بعض صورك.",
        ),
        "DUPLICATE_IDENTITY": _texts(
            "This ID card is already verified on another account.",
            "هذه البطاقة موثقة بالفعل على حساب آخر.",
        ),
    }
)

PUSH_TEMPLATES: Mapping[str, PushTemplate] = MappingProxyType(
    {
        KYC_VERIFIED: PushTemplate(
            title=_texts("Identity verified", "تم التحقق من هويتك"),
            body=_texts(
                "You can now report city problems.", "يمكنك الآن الإبلاغ عن مشاكل المدينة."
            ),
        ),
        KYC_REJECTED: PushTemplate(
            title=_texts("We couldn't verify your ID", "لم نتمكن من التحقق من بطاقتك"),
            body=_TRY_AGAIN,
            body_by=("rejection_code", KYC_REJECTION_REASONS),
        ),
    }
)


def lang_of(params: Mapping[str, Any]) -> str:
    lang = params.get("lang")
    return lang if isinstance(lang, str) and lang in LANGS else DEFAULT_LANG


def _fill(text: str, params: Mapping[str, Any]) -> str:
    """``str.format`` restricted to plain ``{name}`` fields; a missing one is permanent."""
    out: list[str] = []
    for literal, field, spec, conversion in string.Formatter().parse(text):
        out.append(literal)
        if field is None:
            continue
        if spec or conversion or not field.isidentifier():
            raise TemplateError("template uses an unsupported field")
        if field not in params or params[field] is None:
            raise TemplateError("template param missing")
        out.append(str(params[field]))
    return "".join(out)


def render_sms(name: str, params: Mapping[str, Any]) -> str:
    texts = SMS_TEMPLATES.get(name)
    if texts is None:
        raise TemplateError("unknown sms template")
    return _fill(texts[lang_of(params)], params)


def render_push(name: str, params: Mapping[str, Any]) -> RenderedPush:
    template = PUSH_TEMPLATES.get(name)
    if template is None:
        raise TemplateError("unknown push template")
    lang = lang_of(params)
    body = _fill(template.body[lang], params)
    if template.body_by is not None:
        param, choices = template.body_by
        choice = choices.get(str(params.get(param)))
        if choice is None:
            raise TemplateError("template choice param missing or unknown")
        body = f"{_fill(choice[lang], params)} {body}"
    return RenderedPush(title=_fill(template.title[lang], params), body=body)


def is_otp_template(name: str) -> bool:
    return name in (OTP_SIGNUP, OTP_RESET)


__all__ = [
    "KYC_REJECTION_REASONS",
    "PUSH_TEMPLATES",
    "SMS_TEMPLATES",
    "PushTemplate",
    "RenderedPush",
    "TemplateError",
    "is_otp_template",
    "lang_of",
    "render_push",
    "render_sms",
]
