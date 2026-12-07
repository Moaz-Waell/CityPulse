"""OTP request, sign-up and password reset through the API (task P2-01 R1-R3, R10).

Runs against the in-memory fakes of ``conftest.py`` (real controllers, real use cases, real RS256
signer). The fake clock drives the 60 s, hourly and 300 s windows.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from identity.domain.users import KycStatus, Role

World = Any  # the `world` fixture of conftest.py
PASSWORD = "CityPulse-dev-2026"

NEW_PHONE = "+201000000099"
NEW_LOCAL = "01000000099"
UNKNOWN_PHONE = "+201000000098"
STRONG = "New-pass-2026"


def request_otp(api: TestClient, phone: str, purpose: str = "SIGNUP") -> Any:
    return api.post("/api/identity/otp/request", json={"phone_number": phone, "purpose": purpose})


def signup_body(otp_id: str, code: str, **over: Any) -> dict[str, Any]:
    body = {
        "otp_id": otp_id,
        "code": code,
        "full_name": "  Nour Citizen  ",
        "phone_number": NEW_LOCAL,
        "password": STRONG,
    }
    body.update(over)
    return body


def wrong(code: str) -> str:
    return f"{(int(code) + 1) % 1_000_000:06d}"


# ------------------------------------------------------------------ R1 /otp/request
def test_otp_request_returns_202_and_publishes_notify_sms(api: TestClient, world: World) -> None:
    response = request_otp(api, NEW_LOCAL)

    assert response.status_code == 202
    body = response.json()
    assert body["expires_in"] == 300
    assert body["resend_after"] == 60
    [job] = world.jobs.jobs
    assert job.kind == "sms"
    assert job.fields["phone_number"] == NEW_PHONE  # normalised to E.164
    assert job.fields["template"] == "OTP_SIGNUP"
    assert job.fields["dedupe_key"] == body["otp_id"]
    code = job.fields["params"]["code"]
    assert len(code) == 6
    assert code.isdigit()
    assert job.fields["params"]["expires_in_min"] == 5
    row = world.otps.rows[next(iter(world.otps.rows))]
    assert str(row.id) == body["otp_id"]
    assert row.code_hash == "fake$" + code  # hashed through the PasswordHasher port
    assert row.expires_at - row.created_at == timedelta(seconds=300)
    assert row.attempt_count == 0


def test_reset_template_for_registered_phone(api: TestClient, world: World) -> None:
    world.users.add(phone=NEW_PHONE, role=Role.CITIZEN)
    assert request_otp(api, NEW_PHONE, "RESET").status_code == 202
    assert world.jobs.jobs[0].fields["template"] == "OTP_RESET"


def test_signup_for_registered_phone_is_409(api: TestClient, world: World) -> None:
    world.users.add(phone=NEW_PHONE, role=Role.CITIZEN)
    response = request_otp(api, NEW_PHONE)
    assert response.status_code == 409
    assert response.json()["code"] == "PHONE_ALREADY_REGISTERED"
    assert world.jobs.jobs == []


@pytest.mark.parametrize("purpose", ["LOGIN", "signup", ""])
def test_unsupported_purpose_is_422(api: TestClient, purpose: str) -> None:
    response = request_otp(api, NEW_PHONE, purpose)
    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_FAILED"


ARABIC_INDIC = "+201" + chr(0x0660) * 7 + chr(0x0669) * 2  # Arabic-Indic digits: rejected


@pytest.mark.parametrize("phone", ["12345", ARABIC_INDIC, "+44 20 7946 0000"])
def test_invalid_phone_is_422_without_echo(api: TestClient, phone: str) -> None:
    response = request_otp(api, phone)
    assert response.status_code == 422
    problem = response.json()
    assert problem["code"] == "VALIDATION_FAILED"
    assert problem["errors"][0]["field"] == "phone_number"
    assert phone not in response.text


def test_second_code_within_60_s_is_429_with_retry_after(api: TestClient, world: World) -> None:
    assert request_otp(api, NEW_PHONE).status_code == 202
    world.clock.advance(timedelta(seconds=20))

    response = request_otp(api, NEW_PHONE)

    assert response.status_code == 429
    assert response.json()["code"] == "OTP_LIMIT"
    assert response.headers["Retry-After"] == "40"
    world.clock.advance(timedelta(seconds=40))
    assert request_otp(api, NEW_PHONE).status_code == 202


def test_sixth_code_in_an_hour_is_429(api: TestClient, world: World) -> None:
    for _ in range(5):
        assert request_otp(api, NEW_PHONE).status_code == 202
        world.clock.advance(timedelta(seconds=61))

    response = request_otp(api, NEW_PHONE)
    assert response.status_code == 429
    assert response.json()["code"] == "OTP_LIMIT"
    assert int(response.headers["Retry-After"]) > 0
    world.clock.advance(timedelta(minutes=60))
    assert request_otp(api, NEW_PHONE).status_code == 202


def test_redis_down_rolls_back_the_row_and_returns_503(api: TestClient, world: World) -> None:
    world.jobs.fail = True
    response = request_otp(api, NEW_PHONE)

    assert response.status_code == 503
    problem = response.json()
    assert problem["code"] == "SERVICE_UNAVAILABLE"
    assert problem["retryable"] is True
    assert world.otps.rows == {}  # no 60 s lock-out after a failed send
    world.jobs.fail = False
    assert request_otp(api, NEW_PHONE).status_code == 202


# ------------------------------------------------------------------ RESET, no enumeration
def test_reset_for_unknown_phone_matches_known_phone_and_sends_nothing(
    api: TestClient, world: World
) -> None:
    world.users.add(phone=NEW_PHONE, role=Role.CITIZEN)

    def series(phone: str) -> list[int]:
        statuses = [request_otp(api, phone, "RESET").status_code]  # 1st
        statuses.append(request_otp(api, phone, "RESET").status_code)  # 2nd within 60 s
        for _ in range(4):  # 3rd..5th accepted, then the 6th in the hour
            world.clock.advance(timedelta(seconds=61))
            statuses.append(request_otp(api, phone, "RESET").status_code)
        return statuses

    known = series(NEW_PHONE)
    unknown = series(UNKNOWN_PHONE)

    assert known == unknown == [202, 429, 202, 202, 202, 202]
    world.clock.advance(timedelta(seconds=61))
    assert request_otp(api, NEW_PHONE, "RESET").status_code == 429  # 6th in the hour
    assert request_otp(api, UNKNOWN_PHONE, "RESET").status_code == 429
    phones = {j.fields["phone_number"] for j in world.jobs.jobs}
    assert phones == {NEW_PHONE}
    assert world.jobs.codes_for(UNKNOWN_PHONE) == []
    # rows exist for both phones (same limits), each with an Argon2 (here: fake) hash
    assert {r.phone_number for r in world.otps.rows.values()} == {NEW_PHONE, UNKNOWN_PHONE}


def test_reset_with_unknown_phone_otp_is_otp_invalid(api: TestClient, world: World) -> None:
    otp_id = request_otp(api, UNKNOWN_PHONE, "RESET").json()["otp_id"]
    response = api.post(
        "/api/identity/auth/password-reset",
        json={"otp_id": otp_id, "code": "123456", "new_password": STRONG},
    )
    assert response.status_code == 422
    assert response.json()["code"] == "OTP_INVALID"


# ------------------------------------------------------------------ R2 /signup
def _otp(api: TestClient, world: World, phone: str = NEW_PHONE) -> tuple[str, str]:
    otp_id = request_otp(api, phone).json()["otp_id"]
    return otp_id, world.jobs.codes_for(phone)[-1]


def test_signup_creates_citizen_whose_tokens_work_on_me(api: TestClient, world: World) -> None:
    otp_id, code = _otp(api, world)

    response = api.post("/api/identity/signup", json=signup_body(otp_id, code))

    assert response.status_code == 201
    body = response.json()
    assert body["user"]["role"] == "CITIZEN"
    assert body["user"]["kyc_status"] == "UNVERIFIED"
    assert body["user"]["full_name"] == "Nour Citizen"  # trimmed
    me = api.get("/api/identity/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.status_code == 200
    assert me.json()["kyc_status"] == "UNVERIFIED"
    assert me.json()["address"] is None
    refreshed = api.post(
        "/api/identity/auth/refresh", json={"refresh_token": body["refresh_token"]}
    )
    assert refreshed.status_code == 200
    user_id = body["user"]["id"]
    created = world.users.by_id[next(u for u in world.users.by_id if str(u) == user_id)]
    assert created.kyc_status is KycStatus.UNVERIFIED
    assert world.users.phone_verified_at[created.id] == world.clock.now()
    signup_audit = [e for e in world.audit.entries if e.action == "SIGNUP"]
    assert len(signup_audit) == 1
    assert signup_audit[0].actor_id == created.id
    assert "phone" not in signup_audit[0].details
    assert world.otps.rows[next(iter(world.otps.rows))].consumed_at is not None


def test_consumed_code_cannot_be_reused(api: TestClient, world: World) -> None:
    otp_id, code = _otp(api, world)
    assert api.post("/api/identity/signup", json=signup_body(otp_id, code)).status_code == 201
    again = api.post("/api/identity/signup", json=signup_body(otp_id, code))
    assert again.status_code == 422
    assert again.json()["code"] == "OTP_INVALID"


def test_unknown_otp_id_is_otp_invalid(api: TestClient) -> None:
    response = api.post("/api/identity/signup", json=signup_body(str(uuid4()), "123456"))
    assert response.status_code == 422
    assert response.json()["code"] == "OTP_INVALID"


def test_phone_mismatch_is_otp_invalid(api: TestClient, world: World) -> None:
    otp_id, code = _otp(api, world)
    response = api.post(
        "/api/identity/signup", json=signup_body(otp_id, code, phone_number="01000000097")
    )
    assert response.status_code == 422
    assert response.json()["code"] == "OTP_INVALID"


def test_reset_otp_cannot_sign_up(api: TestClient, world: World) -> None:
    world.users.add(phone=NEW_PHONE, role=Role.CITIZEN)
    otp_id = request_otp(api, NEW_PHONE, "RESET").json()["otp_id"]
    code = world.jobs.codes_for(NEW_PHONE)[-1]
    response = api.post("/api/identity/signup", json=signup_body(otp_id, code))
    assert response.status_code == 422
    assert response.json()["code"] == "OTP_INVALID"


def test_expired_code_is_410(api: TestClient, world: World) -> None:
    otp_id, code = _otp(api, world)
    world.clock.advance(timedelta(seconds=300))
    response = api.post("/api/identity/signup", json=signup_body(otp_id, code))
    assert response.status_code == 410
    assert response.json()["code"] == "OTP_EXPIRED"


def test_five_wrong_codes_lock_the_otp(api: TestClient, world: World) -> None:
    otp_id, code = _otp(api, world)
    statuses = []
    for _ in range(5):
        r = api.post("/api/identity/signup", json=signup_body(otp_id, wrong(code)))
        statuses.append((r.status_code, r.json()["code"]))
    assert statuses == [(422, "OTP_INVALID")] * 4 + [(429, "OTP_ATTEMPTS_EXCEEDED")]
    # every later try, even with the right code
    later = api.post("/api/identity/signup", json=signup_body(otp_id, code))
    assert (later.status_code, later.json()["code"]) == (429, "OTP_ATTEMPTS_EXCEEDED")


def test_right_code_on_fifth_try_still_works(api: TestClient, world: World) -> None:
    otp_id, code = _otp(api, world)
    for _ in range(4):
        api.post("/api/identity/signup", json=signup_body(otp_id, wrong(code)))
    assert api.post("/api/identity/signup", json=signup_body(otp_id, code)).status_code == 201


@pytest.mark.parametrize("password", ["short1", "onlyletters", "1234567890", " " * 10])
def test_weak_password_is_422_on_field_password(
    api: TestClient, world: World, password: str
) -> None:
    otp_id, code = _otp(api, world)
    response = api.post("/api/identity/signup", json=signup_body(otp_id, code, password=password))
    assert response.status_code == 422
    problem = response.json()
    assert problem["code"] == "VALIDATION_FAILED"
    assert problem["errors"][0]["field"] == "password"
    assert world.otps.rows[next(iter(world.otps.rows))].attempt_count == 0  # no attempt burnt


@pytest.mark.parametrize("name", ["A", "   x   ", "n" * 101])
def test_full_name_length_after_trim(api: TestClient, world: World, name: str) -> None:
    otp_id, code = _otp(api, world)
    response = api.post("/api/identity/signup", json=signup_body(otp_id, code, full_name=name))
    assert response.status_code == 422
    assert response.json()["errors"][0]["field"] == "full_name"


def test_signup_race_on_phone_is_409(api: TestClient, world: World) -> None:
    otp_id, code = _otp(api, world)
    world.users.add(phone=NEW_PHONE, role=Role.CITIZEN)  # registered after the code was sent
    response = api.post("/api/identity/signup", json=signup_body(otp_id, code))
    assert response.status_code == 409
    assert response.json()["code"] == "PHONE_ALREADY_REGISTERED"


# ------------------------------------------------------------------ R3 /auth/password-reset
def test_password_reset_revokes_refresh_tokens_and_new_password_works(
    api: TestClient, world: World
) -> None:
    world.users.add(phone=NEW_PHONE, role=Role.CITIZEN, kyc=KycStatus.UNVERIFIED)
    login = api.post(
        "/api/identity/auth/login", json={"phone_number": NEW_PHONE, "password": PASSWORD}
    ).json()
    otp_id = request_otp(api, NEW_PHONE, "RESET").json()["otp_id"]
    code = world.jobs.codes_for(NEW_PHONE)[-1]

    response = api.post(
        "/api/identity/auth/password-reset",
        json={"otp_id": otp_id, "code": code, "new_password": STRONG},
    )

    assert response.status_code == 204
    old = api.post("/api/identity/auth/refresh", json={"refresh_token": login["refresh_token"]})
    assert old.status_code == 401
    assert old.json()["code"] == "TOKEN_REVOKED"
    assert (
        api.post(
            "/api/identity/auth/login", json={"phone_number": NEW_PHONE, "password": PASSWORD}
        ).status_code
        == 401
    )
    assert (
        api.post(
            "/api/identity/auth/login", json={"phone_number": NEW_PHONE, "password": STRONG}
        ).status_code
        == 200
    )
    assert [e.action for e in world.audit.entries].count("PASSWORD_RESET") == 1


def test_password_reset_wrong_code_and_weak_password(api: TestClient, world: World) -> None:
    world.users.add(phone=NEW_PHONE, role=Role.CITIZEN)
    otp_id = request_otp(api, NEW_PHONE, "RESET").json()["otp_id"]
    code = world.jobs.codes_for(NEW_PHONE)[-1]
    weak = api.post(
        "/api/identity/auth/password-reset",
        json={"otp_id": otp_id, "code": code, "new_password": "weak"},
    )
    assert weak.status_code == 422
    assert weak.json()["errors"][0]["field"] == "new_password"
    bad = api.post(
        "/api/identity/auth/password-reset",
        json={"otp_id": otp_id, "code": wrong(code), "new_password": STRONG},
    )
    assert (bad.status_code, bad.json()["code"]) == (422, "OTP_INVALID")
    world.clock.advance(timedelta(seconds=301))
    late = api.post(
        "/api/identity/auth/password-reset",
        json={"otp_id": otp_id, "code": code, "new_password": STRONG},
    )
    assert (late.status_code, late.json()["code"]) == (410, "OTP_EXPIRED")


def test_signup_otp_cannot_reset(api: TestClient, world: World) -> None:
    otp_id, code = _otp(api, world)
    response = api.post(
        "/api/identity/auth/password-reset",
        json={"otp_id": otp_id, "code": code, "new_password": STRONG},
    )
    assert (response.status_code, response.json()["code"]) == (422, "OTP_INVALID")


def test_onboarding_routes_are_public(api: TestClient) -> None:
    """No Authorization header needed (SAD Table 4.1); missing fields are 422, never 401."""
    for path in ("/api/identity/otp/request", "/api/identity/signup"):
        response = api.post(path, json={})
        assert response.status_code == 422
        assert response.json()["code"] == "VALIDATION_FAILED"
