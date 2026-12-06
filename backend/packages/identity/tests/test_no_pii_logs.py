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

from identity.domain.users import Role
from identity.main import DeviceTokenPathFilter

World = Any

PHONE_LOCAL = "01000000099"
PHONE_E164 = "+201000000099"
PASSWORD = "Secret-pass-2026"
NEW_PASSWORD = "Other-pass-2026"
FCM = "fcm-secret-token-abc123"


def _record_text(record: logging.LogRecord) -> str:
    parts = [record.getMessage()]
    parts.extend(f"{k}={v!r}" for k, v in record.__dict__.items() if k not in {"msg", "args"})
    return "\n".join(parts)


def test_onboarding_flow_logs_no_pii(
    api: TestClient,
    world: World,
    bearer: Callable[..., dict[str, str]],
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)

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
    # httpx* records come from the TestClient (the caller), not from the service.
    service_records = [r for r in caplog.records if not r.name.startswith("httpx")]
    staff_created = [e for e in world.audit.entries if e.action == "STAFF_CREATED"]
    assert staff_created, "the staff call must have run"
    for record in service_records:
        text = _record_text(record)
        for secret in secrets:
            assert secret not in text, f"{record.name}: leaked a secret value"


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
