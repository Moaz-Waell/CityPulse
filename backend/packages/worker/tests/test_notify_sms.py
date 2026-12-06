"""R3: SMS providers. Console: OTP line only with APP_ENV=local. Android gateway: contract test
with respx (no live network): URL, method, basic auth, exact JSON body, 2xx / 4xx / 5xx /
429 / timeout handling, retries and breaker."""

from __future__ import annotations

import base64
import io
import json
from typing import Any

import httpx
import pytest
import respx
from pydantic import SecretStr

from worker.identity.notify.resilience import (
    CircuitBreaker,
    CircuitOpenError,
    ProviderUnavailableError,
    TransientError,
)
from worker.identity.notify.sms import SmsMessage, mask_phone
from worker.identity.notify.sms_android_gateway import AndroidGatewaySmsSender, SmsRejectedError
from worker.identity.notify.sms_console import ConsoleSmsSender
from worker.runtime import PermanentError

PHONE = "+201012345678"
GATEWAY = "http://192.168.1.50:8080"
OTP = SmsMessage(
    template="OTP_SIGNUP",
    phone_number=PHONE,
    text="CityPulse code: 482913. Valid 5 minutes. Do not share it.",
    otp_code="482913",
)


class Sleeps:
    def __init__(self) -> None:
        self.calls: list[float] = []

    async def __call__(self, seconds: float) -> None:
        self.calls.append(seconds)


def gateway(sleep: Sleeps | None = None, **overrides: Any) -> AndroidGatewaySmsSender:
    options: dict[str, Any] = {
        "url": GATEWAY + "/",
        "username": "sms",
        "password": SecretStr("gateway-pass"),
        "sleep": sleep or Sleeps(),
    }
    return AndroidGatewaySmsSender(**(options | overrides))


# ---------------------------------------------------------------- console
def test_mask_phone_keeps_country_code_and_last_two_digits() -> None:
    assert mask_phone(PHONE) == "+20…78"


async def test_console_prints_the_otp_only_locally(fx: Any) -> None:
    out = io.StringIO()
    await ConsoleSmsSender(is_local=True, stream=out).send(OTP)
    assert out.getvalue() == "OTP for +20…78: 482913\n"
    assert PHONE not in out.getvalue()


async def test_console_outside_local_logs_without_text_or_code(fx: Any, caplog: Any) -> None:
    out = io.StringIO()
    await ConsoleSmsSender(is_local=False, stream=out).send(OTP)
    assert out.getvalue() == ""
    assert "sms sent (console)" in caplog.text
    raw = fx.raw_logs(caplog)
    assert "482913" not in raw
    assert PHONE not in raw


async def test_console_never_prints_a_non_otp_sms(fx: Any) -> None:
    out = io.StringIO()
    message = SmsMessage(template="LATER", phone_number=PHONE, text="Your pothole was fixed")
    await ConsoleSmsSender(is_local=True, stream=out).send(message)
    assert out.getvalue() == ""


async def test_console_writes_to_real_stdout_and_flushes(
    capsys: pytest.CaptureFixture[str],
) -> None:
    await ConsoleSmsSender(is_local=True).send(OTP)
    assert capsys.readouterr().out == "OTP for +20…78: 482913\n"


# ---------------------------------------------------------------- android gateway
@respx.mock
async def test_gateway_request_contract() -> None:
    route = respx.post(f"{GATEWAY}/messages").mock(
        return_value=httpx.Response(202, json={"id": "PyDmBQZZXYmyxMwED8Fzy", "state": "Pending"})
    )
    await gateway().send(OTP)
    assert route.call_count == 1
    request = route.calls.last.request
    assert request.method == "POST"
    assert str(request.url) == f"{GATEWAY}/messages"
    expected = base64.b64encode(b"sms:gateway-pass").decode()
    assert request.headers["Authorization"] == f"Basic {expected}"
    assert request.headers["Content-Type"] == "application/json"
    assert json.loads(request.content) == {
        "textMessage": {"text": OTP.text},
        "phoneNumbers": [PHONE],
    }


@respx.mock
async def test_gateway_200_with_id_is_sent() -> None:
    respx.post(f"{GATEWAY}/messages").mock(return_value=httpx.Response(200, json={"id": "x"}))
    await gateway().send(OTP)


@respx.mock
async def test_gateway_2xx_without_id_is_permanent_and_not_retried() -> None:
    route = respx.post(f"{GATEWAY}/messages").mock(return_value=httpx.Response(202, json={}))
    with pytest.raises(SmsRejectedError):
        await gateway().send(OTP)
    assert route.call_count == 1


@pytest.mark.parametrize("status", [400, 401, 403, 404, 409])
@respx.mock
async def test_gateway_4xx_is_permanent_without_retry(status: int) -> None:
    route = respx.post(f"{GATEWAY}/messages").mock(return_value=httpx.Response(status))
    sender = gateway()
    with pytest.raises(PermanentError):
        await sender.send(OTP)
    assert route.call_count == 1
    assert sender.breaker.state == "closed"


@respx.mock
async def test_gateway_5xx_is_retried_three_times_with_backoff() -> None:
    route = respx.post(f"{GATEWAY}/messages").mock(return_value=httpx.Response(503))
    sleeps = Sleeps()
    with pytest.raises(TransientError):
        await gateway(sleeps).send(OTP)
    assert route.call_count == 4
    assert sleeps.calls == [0.5, 1.0, 2.0]


@respx.mock
async def test_gateway_recovers_after_a_5xx() -> None:
    route = respx.post(f"{GATEWAY}/messages").mock(
        side_effect=[httpx.Response(500), httpx.Response(202, json={"id": "x"})]
    )
    await gateway().send(OTP)
    assert route.call_count == 2


@respx.mock
async def test_gateway_429_honours_retry_after_up_to_five_seconds() -> None:
    respx.post(f"{GATEWAY}/messages").mock(
        side_effect=[
            httpx.Response(429, headers={"Retry-After": "3"}),
            httpx.Response(429, headers={"Retry-After": "120"}),
            httpx.Response(202, json={"id": "x"}),
        ]
    )
    sleeps = Sleeps()
    await gateway(sleeps).send(OTP)
    assert sleeps.calls == [3.0, 5.0]


@respx.mock
async def test_gateway_timeout_and_connection_errors_are_transient() -> None:
    route = respx.post(f"{GATEWAY}/messages").mock(
        side_effect=[
            httpx.ConnectTimeout("t"),
            httpx.ConnectError("refused"),
            httpx.ReadTimeout("t"),
            httpx.ConnectError("refused"),
        ]
    )
    with pytest.raises(TransientError):
        await gateway().send(OTP)
    assert route.call_count == 4


@respx.mock
async def test_gateway_breaker_opens_after_five_failed_calls_and_stops_calling() -> None:
    route = respx.post(f"{GATEWAY}/messages").mock(return_value=httpx.Response(502))
    now = [0.0]
    sender = gateway(breaker=CircuitBreaker("android_gateway", clock=lambda: now[0]))
    with pytest.raises(TransientError):  # 4 calls
        await sender.send(OTP)
    with pytest.raises(CircuitOpenError):  # 5th call fails → open; no 6th call
        await sender.send(OTP)
    assert route.call_count == 5
    assert sender.breaker.state == "open"
    with pytest.raises(CircuitOpenError):
        await sender.send(OTP)
    assert route.call_count == 5
    now[0] = 61.0  # half-open: one trial call, which succeeds and closes it
    route.mock(return_value=httpx.Response(202, json={"id": "x"}))
    await sender.send(OTP)
    assert sender.breaker.state == "closed"


@pytest.mark.parametrize(
    "missing", [{"url": None}, {"username": None}, {"password": None}, {"url": ""}]
)
@respx.mock
async def test_gateway_not_configured_is_unavailable_and_logged_once(
    missing: dict[str, Any], caplog: pytest.LogCaptureFixture
) -> None:
    sender = gateway(**missing)
    for _ in range(3):
        with pytest.raises(ProviderUnavailableError):
            await sender.send(OTP)
    assert caplog.text.count("sms gateway not configured") == 1
    assert not respx.calls


@respx.mock
async def test_gateway_logs_no_phone_text_code_or_password(fx: Any, caplog: Any) -> None:
    respx.post(f"{GATEWAY}/messages").mock(
        side_effect=[
            httpx.Response(500),
            httpx.ConnectError(f"refused {PHONE}"),
            httpx.Response(401),
        ]
    )
    with pytest.raises(PermanentError):
        await gateway().send(OTP)
    raw = fx.raw_logs(caplog)
    for secret in (PHONE, "482913", "gateway-pass", "Do not share", "refused"):
        assert secret not in raw
