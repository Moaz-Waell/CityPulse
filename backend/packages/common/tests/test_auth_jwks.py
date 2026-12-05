"""``JwksCache``: startup retry, cached keys while Identity is down, unknown-kid refetch."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any
from uuid import uuid4

import httpx
import jwt
import pytest
import respx
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey

from citypulse_common.auth import (
    AUDIENCE,
    ISSUER,
    TOKEN_INVALID,
    AuthError,
    JwksCache,
    rsa_public_jwk,
    verify_access_token,
)
from citypulse_common.logging import JsonFormatter

URL = "http://identity:8000/api/identity/.well-known/jwks.json"


@pytest.fixture(scope="module")
def current() -> RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture(scope="module")
def previous() -> RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def jwks(*keys: RSAPrivateKey) -> dict[str, Any]:
    return {"keys": [rsa_public_jwk(k.public_key()) for k in keys]}


def mint(key: RSAPrivateKey) -> str:
    now = int(time.time())
    claims = {
        "sub": str(uuid4()),
        "role": "CITIZEN",
        "kyc_status": "VERIFIED",
        "phone": "+201000000009",
        "iss": ISSUER,
        "aud": AUDIENCE,
        "iat": now,
        "exp": now + 900,
    }
    return jwt.encode(
        claims, key, algorithm="RS256", headers={"kid": rsa_public_jwk(key.public_key())["kid"]}
    )


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


async def no_sleep(_: float) -> None:
    await asyncio.sleep(0)


def cache(clock: FakeClock | None = None) -> JwksCache:
    return JwksCache(URL, sleep=no_sleep, clock=clock or FakeClock())


@respx.mock
async def test_identity_down_at_startup_retries_then_verifies(current: RSAPrivateKey) -> None:
    route = respx.get(URL).mock(
        side_effect=[
            httpx.ConnectError("identity down"),
            httpx.Response(503),
            httpx.ConnectError("still down"),
            httpx.Response(200, json=jwks(current)),
        ]
    )
    c = cache()
    token = mint(current)
    try:
        await asyncio.wait_for(c.start(), timeout=5)
        assert route.call_count == 4
        principal = await verify_access_token(token, c)
        assert principal.role == "CITIZEN"
    finally:
        await c.stop()


@respx.mock
async def test_backoff_grows_and_is_capped(current: RSAPrivateKey) -> None:
    failures: list[Any] = [httpx.ConnectError("down")] * 6
    respx.get(URL).mock(side_effect=[*failures, httpx.Response(200, json=jwks(current))])
    delays: list[float] = []

    async def record(delay: float) -> None:
        delays.append(delay)

    c = JwksCache(URL, sleep=record, initial_backoff=0.5, max_backoff=4.0)
    await c.run_until_loaded()
    await c.stop()
    assert delays == [0.5, 1.0, 2.0, 4.0, 4.0, 4.0]


@respx.mock
async def test_cached_keys_survive_identity_going_down(current: RSAPrivateKey) -> None:
    clock = FakeClock()
    route = respx.get(URL).mock(return_value=httpx.Response(200, json=jwks(current)))
    c = cache(clock)
    try:
        assert await c.refresh()
        route.side_effect = httpx.ConnectError("identity down")
        assert not await c.refresh()  # failed fetch keeps the last good keys
        clock.now += 3600
        principal = await verify_access_token(mint(current), c)
        assert principal.kyc_status == "VERIFIED"
    finally:
        await c.stop()


@respx.mock
async def test_unknown_kid_refetches_at_most_once_per_minute(
    current: RSAPrivateKey, previous: RSAPrivateKey
) -> None:
    clock = FakeClock()
    route = respx.get(URL).mock(return_value=httpx.Response(200, json=jwks(previous)))
    c = cache(clock)
    try:
        assert await c.refresh()
        assert route.call_count == 1
        stranger = mint(current)  # kid not in the cached set (e.g. Identity rotated keys)
        for _ in range(3):
            with pytest.raises(AuthError) as info:
                await verify_access_token(stranger, c)
            assert info.value.code == TOKEN_INVALID
        assert route.call_count == 2  # one on-demand refetch, not three

        # Identity now publishes the new key: after 60 s the next unknown kid refetches.
        route.return_value = httpx.Response(200, json=jwks(current, previous))
        clock.now += 59
        with pytest.raises(AuthError):
            await verify_access_token(stranger, c)
        assert route.call_count == 2
        clock.now += 1
        assert (await verify_access_token(stranger, c)).role == "CITIZEN"
        assert route.call_count == 3
    finally:
        await c.stop()


@respx.mock
async def test_previous_key_in_jwks_still_verifies(
    current: RSAPrivateKey, previous: RSAPrivateKey
) -> None:
    respx.get(URL).mock(return_value=httpx.Response(200, json=jwks(current, previous)))
    c = cache()
    try:
        assert await c.refresh()
        assert len(c.kids) == 2
        assert (await verify_access_token(mint(previous), c)).role == "CITIZEN"
        assert (await verify_access_token(mint(current), c)).role == "CITIZEN"
    finally:
        await c.stop()


@respx.mock
async def test_non_rs256_and_malformed_keys_are_ignored(current: RSAPrivateKey) -> None:
    good = rsa_public_jwk(current.public_key())
    body = {
        "keys": [
            {"kty": "oct", "k": "c2VjcmV0", "kid": "hmac"},
            {**good, "alg": "RS512", "kid": "rs512"},
            {**good, "use": "enc", "kid": "enc"},
            {"kty": "RSA", "kid": "broken", "n": "!!", "e": "AQAB"},
            good,
        ]
    }
    respx.get(URL).mock(return_value=httpx.Response(200, json=body))
    c = cache()
    try:
        assert await c.refresh()
        assert c.kids == [good["kid"]]
    finally:
        await c.stop()


@respx.mock
async def test_empty_or_invalid_document_keeps_previous_keys(current: RSAPrivateKey) -> None:
    route = respx.get(URL).mock(return_value=httpx.Response(200, json=jwks(current)))
    c = cache()
    try:
        assert await c.refresh()
        for bad in (httpx.Response(200, json={"keys": []}), httpx.Response(200, text="<html>")):
            route.return_value = bad
            assert not await c.refresh()
        assert c.has_keys()
    finally:
        await c.stop()


@respx.mock
async def test_stop_cancels_a_pending_startup_fetch() -> None:
    respx.get(URL).mock(side_effect=httpx.ConnectError("down"))

    async def slow(_: float) -> None:
        await asyncio.sleep(3600)

    c = JwksCache(URL, sleep=slow)
    task = c.start()
    await asyncio.sleep(0.01)
    await c.stop()
    assert task.done()
    assert not c.has_keys()


@respx.mock
async def test_jwks_loaded_log_names_key_ids_only(
    current: RSAPrivateKey, caplog: pytest.LogCaptureFixture
) -> None:
    respx.get(URL).mock(return_value=httpx.Response(200, json=jwks(current)))
    c = cache()
    with caplog.at_level(logging.INFO, logger="citypulse.auth"):
        await c.refresh()
    await c.stop()
    records = [r for r in caplog.records if r.getMessage() == "JWKS loaded"]
    assert len(records) == 1
    line = json.loads(JsonFormatter("civic").format(records[0]))
    assert line["kids"] == [rsa_public_jwk(current.public_key())["kid"]]
    assert rsa_public_jwk(current.public_key())["n"] not in json.dumps(line)
