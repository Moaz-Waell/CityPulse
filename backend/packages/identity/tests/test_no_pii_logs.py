"""No phone number, OTP code, password, token, FCM token or address text in any log record
(task P2-01 R9, R10; CLAUDE.md §1 rule 5, QA 5.3).

Checks the **raw** records (message + every ``extra`` attribute), not the formatted lines: the
redacting formatter would otherwise hide a leak and the test would prove nothing.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from identity.adapters.geocode_cache import CachedGeocoder
from identity.domain.address import AddressService
from identity.domain.users import Role
from identity.main import DeviceTokenPathFilter, create_app

World = Any

PHONE_LOCAL = "01000000099"
PHONE_E164 = "+201000000099"
PASSWORD = "Secret-pass-2026"
NEW_PASSWORD = "Other-pass-2026"
FCM = "fcm-secret-token-abc123"


def _record_text(record: logging.LogRecord) -> str:
    parts = [record.getMessage()]
    parts.extend(f"{k}={v!r}" for k, v in record.__dict__.items() if k not in {"msg", "args"})
    if record.exc_info:
        parts.append(logging.Formatter().formatException(record.exc_info))
    return "\n".join(parts)


def _service_records(caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
    # httpx* records come from the TestClient (the caller), not from the service.
    return [r for r in caplog.records if not r.name.startswith("httpx")]


class DictStore:
    def __init__(self) -> None:
        self.values: dict[str, str] = {}

    async def get(self, name: str) -> str | None:
        return self.values.get(name)

    async def set(self, name: str, value: str, *, ex: int | None = None) -> bool:
        self.values[name] = value
        return True


@pytest.fixture
def logging_api(world: World) -> Any:
    """The normal wiring, but the address lookup goes through the real cache adapter (which logs
    provider / cache hit / latency), so the flow produces service log records to inspect."""
    services = world.services()
    services.address = AddressService(
        geocoder=CachedGeocoder(world.geocoder, DictStore(), "fake"), repository=world.users
    )
    with TestClient(create_app(services=services)) as client:
        yield client


def test_onboarding_flow_logs_no_pii(
    logging_api: TestClient,
    world: World,
    bearer: Callable[..., dict[str, str]],
    caplog: pytest.LogCaptureFixture,
) -> None:
    api = logging_api
    caplog.set_level(logging.DEBUG)
    world.geocoder.result = type(world.geocoder.result)(
        "Giza-secret-gov", "Dokki-secret", "Tahrir-secret-street"
    )

    otp = api.post(
        "/api/identity/otp/request", json={"phone_number": PHONE_LOCAL, "purpose": "SIGNUP"}
    ).json()
    code = world.jobs.codes_for(PHONE_E164)[-1]
    api.post(  # a wrong code first
        "/api/identity/signup",
        json={
            "otp_id": otp["otp_id"],
            "code": f"{(int(code) + 1) % 1_000_000:06d}",
            "full_name": "Nour Citizen",
            "phone_number": PHONE_LOCAL,
            "password": PASSWORD,
        },
    )
    signed = api.post(
        "/api/identity/signup",
        json={
            "otp_id": otp["otp_id"],
            "code": code,
            "full_name": "Nour Citizen",
            "phone_number": PHONE_LOCAL,
            "password": PASSWORD,
        },
    ).json()
    auth = {"Authorization": f"Bearer {signed['access_token']}"}
    api.put(
        "/api/identity/me/address",
        json={
            "home": {"lat": 30.0444, "lng": 31.2357},
            "governorate": "Giza-secret-gov",
            "district": "Dokki-secret",
            "street": "Tahrir-secret-street",
            "building": "B-77",
        },
        headers=auth,
    )
    for _ in range(2):  # miss, then cache hit: two "reverse geocode" records
        api.get(
            "/api/identity/address/lookup", params={"lat": 30.0444, "lng": 31.2357}, headers=auth
        )
    api.put(
        "/api/identity/me/devices", json={"fcm_token": FCM, "platform": "ANDROID"}, headers=auth
    )
    api.delete(f"/api/identity/me/devices/{FCM}", headers=auth)
    manager = world.users.add(phone="+201000000001", role=Role.MANAGER)
    api.post(
        "/api/identity/staff",
        json={"full_name": "Wael Worker", "phone_number": "01000000066", "role": "WORKER"},
        headers=bearer(manager),
    )
    world.clock.advance(timedelta(seconds=61))  # tokens issued after this would be "future"
    reset = api.post(
        "/api/identity/otp/request", json={"phone_number": PHONE_LOCAL, "purpose": "RESET"}
    ).json()
    api.post(
        "/api/identity/auth/password-reset",
        json={
            "otp_id": reset["otp_id"],
            "code": world.jobs.codes_for(PHONE_E164)[-1],
            "new_password": NEW_PASSWORD,
        },
    )

    secrets = [
        PHONE_LOCAL,
        PHONE_E164,
        "1000000099",
        "+201000000066",
        "01000000066",
        PASSWORD,
        NEW_PASSWORD,
        FCM,
        signed["access_token"],
        signed["refresh_token"],
        "Giza-secret-gov",
        "Tahrir-secret-street",
        *world.jobs.codes_for(PHONE_E164),
    ]
    service_records = _service_records(caplog)
    assert [r for r in service_records if r.getMessage() == "reverse geocode"], "no records seen"
    staff_created = [e for e in world.audit.entries if e.action == "STAFF_CREATED"]
    assert staff_created, "the staff call must have run"
    for record in service_records:
        text = _record_text(record)
        for secret in secrets:
            assert secret not in text, f"{record.name}: leaked a secret value"


def test_unhandled_error_on_device_path_logs_no_token(
    world: World,
    bearer: Callable[..., dict[str, str]],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A 500 on DELETE /me/devices/{token}: the problem handler logs ``path`` + the traceback."""

    async def boom(user_id: Any, fcm_token: str) -> None:
        raise RuntimeError("database unavailable")

    world.devices.delete_for_user = boom
    user = world.users.add(phone="+201000000009", role=Role.CITIZEN)
    caplog.set_level(logging.DEBUG)
    with TestClient(create_app(services=world.services()), raise_server_exceptions=False) as api:
        response = api.delete(f"/api/identity/me/devices/{FCM}", headers=bearer(user))

    assert response.status_code == 500
    assert response.json()["code"] == "INTERNAL_ERROR"
    # the body's `instance` is the route template, never the token (P6-04 R6)
    assert response.json()["instance"] == "/api/identity/me/devices/{fcm_token}"
    assert FCM not in response.text
    errors = [r for r in _service_records(caplog) if r.name == "citypulse.problems"]
    assert errors, "the 500 handler should have logged"
    assert getattr(errors[0], "path", None) == "/api/identity/me/devices/[REDACTED]"
    for record in _service_records(caplog):
        assert FCM not in _record_text(record)


def test_access_log_filter_masks_fcm_token_in_path() -> None:
    record = logging.LogRecord(
        "uvicorn.access",
        logging.INFO,
        __file__,
        1,
        '%s - "%s %s HTTP/%s" %d',
        ("10.0.0.1:5000", "DELETE", f"/api/identity/me/devices/{FCM}", "1.1", 204),
        None,
    )
    assert DeviceTokenPathFilter().filter(record) is True
    message = record.getMessage()
    assert FCM not in message
    assert "/api/identity/me/devices/[REDACTED]" in message
