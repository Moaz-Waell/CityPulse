"""``PUSH_PROVIDER=fcm``: Firebase Cloud Messaging through ``firebase_admin`` (imported lazily).

* The Firebase app is initialised once, from the Docker secret ``fcm_service_account``. A
  missing file or the ``{}`` placeholder written by ``make keys`` →
  :class:`ProviderUnavailableError` (logged once): the runtime retries and then dead-letters;
  the worker never crashes.
* One message per device token from ``DeviceTokenRepository.list_for_user``: ``notification
  {title, body}``, ``data {template, deep_link, …params}``, Android priority ``high``. ``send`` is
  blocking, so it runs in a thread, under the 5 s timeout / retry / breaker policy.
* ``UnregisteredError``, ``SenderIdMismatchError`` and ``NotFoundError`` mean the token is dead →
  ``delete_token`` and continue with the next one (SAD Table 4.11).
* ``InvalidArgumentError`` means the message **or** the token is malformed, so the token is kept and
  the device is skipped (P6-04 R7). No retry, and the shared breaker does not count it: any user can
  register a malformed token, and that says nothing about FCM's health.
* Other FCM errors are transient. Zero tokens → nothing to send (acked).

Tokens, titles, bodies and data are never logged; errors are logged by class name only.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, Protocol
from uuid import UUID

from identity.domain.devices import DeviceToken
from worker.identity.notify.push import PushMessage
from worker.identity.notify.resilience import (
    CircuitBreaker,
    ProviderUnavailableError,
    Sleep,
    TransientError,
    call_with_retries,
)

logger = logging.getLogger("worker.identity.notify")

APP_NAME = "citypulse-notify"
#: Error class names (anywhere in the exception's MRO) that mean "this token is dead".
DEAD_TOKEN_ERRORS = frozenset({"UnregisteredError", "SenderIdMismatchError", "NotFoundError"})
#: The request is malformed (message or token): FCM is fine and a retry cannot help.
REJECTED_ERROR = "InvalidArgumentError"


class _RejectedError(Exception):
    """FCM refused this one message; ``call_with_retries`` neither retries nor counts it."""


class DeviceTokens(Protocol):
    """The methods of ``identity.adapters.device_repository.DeviceTokenRepository`` used here."""

    async def list_for_user(self, user_id: UUID) -> list[DeviceToken]: ...

    async def delete_token(self, fcm_token: str) -> None: ...


class Firebase(Protocol):
    """What this sender needs from ``firebase_admin``; tests pass a fake."""

    messaging: Any

    def initialize_app(self, credentials_path: Path) -> Any: ...


class _RealFirebase:
    def __init__(self) -> None:
        from firebase_admin import messaging  # type: ignore[import-untyped]

        self.messaging = messaging

    def initialize_app(self, credentials_path: Path) -> Any:
        import firebase_admin
        from firebase_admin import credentials

        try:
            return firebase_admin.get_app(APP_NAME)
        except ValueError:
            cert = credentials.Certificate(str(credentials_path))
            return firebase_admin.initialize_app(cert, name=APP_NAME)


def is_service_account(path: Path) -> bool:
    """True if ``path`` holds a real service-account key (not missing, not ``{}``)."""
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except OSError, ValueError:
        return False
    return (
        isinstance(doc, dict)
        and doc.get("type") == "service_account"
        and bool(doc.get("private_key"))
        and bool(doc.get("client_email"))
    )


def _is_dead_token(exc: BaseException) -> bool:
    return any(cls.__name__ in DEAD_TOKEN_ERRORS for cls in type(exc).__mro__)


def _is_rejected(exc: BaseException) -> bool:
    return any(cls.__name__ == REJECTED_ERROR for cls in type(exc).__mro__)


class FcmPushSender:
    name = "fcm"

    def __init__(
        self,
        *,
        tokens: DeviceTokens,
        credentials_path: Path,
        firebase: Callable[[], Firebase] = _RealFirebase,
        breaker: CircuitBreaker | None = None,
        sleep: Sleep | None = None,
    ) -> None:
        self._tokens = tokens
        self._credentials_path = credentials_path
        self._firebase_factory = firebase
        self.breaker = breaker or CircuitBreaker(self.name)
        self._sleep = sleep
        self._firebase: Firebase | None = None
        self._app: Any = None
        self._warned = False

    def _ready(self) -> tuple[Firebase, Any]:
        if self._firebase is not None:
            return self._firebase, self._app
        if not is_service_account(self._credentials_path):
            self._unavailable("service account missing or placeholder")
        try:
            firebase = self._firebase_factory()
            app = firebase.initialize_app(self._credentials_path)
        except Exception as exc:
            self._unavailable(type(exc).__name__)
        self._firebase, self._app = firebase, app
        logger.info("fcm initialised", extra={"provider": self.name})
        return firebase, app

    def _unavailable(self, reason: str) -> Any:
        if not self._warned:
            self._warned = True
            logger.error("fcm unavailable", extra={"provider": self.name, "reason": reason})
        raise ProviderUnavailableError(self.name)

    async def send(self, message: PushMessage) -> None:
        firebase, app = self._ready()
        devices: Sequence[DeviceToken] = await self._tokens.list_for_user(message.user_id)
        if not devices:
            logger.info("push skipped: no device", extra={"template": message.template})
            return
        sent = dead = rejected = 0
        for device in devices:
            try:
                delivered = await self._send_one(firebase, app, device.fcm_token, message)
            except _RejectedError:
                rejected += 1
                continue
            if delivered:
                sent += 1
            else:
                await self._tokens.delete_token(device.fcm_token)
                dead += 1
        if rejected:
            logger.warning(
                "push rejected by fcm (malformed message or token)",
                extra={"template": message.template, "devices": rejected},
            )
        logger.info(
            "push sent (fcm)",
            extra={"template": message.template, "devices": sent, "dead_tokens_deleted": dead},
        )

    async def _send_one(
        self, firebase: Firebase, app: Any, token: str, message: PushMessage
    ) -> bool:
        """True if sent, False if the token is dead; raises on any other failure
        (:class:`_RejectedError` when FCM calls the request malformed)."""
        messaging = firebase.messaging
        fcm_message = messaging.Message(
            token=token,
            notification=messaging.Notification(title=message.title, body=message.body),
            data=dict(message.data),
            android=messaging.AndroidConfig(priority="high"),
        )
        dead = False

        async def call() -> None:
            nonlocal dead
            try:
                await asyncio.to_thread(messaging.send, fcm_message, app=app)
            except Exception as exc:
                if _is_dead_token(exc):
                    dead = True
                    return
                if _is_rejected(exc):
                    raise _RejectedError from None
                raise TransientError(type(exc).__name__) from None

        kwargs: dict[str, Any] = {"breaker": self.breaker}
        if self._sleep is not None:
            kwargs["sleep"] = self._sleep
        await call_with_retries(call, **kwargs)
        return not dead


__all__ = ["DEAD_TOKEN_ERRORS", "DeviceTokens", "FcmPushSender", "Firebase", "is_service_account"]
