"""``notify.outbound`` consumer (P2-03): templates, SMS and push providers, retries, breaker.

Provider switches (CLAUDE.md §9): ``SMS_PROVIDER`` = ``console`` | ``android_gateway``,
``PUSH_PROVIDER`` = ``log`` | ``fcm``. :func:`build_notify_consumer` is called by
``worker.identity.register``.
"""

from __future__ import annotations

from typing import Final

from pydantic import SecretStr, field_validator
from sqlalchemy.ext.asyncio import async_sessionmaker

from citypulse_common.settings import BaseServiceSettings, PushProvider, SmsProvider
from citypulse_common.streams import GROUPS, NOTIFY_OUTBOUND
from identity.adapters.device_repository import DeviceTokenRepository
from identity.adapters.user_repository import SqlUserRepository
from worker.identity.notify.handler import NotifyHandler, scrub_dead_letter
from worker.identity.notify.push import PushSender
from worker.identity.notify.push_fcm import FcmPushSender
from worker.identity.notify.push_log import LogPushSender
from worker.identity.notify.sms import SmsSender
from worker.identity.notify.sms_android_gateway import AndroidGatewaySmsSender
from worker.identity.notify.sms_console import ConsoleSmsSender
from worker.runtime import Consumer, Registry

CONCURRENCY: Final = 4
FCM_SECRET: Final = "fcm_service_account"  # noqa: S105 - a secret file name, not a secret


class NotifySettings(BaseServiceSettings):
    """Worker-only settings of the notify consumer (R7). The gateway credentials never reach a
    service container (CLAUDE.md §6)."""

    sms_gateway_username: str | None = None
    sms_gateway_password: SecretStr | None = None

    @field_validator("sms_gateway_username", "sms_gateway_password", mode="before")
    @classmethod
    def _blank_is_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @classmethod
    def from_base(cls, base: BaseServiceSettings) -> NotifySettings:
        """Keep every value of ``base``; read only the two new fields from the environment."""
        if isinstance(base, cls):
            return base
        return cls(**dict(base))


def build_sms_sender(settings: NotifySettings) -> SmsSender:
    if settings.sms_provider is SmsProvider.ANDROID_GATEWAY:
        return AndroidGatewaySmsSender(
            url=settings.sms_gateway_url,
            username=settings.sms_gateway_username,
            password=settings.sms_gateway_password,
        )
    return ConsoleSmsSender(is_local=settings.is_local)


def build_push_sender(settings: NotifySettings, tokens: DeviceTokenRepository) -> PushSender:
    if settings.push_provider is PushProvider.FCM:
        return FcmPushSender(tokens=tokens, credentials_path=settings.secrets_dir / FCM_SECRET)
    return LogPushSender()


def build_notify_consumer(registry: Registry, settings: BaseServiceSettings) -> Consumer:
    notify_settings = NotifySettings.from_base(settings)
    sessions = async_sessionmaker(registry.engine, expire_on_commit=False)
    handler = NotifyHandler(
        sms=build_sms_sender(notify_settings),
        push=build_push_sender(notify_settings, DeviceTokenRepository(sessions)),
        users=SqlUserRepository(sessions),
    )
    return Consumer(
        NOTIFY_OUTBOUND,
        GROUPS[NOTIFY_OUTBOUND],
        handler,
        concurrency=CONCURRENCY,
        scrub=scrub_dead_letter,
    )


__all__ = [
    "NotifySettings",
    "build_notify_consumer",
    "build_push_sender",
    "build_sms_sender",
]
