"""``verify_access_token`` + RFC 7638 ``kid`` helpers (task P1-03 R1, R6)."""

from __future__ import annotations

import time
from typing import Any
from uuid import UUID, uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey

from citypulse_common.auth import (
    AUDIENCE,
    ISSUER,
    SERVICE_UNAVAILABLE,
    TOKEN_EXPIRED,
    TOKEN_INVALID,
    AuthError,
    Principal,
    StaticKeySource,
    jwk_thumbprint,
    rsa_public_jwk,
    verify_access_token,
)

DROP = object()
PHONE = "+201000000001"


@pytest.fixture(scope="module")
def key() -> RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture(scope="module")
def other_key() -> RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def keys(key: RSAPrivateKey) -> StaticKeySource:
    return StaticKeySource([key.public_key()])


def kid_of(key: RSAPrivateKey) -> str:
    return rsa_public_jwk(key.public_key())["kid"]


def mint(key: Any, *, kid: str | None = None, algorithm: str = "RS256", **overrides: Any) -> str:
    now = int(time.time())
    claims: dict[str, Any] = {
        "sub": str(uuid4()),
        "role": "MANAGER",
        "kyc_status": "VERIFIED",
        "phone": PHONE,
        "iss": ISSUER,
        "aud": AUDIENCE,
        "iat": now,
        "exp": now + 900,
        "jti": uuid4().hex,
    }
    claims.update(overrides)
    claims = {k: v for k, v in claims.items() if v is not DROP}
    if kid is None and isinstance(key, RSAPrivateKey):
        kid = kid_of(key)
    headers = {"kid": kid} if kid else None
    return jwt.encode(claims, key, algorithm=algorithm, headers=headers)


async def code_of(token: str, keys: StaticKeySource) -> str:
    with pytest.raises(AuthError) as info:
        await verify_access_token(token, keys)
    return info.value.code


# ---------------------------------------------------------------- kid (RFC 7638)
def test_thumbprint_matches_rfc7638_example() -> None:
    # RFC 7638 §3.1: the example RSA key and its SHA-256 thumbprint.
    jwk = {
        "kty": "RSA",
        "n": (
            "0vx7agoebGcQSuuPiLJXZptN9nndrQmbXEps2aiAFbWhM78LhWx4cbbfAAtVT86zwu1RK7aPFFxuhDR1L6tSoc_B"
            "JECPebWKRXjBZCiFV4n3oknjhMstn64tZ_2W-5JsGY4Hc5n9yBXArwl93lqt7_RN5w6Cf0h4QyQ5v-65YGjQR0_FD"
            "W2QvzqY368QQMicAtaSqzs8KJZgnYb9c7d0zgdAZHzu6qMQvRL5hajrn1n91CbOpbISD08qNLyrdkt-bFTWhAI4vM"
            "QFh6WeZu0fM4lFd2NcRwr3XPksINHaQ-G_xBniIqbw0Ls1jF44-csFCur-kEgU8awapJzKnqDKgw"
        ),
        "e": "AQAB",
        "alg": "RS256",
        "kid": "2011-04-29",
    }
    assert jwk_thumbprint(jwk) == "NzbLsXh8uDCcd-6MNwXF4W_7noWXFZAfHkxZsRGC9Xs"


def test_public_jwk_shape(key: RSAPrivateKey) -> None:
    jwk = rsa_public_jwk(key.public_key())
    assert set(jwk) == {"kty", "n", "e", "kid", "alg", "use"}
    assert (jwk["kty"], jwk["alg"], jwk["use"], jwk["e"]) == ("RSA", "RS256", "sig", "AQAB")
    assert jwk["kid"] == jwk_thumbprint(jwk)
    assert "=" not in jwk["n"]


# ---------------------------------------------------------------- happy path
async def test_valid_token_returns_principal(key: RSAPrivateKey, keys: StaticKeySource) -> None:
    sub = uuid4()
    principal = await verify_access_token(
        mint(key, sub=str(sub), role="DISPATCHER", kyc_status="UNVERIFIED"), keys
    )
    assert principal == Principal(sub=sub, role="DISPATCHER", kyc_status="UNVERIFIED", phone=PHONE)
    assert isinstance(principal.sub, UUID)


async def test_principal_repr_hides_phone(key: RSAPrivateKey, keys: StaticKeySource) -> None:
    principal = await verify_access_token(mint(key), keys)
    assert PHONE not in repr(principal)
    assert "phone" not in repr(principal)


async def test_expired_within_leeway_is_accepted(key: RSAPrivateKey, keys: StaticKeySource) -> None:
    now = int(time.time())
    await verify_access_token(mint(key, iat=now - 920, exp=now - 20), keys)


# ---------------------------------------------------------------- rejections
async def test_expired_token(key: RSAPrivateKey, keys: StaticKeySource) -> None:
    now = int(time.time())
    assert await code_of(mint(key, iat=now - 1000, exp=now - 60), keys) == TOKEN_EXPIRED


async def test_unknown_kid(key: RSAPrivateKey, keys: StaticKeySource) -> None:
    assert await code_of(mint(key, kid="not-a-known-kid"), keys) == TOKEN_INVALID


async def test_missing_kid(key: RSAPrivateKey, keys: StaticKeySource) -> None:
    token = jwt.encode({"sub": str(uuid4())}, key, algorithm="RS256")
    assert await code_of(token, keys) == TOKEN_INVALID


async def test_signed_by_another_key_with_our_kid(
    key: RSAPrivateKey, other_key: RSAPrivateKey, keys: StaticKeySource
) -> None:
    assert await code_of(mint(other_key, kid=kid_of(key)), keys) == TOKEN_INVALID


async def test_hs256_is_rejected(key: RSAPrivateKey, keys: StaticKeySource) -> None:
    token = mint("a-shared-secret-of-32-bytes-min!!", kid=kid_of(key), algorithm="HS256")
    assert await code_of(token, keys) == TOKEN_INVALID


async def test_alg_none_is_rejected(key: RSAPrivateKey, keys: StaticKeySource) -> None:
    token = mint(None, kid=kid_of(key), algorithm="none")
    assert await code_of(token, keys) == TOKEN_INVALID


@pytest.mark.parametrize(
    ("claim", "value"),
    [
        ("aud", "someone-else"),
        ("iss", "evil-issuer"),
        ("sub", "not-a-uuid"),
        ("role", "ADMIN"),
        ("kyc_status", "MAYBE"),
        ("phone", ""),
    ],
)
async def test_wrong_claim_values(
    key: RSAPrivateKey, keys: StaticKeySource, claim: str, value: str
) -> None:
    assert await code_of(mint(key, **{claim: value}), keys) == TOKEN_INVALID


@pytest.mark.parametrize(
    "claim", ["exp", "iat", "sub", "iss", "aud", "role", "kyc_status", "phone"]
)
async def test_missing_required_claim(
    key: RSAPrivateKey, keys: StaticKeySource, claim: str
) -> None:
    dropped: dict[str, Any] = {claim: DROP}
    assert await code_of(mint(key, **dropped), keys) == TOKEN_INVALID


@pytest.mark.parametrize("token", ["", "garbage", "a.b.c", "eyJhbGciOiJSUzI1NiJ9.e30.x"])
async def test_malformed_token(keys: StaticKeySource, token: str) -> None:
    assert await code_of(token, keys) == TOKEN_INVALID


async def test_no_keys_loaded_is_503(key: RSAPrivateKey) -> None:
    with pytest.raises(AuthError) as info:
        await verify_access_token(mint(key), StaticKeySource([]))
    assert (info.value.code, info.value.status) == (SERVICE_UNAVAILABLE, 503)


async def test_error_text_never_contains_the_token(key: RSAPrivateKey) -> None:
    token = mint(key, aud="x")
    with pytest.raises(AuthError) as info:
        await verify_access_token(token, StaticKeySource([key.public_key()]))
    assert token not in str(info.value)
    assert token not in (info.value.detail or "")
