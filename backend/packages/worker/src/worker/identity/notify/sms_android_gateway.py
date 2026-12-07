"""``SMS_PROVIDER=android_gateway``: SMS Gateway for Android on the team phone (ADR-012).

Local-server API (checked against the app docs, 2026-12-06; same as M3 Human Setup Guide H-02):
``POST {SMS_GATEWAY_URL}/messages`` (alias of ``/message``), HTTP basic auth, JSON
``{"textMessage": {"text": …}, "phoneNumbers": ["+20…"]}``. The app answers ``202`` (older
builds ``200``) with the stored message, whose ``id`` proves it was queued on the phone.

* 2xx with an ``id`` → sent. 2xx without one → permanent (the phone may already have sent it, so
  a retry could send twice).
* timeout, connection error, 5xx, 429 → retried (``Retry-After`` honoured up to 5 s), counted by
  the breaker. Other 4xx (bad credentials, invalid number) → permanent, dead-lettered at once.

Neither the URL's credentials, the phone number nor the text is ever logged.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx
from pydantic import SecretStr

from worker.identity.notify.resilience import (
    CircuitBreaker,
    ProviderUnavailableError,
    Sleep,
    TransientError,
    call_with_retries,
)
from worker.identity.notify.sms import SmsMessage
from worker.runtime import PermanentError

logger = logging.getLogger("worker.identity.notify")

TIMEOUT = httpx.Timeout(5.0)


class SmsRejectedError(PermanentError):
    """The gateway refused the message (4xx other than 429) or gave no message id."""


def _retry_after(response: httpx.Response) -> float | None:
    value = response.headers.get("Retry-After")
    if value is None:
        return None
    try:
        return float(value)
    except ValueError:
        return None


class AndroidGatewaySmsSender:
    name = "android_gateway"

    def __init__(
        self,
        *,
        url: str | None,
        username: str | None,
        password: SecretStr | None,
        breaker: CircuitBreaker | None = None,
        sleep: Sleep | None = None,
    ) -> None:
        self._url = url.rstrip("/") if url else None
        self._username = username
        self._password = password
        self.breaker = breaker or CircuitBreaker(self.name)
        self._sleep = sleep
        self._warned = False

    async def send(self, message: SmsMessage) -> None:
        if not (self._url and self._username and self._password):
            if not self._warned:
                self._warned = True
                logger.error(
                    "sms gateway not configured",
                    extra={"provider": self.name, "missing": "SMS_GATEWAY_URL/USERNAME/PASSWORD"},
                )
            raise ProviderUnavailableError(self.name)
        url, auth = f"{self._url}/messages", (self._username, self._password.get_secret_value())
        body = {"textMessage": {"text": message.text}, "phoneNumbers": [message.phone_number]}

        async def post() -> None:
            async with httpx.AsyncClient(timeout=TIMEOUT) as client:
                try:
                    response = await client.post(url, json=body, auth=auth)
                except httpx.TransportError as exc:  # timeouts and connection errors
                    raise TransientError(type(exc).__name__) from None
            self._check(response)

        kwargs: dict[str, Any] = {"breaker": self.breaker}
        if self._sleep is not None:
            kwargs["sleep"] = self._sleep
        await call_with_retries(post, **kwargs)

    @staticmethod
    def _check(response: httpx.Response) -> None:
        status = response.status_code
        if status == 429 or status >= 500:
            raise TransientError(f"http {status}", retry_after=_retry_after(response))
        if not 200 <= status < 300:
            raise SmsRejectedError(f"http {status}")
        try:
            reply = response.json()
        except ValueError:
            reply = None
        if not (isinstance(reply, dict) and reply.get("id")):
            raise SmsRejectedError("no message id in the reply")


__all__ = ["AndroidGatewaySmsSender", "SmsRejectedError"]
