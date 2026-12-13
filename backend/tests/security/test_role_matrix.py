"""Who may call what (QA 5.3, §21.4, P6-04 R2): every OpenAPI route, no token and every role.

The three real apps are built by ``create_app()`` with an injected verification key and **without**
their lifespan, so no Docker is needed (same pattern as ``packages/*/tests/test_auth_guard.py``).
Every use case on ``app.state`` is a :class:`Tripwire`: touching one raises :class:`Reached`.

Requests carry valid dummy ids and no query, header or body, so a route that validated before its
guard would answer ``422`` (or reach a use case) and fail here. The expected roles come from
``sad_routes.py``, never from the code.
"""

from __future__ import annotations

import importlib
import re
import time
from collections.abc import Iterator
from typing import Any
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey
from fastapi import FastAPI
from fastapi.testclient import TestClient

from citypulse_common.auth import AUDIENCE, ISSUER, StaticKeySource, rsa_public_jwk, set_key_source
from openapi_docs import DEFAULT_422, SERVICES, bare, operations
from sad_routes import ANY, CITIZEN, INCLUDE_INACTIVE, ROUTES, Route

PROBLEM_JSON = "application/problem+json"
DUMMY_ID = "7c1a0000-0000-4000-8000-0000000000aa"
#: ids that are integers in the SAD (config tables, Table 4.1)
INTEGER_IDS = re.compile(r"/(departments|categories|zones|crews)/\{id\}")

SECURED = [route for route in ROUTES if not route.public]
OPEN = {
    "POST /api/identity/otp/request",
    "POST /api/identity/signup",
    "POST /api/identity/auth/login",
    "POST /api/identity/auth/refresh",
    "POST /api/identity/auth/password-reset",
    "GET /api/identity/.well-known/jwks.json",
}
WRONG_ROLE = [(route, role) for route in SECURED for role in sorted(ANY - route.roles)]
RIGHT_ROLE = [(route, role) for route in SECURED for role in sorted(route.roles)]


class Reached(Exception):  # noqa: N818 - a signal, not an error
    """The request got past the guard and into a use case."""


class Tripwire:
    def __getattr__(self, name: str) -> Any:
        raise Reached(name)


class TripwireState:
    """``app.state`` whose every use case is a :class:`Tripwire`. Real values: the keys and the
    service settings (the SOS routes compare the body size before they parse it, §19.4 step 1)."""

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        return Tripwire()


@pytest.fixture(scope="module")
def key() -> RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture(scope="module")
def clients(key: RSAPrivateKey) -> Iterator[dict[str, TestClient]]:
    made = {}
    for service in SERVICES:
        settings = importlib.import_module(f"{service}.config").Settings()
        app: FastAPI = importlib.import_module(f"{service}.main").create_app(settings)
        app.state = TripwireState()  # type: ignore[assignment]
        app.state.settings = settings
        set_key_source(app, StaticKeySource([key.public_key()]))
        made[service] = TestClient(app)  # not entered: the lifespan never runs
    yield made
    for client in made.values():
        client.close()


def _token(key: RSAPrivateKey, role: str, kyc: str = "VERIFIED") -> dict[str, str]:
    now = int(time.time())
    claims = {
        "sub": str(uuid4()),
        "role": role,
        "kyc_status": kyc,
        "phone": "+201000000099",
        "iss": ISSUER,
        "aud": AUDIENCE,
        "iat": now,
        "exp": now + 900,
    }
    kid = rsa_public_jwk(key.public_key())["kid"]
    return {
        "Authorization": "Bearer "
        + jwt.encode(claims, key, algorithm="RS256", headers={"kid": kid})
    }


def _url(route: Route) -> str:
    path = INTEGER_IDS.sub(r"/\1/1", route.path)
    return f"/api/{route.service}" + re.sub(r"\{[^}]*\}", DUMMY_ID, path)


def _send(clients: dict[str, TestClient], route: Route, **kwargs: Any) -> Any:
    return clients[route.service].request(route.method, _url(route), **kwargs)


def _assert_problem(response: Any, status: int, code: str) -> None:
    assert (response.status_code, response.json().get("code")) == (status, code)
    assert response.headers["content-type"] == PROBLEM_JSON


def test_the_matrix_covers_every_openapi_route(capsys: pytest.CaptureFixture[str]) -> None:
    secured = {(route.method, bare(route.full_path)) for route in SECURED}
    public = {f"{method} {path}" for method, path in set(operations()) - secured}
    assert public == OPEN
    assert {str(route) for route in ROUTES if route.public} == OPEN
    with capsys.disabled():
        print(
            f"\nrole matrix: {len(ROUTES)} routes ({len(OPEN)} public, {len(SECURED)} secured): "
            f"{len(SECURED)} calls without a token, {len(WRONG_ROLE)} with a wrong role, "
            f"{len(RIGHT_ROLE)} with an allowed role"
        )


@pytest.mark.parametrize("route", SECURED, ids=str)
def test_no_token_is_401(clients: dict[str, TestClient], route: Route) -> None:
    response = _send(clients, route)
    _assert_problem(response, 401, "AUTH_REQUIRED")
    assert response.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize(("route", "role"), WRONG_ROLE, ids=str)
def test_wrong_role_is_403(
    clients: dict[str, TestClient], key: RSAPrivateKey, route: Route, role: str
) -> None:
    response = _send(clients, route, headers=_token(key, role))
    _assert_problem(response, 403, "AUTH_ROLE_FORBIDDEN")


@pytest.mark.parametrize(("route", "role"), RIGHT_ROLE, ids=str)
def test_allowed_role_passes_the_guard(
    clients: dict[str, TestClient], key: RSAPrivateKey, route: Route, role: str
) -> None:
    """Without this, a guard that refuses everybody would pass the two tests above."""
    try:
        response = _send(clients, route, headers=_token(key, role))
    except Reached:
        return
    assert response.status_code not in (401, 403), response.json().get("code")


@pytest.mark.parametrize("route", [r for r in SECURED if CITIZEN in r.roles], ids=str)
def test_unverified_citizen(
    clients: dict[str, TestClient], key: RSAPrivateKey, route: Route
) -> None:
    """``403 KYC_REQUIRED`` exactly where the table says so; an SOS works without e-KYC (D6-3).
    ``POST /media/upload-urls`` decides per ``media_type`` in its use case (§17)."""
    try:
        response = _send(clients, route, headers=_token(key, CITIZEN, kyc="UNVERIFIED"))
    except Reached:
        assert not route.kyc
        return
    if route.kyc:
        _assert_problem(response, 403, "KYC_REQUIRED")
    else:
        assert response.status_code not in (401, 403), response.json().get("code")


@pytest.mark.parametrize("role", sorted(ANY))
def test_inactive_categories_are_for_managers(
    clients: dict[str, TestClient], key: RSAPrivateKey, role: str
) -> None:
    name, params, allowed = INCLUDE_INACTIVE
    route = next(r for r in ROUTES if str(r) == name)
    if role in allowed:
        with pytest.raises(Reached):
            _send(clients, route, params=params, headers=_token(key, role))
    else:
        response = _send(clients, route, params=params, headers=_token(key, role))
        _assert_problem(response, 403, "AUTH_ROLE_FORBIDDEN")


@pytest.mark.parametrize("name", sorted(DEFAULT_422))
def test_undocumented_422_is_problem_json_at_runtime(
    clients: dict[str, TestClient], key: RSAPrivateKey, name: str
) -> None:
    """The routes whose OpenAPI shows FastAPI's default ``422`` (contract xfails): what they really
    answer to a malformed path id. Emergency turns one into its ``404`` (no existence leak)."""
    route = next(r for r in ROUTES if f"{r.method} " + bare(r.full_path) == name)
    bad = "x" * 5000 if "devices" in name else "not-a-uuid"
    url = f"/api/{route.service}" + re.sub(r"\{[^}]*\}", bad, route.path)
    headers = _token(key, sorted(route.roles)[0])
    response = clients[route.service].request(route.method, url, headers=headers)
    if route.service == "emergency":
        _assert_problem(response, 404, "EMERGENCY_NOT_FOUND")
    else:
        _assert_problem(response, 422, "VALIDATION_FAILED")
        assert response.json()["errors"]
