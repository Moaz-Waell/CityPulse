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

# Civic push names (P3-02). worker.identity may not import civic (import-linter 5b), so they are
# repeated here; tests/civic/test_civic_templates.py keeps them equal to civic.domain.notifications.
REPORT_ACCEPTED: Final = "REPORT_ACCEPTED"
REPORT_MERGED: Final = "REPORT_MERGED"
REPORT_FAILED: Final = "REPORT_FAILED"
# Phase 5 civic workflow pushes (P5-02, architecture.md §20.6), repeated for the same reason.
WORK_ORDER_ASSIGNED: Final = "WORK_ORDER_ASSIGNED"
WORK_ORDER_CANCELLED: Final = "WORK_ORDER_CANCELLED"
TICKET_RESOLVED: Final = "TICKET_RESOLVED"
TICKET_REJECTED: Final = "TICKET_REJECTED"
TICKET_UPDATED: Final = "TICKET_UPDATED"
DISPUTE_DECIDED: Final = "DISPUTE_DECIDED"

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

#: Receipt failure codes (SAD Table 4.11, architecture.md §17), in plain words.
REPORT_FAILURE_REASONS: Mapping[str, _Texts] = MappingProxyType(
    {
        "MEDIA_MISSING": _texts(
            "Your photos didn't upload completely.",
            "لم يكتمل رفع صورك.",
        ),
        "CATEGORY_INACTIVE": _texts(
            "This report category is no longer available.",
            "فئة البلاغ هذه لم تعد متاحة.",
        ),
        "UPVOTE_TARGET_CLOSED": _texts(
            "The report you supported is already closed.",
            "البلاغ الذي دعمته مغلق بالفعل.",
        ),
        "INTAKE_FAILED": _texts(
            "We couldn't process your report.",
            "لم نتمكن من معالجة بلاغك.",
        ),
    }
)

_DETAILS = _texts("Open the app for details.", "افتح التطبيق لمزيد من التفاصيل.")

#: ``TICKET_UPDATED`` body by the ticket's new ``status`` (§20.6 recipients: upvoters; every
#: subscriber on CLOSED_AUTO).
TICKET_UPDATE_TEXTS: Mapping[str, _Texts] = MappingProxyType(
    {
        "RESOLVED": _texts(
            "The problem you supported has been fixed.",
            "تم إصلاح المشكلة التي دعمتها.",
        ),
        "CLOSED_VERIFIED": _texts(
            "The reporter confirmed the repair.",
            "أكّد صاحب البلاغ إتمام الإصلاح.",
        ),
        "CLOSED_AUTO": _texts(
            "The ticket was closed automatically after 72 hours.",
            "تم إغلاق البلاغ تلقائيًا بعد 72 ساعة.",
        ),
        "REOPENED": _texts(
            "The ticket was reopened. A crew will return.",
            "أُعيد فتح البلاغ وسيعود فريق العمل.",
        ),
        "CLOSED_BY_MANAGER": _texts(
            "A manager reviewed the ticket and closed it.",
            "راجع أحد المديرين البلاغ وأغلقه.",
        ),
    }
)

#: ``DISPUTE_DECIDED`` body by ``decision``.
DISPUTE_DECISION_TEXTS: Mapping[str, _Texts] = MappingProxyType(
    {
        "ACCEPTED": _texts(
            "Your dispute was accepted. The crew will return.",
            "تم قبول اعتراضك. سيعود فريق العمل.",
        ),
        "REJECTED": _texts(
            "Your dispute was reviewed and the ticket is closed.",
            "تمت مراجعة اعتراضك وتم إغلاق البلاغ.",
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
        REPORT_ACCEPTED: PushTemplate(
            title=_texts("Report received", "تم استلام البلاغ"),
            body=_texts("Your report {ticket_ref} is now open.", "بلاغك {ticket_ref} مفتوح الآن."),
        ),
        REPORT_MERGED: PushTemplate(
            title=_texts("Added to an existing report", "تمت إضافته إلى بلاغ قائم"),
            body=_texts(
                "Your report was added to {ticket_ref}.", "تمت إضافة بلاغك إلى {ticket_ref}."
            ),
        ),
        REPORT_FAILED: PushTemplate(
            title=_texts("Report not sent", "لم يتم إرسال البلاغ"),
            body=_TRY_AGAIN,
            body_by=("failure_code", REPORT_FAILURE_REASONS),
        ),
        WORK_ORDER_ASSIGNED: PushTemplate(
            title=_texts("New job {ticket_ref}", "مهمة جديدة {ticket_ref}"),
            body=_texts("Open it to see the location.", "افتحها لمعرفة الموقع."),
        ),
        WORK_ORDER_CANCELLED: PushTemplate(
            title=_texts(
                "Job {ticket_ref} was moved to another crew",
                "تم نقل المهمة {ticket_ref} إلى فريق آخر",
            ),
            body=_texts("It is no longer on your list.", "لم تعد ضمن قائمة مهامك."),
        ),
        TICKET_RESOLVED: PushTemplate(
            title=_texts(
                "{ticket_ref} is fixed — please check",
                "تم إصلاح {ticket_ref} — يرجى التحقق",
            ),
            body=_texts(
                "Confirm and rate, or dispute within 72 hours.",
                "أكّد الإصلاح وقيّمه، أو قدّم اعتراضًا خلال 72 ساعة.",
            ),
        ),
        TICKET_REJECTED: PushTemplate(
            title=_texts("{ticket_ref} was not accepted", "لم يتم قبول البلاغ {ticket_ref}"),
            body=_texts("Open the app to see the reason.", "افتح التطبيق لمعرفة السبب."),
        ),
        TICKET_UPDATED: PushTemplate(
            title=_texts("{ticket_ref} updated", "تحديث على البلاغ {ticket_ref}"),
            body=_DETAILS,
            body_by=("status", TICKET_UPDATE_TEXTS),
        ),
        DISPUTE_DECIDED: PushTemplate(
            title=_texts(
                "Decision on your dispute about {ticket_ref}",
                "قرار بشأن اعتراضك على {ticket_ref}",
            ),
            body=_DETAILS,
            body_by=("decision", DISPUTE_DECISION_TEXTS),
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
    "DISPUTE_DECIDED",
    "DISPUTE_DECISION_TEXTS",
    "KYC_REJECTION_REASONS",
    "PUSH_TEMPLATES",
    "REPORT_ACCEPTED",
    "REPORT_FAILED",
    "REPORT_FAILURE_REASONS",
    "REPORT_MERGED",
    "SMS_TEMPLATES",
    "TICKET_REJECTED",
    "TICKET_RESOLVED",
    "TICKET_UPDATED",
    "TICKET_UPDATE_TEXTS",
    "WORK_ORDER_ASSIGNED",
    "WORK_ORDER_CANCELLED",
    "PushTemplate",
    "RenderedPush",
    "TemplateError",
    "is_otp_template",
    "lang_of",
    "render_push",
    "render_sms",
]
