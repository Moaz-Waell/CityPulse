"""``notify.outbound`` handler: ``notify.sms`` v1 and ``notify.push`` v1 (SAD Table 4.8).

For each entry: validate → dedupe check → render → resolve the phone (``to.user_id``) → send →
mark sent → (OTP only) ``XDEL`` the entry. Returning lets the runtime ``XACK``; raising lets it
retry; :class:`~worker.runtime.PermanentError` dead-letters at once. :func:`scrub_dead_letter`
is the consumer's ``scrub`` hook: an OTP never reaches ``notify.outbound.dlq`` with its code,
and the unredacted original is deleted (D6-8).

Log lines carry the template name, the entry id and error class names only: never ``params``,
a phone number, a token or the text.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Mapping
from typing import Any, Final, Protocol, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from citypulse_common.streams import NOTIFY_OUTBOUND, Envelope
from identity.domain.users import User
from worker.identity.notify import dedupe
from worker.identity.notify.push import PushMessage, PushSender
from worker.identity.notify.sms import SmsMessage, SmsSender, mask_phone
from worker.identity.notify.templates import is_otp_template, render_push, render_sms
from worker.runtime import HandlerContext, PermanentError

NOTIFY_SMS: Final = "notify.sms"
NOTIFY_PUSH: Final = "notify.push"
REDACTED_CODE: Final = "***"

logger = logging.getLogger("worker.identity.notify")


class InvalidNotifyJobError(PermanentError):
    """Unknown type or a payload that does not match Table 4.8. Never quotes the payload."""


class _Job(BaseModel):
    model_config = ConfigDict(extra="ignore")

    template: str = Field(min_length=1)
    params: dict[str, Any] = Field(default_factory=dict)
    dedupe_key: str = Field(min_length=1, max_length=200)


class SmsTo(BaseModel):
    phone_number: str | None = Field(default=None, min_length=8, max_length=20)
    user_id: UUID | None = None

    @model_validator(mode="after")
    def _exactly_one(self) -> Self:
        if (self.phone_number is None) == (self.user_id is None):
            raise ValueError("exactly one recipient")
        return self


class SmsJob(_Job):
    to: SmsTo


class PushJob(_Job):
    user_id: UUID
    deep_link: str | None = None


class Users(Protocol):
    """``identity.adapters.user_repository.SqlUserRepository.get_by_id``."""

    async def get_by_id(self, user_id: UUID) -> User | None: ...


def _parse[M: BaseModel](model: type[M], data: Mapping[str, Any]) -> M:
    try:
        return model.model_validate(data)
    except ValidationError:
        raise InvalidNotifyJobError("payload does not match the message type") from None


class NotifyHandler:
    """The ``Consumer`` handler. One instance per worker; senders are chosen at registration."""

    def __init__(self, *, sms: SmsSender, push: PushSender, users: Users) -> None:
        self._sms = sms
        self._push = push
        self._users = users

    async def __call__(self, envelope: Envelope, ctx: HandlerContext) -> None:
        if envelope.type == NOTIFY_SMS:
            await self._handle_sms(_parse(SmsJob, envelope.data), ctx)
        elif envelope.type == NOTIFY_PUSH:
            await self._handle_push(_parse(PushJob, envelope.data), ctx)
        else:
            raise InvalidNotifyJobError("unknown notify message type")

    # ------------------------------------------------------------------ SMS
    async def _handle_sms(self, job: SmsJob, ctx: HandlerContext) -> None:
        log = {"template": job.template, "entry_id": ctx.entry_id}
        is_otp = job.to.phone_number is not None
        if await dedupe.already_sent(ctx.redis, job.dedupe_key):
            logger.info("notify duplicate skipped", extra=log)
            if is_otp:
                await ctx.redis.xdel(NOTIFY_OUTBOUND, ctx.entry_id)
            return
        if job.params.get("code") == REDACTED_CODE:
            # A dead-lettered OTP replayed from the DLQ: its code is gone (and expired after
            # 300 s anyway). Sending "***" would only confuse the user.
            logger.info("redacted otp dropped", extra=log)
            await ctx.redis.xdel(NOTIFY_OUTBOUND, ctx.entry_id)
            return
        text = render_sms(job.template, job.params)
        phone = await self._phone_of(job.to)
        if phone is None:
            logger.info("sms dropped: recipient unknown or inactive", extra=log)
            return
        code = job.params.get("code") if is_otp_template(job.template) else None
        await self._sms.send(
            SmsMessage(
                template=job.template,
                phone_number=phone,
                text=text,
                otp_code=None if code is None else str(code),
            )
        )
        await dedupe.mark_sent(ctx.redis, job.dedupe_key)
        if is_otp:
            # D6-8: the code must not stay in Redis. XACK still works on the pending id.
            await ctx.redis.xdel(NOTIFY_OUTBOUND, ctx.entry_id)
        logger.info("sms sent", extra={**log, "provider": self._sms.name})

    async def _phone_of(self, to: SmsTo) -> str | None:
        """``to.phone_number`` (OTP), else the active user's ``users.phone_number``."""
        if to.phone_number is not None:
            return to.phone_number
        if to.user_id is None:  # excluded by SmsTo; kept for the type checker
            return None
        user = await self._users.get_by_id(to.user_id)
        if user is None or not user.is_active:
            return None
        return user.phone_number

    # ------------------------------------------------------------------ push
    async def _handle_push(self, job: PushJob, ctx: HandlerContext) -> None:
        log = {"template": job.template, "entry_id": ctx.entry_id}
        if await dedupe.already_sent(ctx.redis, job.dedupe_key):
            logger.info("notify duplicate skipped", extra=log)
            return
        rendered = render_push(job.template, job.params)
        data = {k: str(v) for k, v in job.params.items() if v is not None}
        data |= {"template": job.template, "deep_link": job.deep_link or ""}
        await self._push.send(
            PushMessage(
                user_id=job.user_id,
                template=job.template,
                title=rendered.title,
                body=rendered.body,
                data=data,
            )
        )
        await dedupe.mark_sent(ctx.redis, job.dedupe_key)
        logger.info("push handled", extra={**log, "provider": self._push.name})


def scrub_dead_letter(fields: Mapping[str, str]) -> tuple[Mapping[str, str], bool]:
    """The consumer's ``scrub`` hook (R5): redact ``params.code`` in the dead-letter copy and
    delete the original when it was an OTP or carried a code. ``data`` that cannot be read is
    dropped from the copy (fail closed)."""
    raw = fields.get("data")
    if raw is None:
        return fields, False
    try:
        data = json.loads(raw)
    except ValueError:
        data = None
    if not isinstance(data, dict):
        return {k: v for k, v in fields.items() if k != "data"}, True
    to = data.get("to")
    is_otp = isinstance(to, dict) and to.get("phone_number") is not None
    params = data.get("params")
    has_code = isinstance(params, dict) and "code" in params
    if not (is_otp or has_code):
        return fields, False
    if isinstance(params, dict) and has_code:
        data["params"] = {**params, "code": REDACTED_CODE}
    if is_otp and isinstance(to, dict):
        # A redacted OTP is never sent again, so the full number has no use there (QA 5.3).
        data["to"] = {**to, "phone_number": mask_phone(str(to["phone_number"]))}
    redacted = {**fields, "data": json.dumps(data, ensure_ascii=False, separators=(",", ":"))}
    return redacted, True


__all__ = [
    "NOTIFY_PUSH",
    "NOTIFY_SMS",
    "REDACTED_CODE",
    "InvalidNotifyJobError",
    "NotifyHandler",
    "PushJob",
    "SmsJob",
    "Users",
    "scrub_dead_letter",
]
