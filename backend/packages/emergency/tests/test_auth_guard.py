"""The shared Auth Guard inside the emergency app (task P1-03 R1, R6, QA 5.3)."""

from __future__ import annotations

import time
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey
from fastapi import Depends
from fastapi.testclient import TestClient

from citypulse_common.auth import (
    AUDIENCE,
    ISSUER,
    StaticKeySource,
    require_roles,
    rsa_public_jwk,
    set_key_source,
)
from emergency.main import API_PREFIX, create_app


@pytest.fixture(scope="module")
def key() -> RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def token(key: RSAPrivateKey, role: str) -> str:
    now = int(time.time())
    claims = {
        "sub": str(uuid4()),
        "role": role,
        "kyc_status": "VERIFIED",
        "phone": "+201000000009",
        "iss": ISSUER,
        "aud": AUDIENCE,
        "iat": now,
        "exp": now + 900,
    }
    kid = rsa_public_jwk(key.public_key())["kid"]
    return jwt.encode(claims, key, algorithm="RS256", headers={"kid": kid})


@pytest.fixture
def client(key: RSAPrivateKey) -> TestClient:
    app = create_app()
    # Lifespan (JWKS fetch from Identity) is not started here: inject the key directly.
    set_key_source(app, StaticKeySource([key.public_key()]))

    # Test-only route: never registered in the real app.
    @app.get(f"{API_PREFIX}/_test/manager-only", dependencies=[Depends(require_roles("MANAGER"))])
    async def manager_only() -> dict[str, bool]:
        return {"ok": True}

    return TestClient(app)


def test_citizen_token_is_403_auth_role_forbidden(client: TestClient, key: RSAPrivateKey) -> None:
    resp = client.get(
        f"{API_PREFIX}/_test/manager-only",
        headers={"Authorization": f"Bearer {token(key, 'CITIZEN')}"},
    )
    assert resp.status_code == 403
    assert resp.headers["content-type"] == "application/problem+json"
    assert resp.json()["code"] == "AUTH_ROLE_FORBIDDEN"


def test_manager_token_passes(client: TestClient, key: RSAPrivateKey) -> None:
    resp = client.get(
        f"{API_PREFIX}/_test/manager-only",
        headers={"Authorization": f"Bearer {token(key, 'MANAGER')}"},
    )
    assert resp.status_code == 200


def test_no_token_is_401_auth_required(client: TestClient) -> None:
    resp = client.get(f"{API_PREFIX}/_test/manager-only")
    assert resp.status_code == 401
    assert resp.json()["code"] == "AUTH_REQUIRED"
    assert resp.headers["www-authenticate"] == "Bearer"
