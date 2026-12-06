"""FastAPI guard dependencies: problem+json codes of D-M3-18 (task P1-03 R1, R6)."""

from __future__ import annotations

import time
from typing import Annotated, Any
from uuid import uuid4

import httpx
import jwt
import pytest
import respx
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from citypulse_common.auth import (
    AUDIENCE,
    ISSUER,
    JwksCache,
    Principal,
    StaticKeySource,
    current_principal,
    jwks_lifespan,
    require_kyc_verified,
    require_roles,
    rsa_public_jwk,
    set_key_source,
)
from citypulse_common.problems import PROBLEM_MEDIA_TYPE, install_problem_handlers

PHONE = "+201000000002"


@pytest.fixture(scope="module")
def key() -> RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def mint(key: RSAPrivateKey, **overrides: Any) -> str:
    now = int(time.time())
    claims: dict[str, Any] = {
        "sub": str(uuid4()),
        "role": "CITIZEN",
        "kyc_status": "VERIFIED",
        "phone": PHONE,
        "iss": ISSUER,
        "aud": AUDIENCE,
        "iat": now,
        "exp": now + 900,
    }
    claims.update(overrides)
    return jwt.encode(
        claims, key, algorithm="RS256", headers={"kid": rsa_public_jwk(key.public_key())["kid"]}
    )


def build_app(keys: StaticKeySource | None) -> FastAPI:
    app = FastAPI()
    install_problem_handlers(app)
    if keys is not None:
        set_key_source(app, keys)

    @app.get("/me")
    async def me(principal: Annotated[Principal, Depends(current_principal)]) -> dict[str, str]:
        return {"sub": str(principal.sub), "role": principal.role}

    @app.get("/manager", dependencies=[Depends(require_roles("MANAGER"))])
    async def manager_only() -> dict[str, bool]:
        return {"ok": True}

    @app.get("/kyc", dependencies=[Depends(require_kyc_verified)])
    async def kyc_only() -> dict[str, bool]:
        return {"ok": True}

    return app


@pytest.fixture
def client(key: RSAPrivateKey) -> TestClient:
    return TestClient(build_app(StaticKeySource([key.public_key()])))


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def assert_problem(resp: Any, status: int, code: str) -> dict[str, Any]:
    assert resp.status_code == status
    assert resp.headers["content-type"] == PROBLEM_MEDIA_TYPE
    body: dict[str, Any] = resp.json()
    assert body["code"] == code
    assert body["status"] == status
    assert body["type"] == "https://citypulse.local/problems/" + code.lower().replace("_", "-")
    return body


def test_missing_token_is_auth_required_with_www_authenticate(client: TestClient) -> None:
    resp = client.get("/me")
    assert_problem(resp, 401, "AUTH_REQUIRED")
    assert resp.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize("header", ["Basic dXNlcjpwYXNz", "Bearer", "Bearer "])
def test_non_bearer_or_empty_is_auth_required(client: TestClient, header: str) -> None:
    assert_problem(client.get("/me", headers={"Authorization": header}), 401, "AUTH_REQUIRED")


def test_valid_token_passes(client: TestClient, key: RSAPrivateKey) -> None:
    resp = client.get("/me", headers=bearer(mint(key, role="WORKER")))
    assert resp.status_code == 200
    assert resp.json()["role"] == "WORKER"


def test_invalid_token(client: TestClient) -> None:
    resp = client.get("/me", headers=bearer("not.a.jwt"))
    assert_problem(resp, 401, "TOKEN_INVALID")
    assert resp.headers["www-authenticate"].startswith("Bearer")


def test_expired_token(client: TestClient, key: RSAPrivateKey) -> None:
    now = int(time.time())
    resp = client.get("/me", headers=bearer(mint(key, iat=now - 2000, exp=now - 100)))
    assert_problem(resp, 401, "TOKEN_EXPIRED")


def test_wrong_role_is_403(client: TestClient, key: RSAPrivateKey) -> None:
    body = assert_problem(
        client.get("/manager", headers=bearer(mint(key, role="CITIZEN"))),
        403,
        "AUTH_ROLE_FORBIDDEN",
    )
    assert body["retryable"] is False


def test_right_role_passes(client: TestClient, key: RSAPrivateKey) -> None:
    assert client.get("/manager", headers=bearer(mint(key, role="MANAGER"))).status_code == 200


def test_kyc_required(client: TestClient, key: RSAPrivateKey) -> None:
    token = mint(key, kyc_status="PENDING")
    assert_problem(client.get("/kyc", headers=bearer(token)), 403, "KYC_REQUIRED")
    assert client.get("/kyc", headers=bearer(mint(key))).status_code == 200


def test_no_keys_is_503_retryable(key: RSAPrivateKey) -> None:
    client = TestClient(build_app(None))
    body = assert_problem(client.get("/me", headers=bearer(mint(key))), 503, "SERVICE_UNAVAILABLE")
    assert body["retryable"] is True


def test_error_bodies_never_echo_token_or_phone(client: TestClient, key: RSAPrivateKey) -> None:
    token = mint(key, aud="wrong")
    resp = client.get("/manager", headers=bearer(token))
    assert token not in resp.text
    resp = client.get("/manager", headers=bearer(mint(key)))
    assert PHONE not in resp.text


def test_require_roles_rejects_unknown_role() -> None:
    with pytest.raises(ValueError, match="require_roles"):
        require_roles("ADMIN")
    with pytest.raises(ValueError, match="require_roles"):
        require_roles()


@respx.mock
def test_jwks_lifespan_loads_keys_and_guards_routes(key: RSAPrivateKey) -> None:
    url = "http://identity.test/api/identity/.well-known/jwks.json"
    respx.get(url).mock(
        return_value=httpx.Response(200, json={"keys": [rsa_public_jwk(key.public_key())]})
    )
    cache = JwksCache(url)
    app = FastAPI(lifespan=jwks_lifespan(cache=cache))
    install_problem_handlers(app)

    @app.get("/manager", dependencies=[Depends(require_roles("MANAGER"))])
    async def manager_only() -> dict[str, bool]:
        return {"ok": True}

    with TestClient(app) as client:
        deadline = time.monotonic() + 5
        while not cache.has_keys() and time.monotonic() < deadline:
            time.sleep(0.01)
        assert client.get("/manager", headers=bearer(mint(key, role="MANAGER"))).status_code == 200
        assert_problem(
            client.get("/manager", headers=bearer(mint(key))), 403, "AUTH_ROLE_FORBIDDEN"
        )
