"""Session + Profile controllers through HTTP (task P1-03 R3, R6, AC2, AC3).

Every response goes through ``ScanningClient`` (conftest), which fails the test if a body contains
``phone_number``, ``password_hash``, ``token_hash`` or a seed phone number.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
import pytest
from fastapi.testclient import TestClient

from identity.domain.users import KycStatus, Role

World = Any  # the `world` fixture of conftest.py
PASSWORD = "CityPulse-dev-2026"
PREFIX = "/api/identity"


def problem(resp: Any, status: int, code: str) -> dict[str, Any]:
    assert resp.status_code == status, resp.text
    assert resp.headers["content-type"] == "application/problem+json"
    body: dict[str, Any] = resp.json()
    assert body["code"] == code
    return body


def login(api: TestClient, phone: str = "01000000001", password: str = PASSWORD) -> Any:
    return api.post(f"{PREFIX}/auth/login", json={"phone_number": phone, "password": password})


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


# ---------------------------------------------------------------- login
def test_login_ok(api: TestClient, world: World) -> None:
    user = world.users.add(name="Mona Manager")
    resp = login(api)
    assert resp.status_code == 200
    body = resp.json()
    assert set(body) == {"access_token", "refresh_token", "expires_in", "user"}
    assert body["expires_in"] == 900
    assert body["user"] == {
        "id": str(user.id),
        "full_name": "Mona Manager",
        "role": "MANAGER",
        "kyc_status": "VERIFIED",
    }
    claims = jwt.decode(body["access_token"], options={"verify_signature": False})
    assert claims["sub"] == str(user.id)


def test_login_wrong_password_and_unknown_phone_look_the_same(
    api: TestClient, world: World
) -> None:
    world.users.add()
    wrong = problem(login(api, password="wrong-password-1"), 401, "INVALID_CREDENTIALS")
    unknown = problem(login(api, phone="01099999999"), 401, "INVALID_CREDENTIALS")
    for body in (wrong, unknown):
        body.pop("trace_id")
    assert wrong == unknown
    assert world.hasher.dummy_verifies == 1


def test_login_disabled_account_is_403(api: TestClient, world: World) -> None:
    world.users.add(active=False)
    problem(login(api), 403, "ACCOUNT_DISABLED")


def test_login_validation_is_problem_json(api: TestClient) -> None:
    resp = api.post(f"{PREFIX}/auth/login", json={"phone_number": "01000000001"})
    body = problem(resp, 422, "VALIDATION_FAILED")
    assert "01000000001" not in resp.text
    assert body["errors"][0]["field"] == "body.password"


def test_login_audit_has_no_password_and_masked_phone(api: TestClient, world: World) -> None:
    world.users.add()
    login(api, password="wrong-password-1")
    login(api)
    assert [e.action for e in world.audit.entries] == ["LOGIN_FAILED", "LOGIN_SUCCEEDED"]
    text = repr([e.details for e in world.audit.entries])
    assert "wrong-password-1" not in text
    assert PASSWORD not in text
    assert "+201000000001" not in text


# ---------------------------------------------------------------- refresh
def test_refresh_rotation(api: TestClient, world: World) -> None:
    world.users.add()
    first = login(api).json()
    resp = api.post(f"{PREFIX}/auth/refresh", json={"refresh_token": first["refresh_token"]})
    assert resp.status_code == 200
    second = resp.json()
    assert set(second) == {"access_token", "refresh_token"}
    assert second["refresh_token"] != first["refresh_token"]
    assert api.get(f"{PREFIX}/me", headers=bearer(second["access_token"])).status_code == 200


def test_reused_refresh_token_is_token_revoked_and_revokes_all(
    api: TestClient, world: World
) -> None:
    user = world.users.add()
    first = login(api).json()
    second = api.post(
        f"{PREFIX}/auth/refresh", json={"refresh_token": first["refresh_token"]}
    ).json()

    replay = api.post(f"{PREFIX}/auth/refresh", json={"refresh_token": first["refresh_token"]})
    body = problem(replay, 401, "TOKEN_REVOKED")
    assert body["type"] == "https://citypulse.local/problems/token-revoked"
    assert world.tokens.active(user.id) == 0
    # the legitimately rotated token is dead too (D6-2: reuse revokes all)
    problem(
        api.post(f"{PREFIX}/auth/refresh", json={"refresh_token": second["refresh_token"]}),
        401,
        "TOKEN_REVOKED",
    )


def test_refresh_unknown_is_token_invalid(api: TestClient) -> None:
    problem(
        api.post(f"{PREFIX}/auth/refresh", json={"refresh_token": "nope"}), 401, "TOKEN_INVALID"
    )


def test_refresh_expired_is_token_expired(api: TestClient, world: World) -> None:

    world.users.add()
    first = login(api).json()
    world.clock.advance(timedelta(days=31))
    problem(
        api.post(f"{PREFIX}/auth/refresh", json={"refresh_token": first["refresh_token"]}),
        401,
        "TOKEN_EXPIRED",
    )


def test_refresh_for_disabled_user_is_account_disabled(api: TestClient, world: World) -> None:
    user = world.users.add()
    first = login(api).json()
    world.users.update(user.id, is_active=False)
    problem(
        api.post(f"{PREFIX}/auth/refresh", json={"refresh_token": first["refresh_token"]}),
        403,
        "ACCOUNT_DISABLED",
    )


# ---------------------------------------------------------------- logout
def test_logout_is_idempotent(api: TestClient, world: World) -> None:
    user = world.users.add()
    tokens = login(api).json()
    for _ in range(2):
        resp = api.post(
            f"{PREFIX}/auth/logout",
            json={"refresh_token": tokens["refresh_token"]},
            headers=bearer(tokens["access_token"]),
        )
        assert resp.status_code == 204
        assert resp.content == b""
    assert world.tokens.active(user.id) == 0
    problem(
        api.post(f"{PREFIX}/auth/refresh", json={"refresh_token": tokens["refresh_token"]}),
        401,
        "TOKEN_REVOKED",
    )


def test_logout_requires_sign_in(api: TestClient) -> None:
    resp = api.post(f"{PREFIX}/auth/logout", json={"refresh_token": "x"})
    problem(resp, 401, "AUTH_REQUIRED")


# ---------------------------------------------------------------- JWKS
def test_jwks_shape_cache_header_and_kid_equals_token_header(api: TestClient, world: World) -> None:
    world.users.add()
    resp = api.get(f"{PREFIX}/.well-known/jwks.json")
    assert resp.status_code == 200
    assert resp.headers["cache-control"] == "public, max-age=300"
    keys = resp.json()["keys"]
    assert len(keys) == 1
    assert set(keys[0]) == {"kty", "n", "e", "kid", "alg", "use"}
    assert (keys[0]["kty"], keys[0]["alg"], keys[0]["use"]) == ("RSA", "RS256", "sig")
    token = login(api).json()["access_token"]
    assert jwt.get_unverified_header(token)["kid"] == keys[0]["kid"]


def test_jwks_is_public(api: TestClient) -> None:
    assert api.get(f"{PREFIX}/.well-known/jwks.json").status_code == 200


# ---------------------------------------------------------------- /me
def test_me_without_token_is_auth_required(api: TestClient) -> None:
    resp = api.get(f"{PREFIX}/me")
    problem(resp, 401, "AUTH_REQUIRED")
    assert resp.headers["www-authenticate"] == "Bearer"


def test_me_returns_profile_from_the_database(api: TestClient, world: World) -> None:
    user = world.users.add(role=Role.CITIZEN, kyc=KycStatus.PENDING, name="Ali Citizen")
    token = login(api).json()["access_token"]
    world.users.update(user.id, kyc_status=KycStatus.VERIFIED)
    resp = api.get(f"{PREFIX}/me", headers=bearer(token))
    assert resp.status_code == 200
    assert resp.json() == {
        "id": str(user.id),
        "full_name": "Ali Citizen",
        "role": "CITIZEN",
        "kyc_status": "VERIFIED",
        "address": None,
    }


def test_me_with_expired_or_forged_token(api: TestClient, world: World, previous_key: Any) -> None:
    user = world.users.add()
    issued = datetime.fromtimestamp(int(time.time()) - 2000, tz=UTC)
    expired = world.signer.issue_access_token(user, issued)
    problem(api.get(f"{PREFIX}/me", headers=bearer(expired)), 401, "TOKEN_EXPIRED")
    forged = jwt.encode(
        {"sub": "x"}, previous_key, algorithm="RS256", headers={"kid": world.signer.kid}
    )
    problem(api.get(f"{PREFIX}/me", headers=bearer(forged)), 401, "TOKEN_INVALID")


def test_me_for_deleted_user_is_404(api: TestClient, world: World) -> None:
    user = world.users.add()
    token = login(api).json()["access_token"]
    del world.users.by_id[user.id]
    problem(api.get(f"{PREFIX}/me", headers=bearer(token)), 404, "NOT_FOUND")


# ---------------------------------------------------------------- OpenAPI
def test_openapi_documents_session_and_profile_routes(api: TestClient) -> None:
    doc = api.get(f"{PREFIX}/openapi.json").json()
    paths = doc["paths"]
    expected = {
        "/api/identity/auth/login": ("post", "Session"),
        "/api/identity/auth/refresh": ("post", "Session"),
        "/api/identity/auth/logout": ("post", "Session"),
        "/api/identity/.well-known/jwks.json": ("get", "Session"),
        "/api/identity/me": ("get", "Profile"),
    }
    for path, (method, tag) in expected.items():
        op = paths[path][method]
        assert op["tags"] == [tag]
        assert op["summary"]
    assert "BearerJWT" in doc["components"]["securitySchemes"]


@pytest.mark.parametrize("path", ["/auth/login", "/auth/refresh", "/auth/logout", "/me"])
def test_app_without_lifespan_is_503_not_500(path: str) -> None:
    from identity.main import create_app

    client = TestClient(create_app(), raise_server_exceptions=False)  # lifespan not started
    resp = client.request("GET" if path == "/me" else "POST", PREFIX + path, json={})
    assert resp.status_code in {401, 422, 503}
