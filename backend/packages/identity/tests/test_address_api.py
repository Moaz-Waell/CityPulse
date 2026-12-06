"""Address controller: lookup + PUT /me/address + GET /me address (task P2-01 R4, R5, R10)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient

from identity.domain.address import GeocodingUnavailableError
from identity.domain.users import KycStatus, Role

World = Any

LOOKUP = "/api/identity/address/lookup"
ADDRESS = "/api/identity/me/address"

BODY: dict[str, Any] = {
    "home": {"lat": 30.0444, "lng": 31.2357},
    "governorate": " Cairo ",
    "district": "Qasr El Nil",
    "street": "Tahrir Square",
    "building": "12",
    "floor": "3",
    "apartment": None,
}


@pytest.fixture
def citizen(world: World) -> Any:
    return world.users.add(phone="+201000000009", role=Role.CITIZEN, kyc=KycStatus.UNVERIFIED)


def test_lookup_returns_fields(
    api: TestClient, world: World, citizen: Any, bearer: Callable[..., Any]
) -> None:
    response = api.get(LOOKUP, params={"lat": 30.0444, "lng": 31.2357}, headers=bearer(citizen))
    assert response.status_code == 200
    assert response.json() == {
        "governorate": "Cairo",
        "district": "Qasr El Nil",
        "street": "Tahrir Square",
    }


def test_lookup_unavailable_is_503_retryable(
    api: TestClient, world: World, citizen: Any, bearer: Callable[..., Any]
) -> None:
    world.geocoder.error = GeocodingUnavailableError("timeout")
    response = api.get(LOOKUP, params={"lat": 30.0444, "lng": 31.2357}, headers=bearer(citizen))
    assert response.status_code == 503
    problem = response.json()
    assert problem["code"] == "GEOCODING_UNAVAILABLE"
    assert problem["retryable"] is True
    assert response.headers["Retry-After"] == "30"


@pytest.mark.parametrize(
    "params",
    [
        {"lat": 21.9, "lng": 31.0},
        {"lat": 31.9, "lng": 31.0},
        {"lat": 30.0, "lng": 24.5},
        {"lat": 30.0, "lng": 37.1},
        {"lat": "x", "lng": 31.0},
        {"lat": 30.0},
    ],
)
def test_lookup_outside_egypt_is_422(
    api: TestClient, world: World, citizen: Any, bearer: Callable[..., Any], params: Any
) -> None:
    response = api.get(LOOKUP, params=params, headers=bearer(citizen))
    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_FAILED"
    assert world.geocoder.calls == 0


def test_put_address_round_trip_and_me(
    api: TestClient, world: World, citizen: Any, bearer: Callable[..., Any]
) -> None:
    response = api.put(ADDRESS, json=BODY, headers=bearer(citizen))

    assert response.status_code == 200
    expected = {
        "home": {"lat": 30.0444, "lng": 31.2357},
        "governorate": "Cairo",
        "district": "Qasr El Nil",
        "street": "Tahrir Square",
        "building": "12",
        "floor": "3",
        "apartment": None,
    }
    assert response.json() == {"address": expected}
    me = api.get("/api/identity/me", headers=bearer(world.users.by_id[citizen.id]))
    assert me.json()["address"] == expected


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"home": {"lat": 40.0, "lng": 31.0}}, "body.home.lat"),
        ({"governorate": "   "}, "body.governorate"),
        ({"street": "s" * 101}, "body.street"),
        ({"building": ""}, "body.building"),
        ({"floor": "f" * 21}, "body.floor"),
        ({"apartment": "a" * 21}, "body.apartment"),
    ],
)
def test_put_address_validation(
    api: TestClient,
    citizen: Any,
    bearer: Callable[..., Any],
    change: dict[str, Any],
    field: str,
) -> None:
    response = api.put(ADDRESS, json={**BODY, **change}, headers=bearer(citizen))
    assert response.status_code == 422
    problem = response.json()
    assert problem["code"] == "VALIDATION_FAILED"
    assert problem["errors"][0]["field"] == field


def test_put_address_without_building_is_422(
    api: TestClient, citizen: Any, bearer: Callable[..., Any]
) -> None:
    body = {k: v for k, v in BODY.items() if k != "building"}
    assert api.put(ADDRESS, json=body, headers=bearer(citizen)).status_code == 422


@pytest.mark.parametrize("role", [Role.WORKER, Role.DISPATCHER, Role.MANAGER])
def test_address_routes_are_citizen_only(
    api: TestClient, world: World, bearer: Callable[..., Any], role: Role
) -> None:
    staff = world.users.add(phone="+201000000077", role=role)
    for response in (
        api.get(LOOKUP, params={"lat": 30.0, "lng": 31.0}, headers=bearer(staff)),
        api.put(ADDRESS, json=BODY, headers=bearer(staff)),
    ):
        assert response.status_code == 403
        assert response.json()["code"] == "AUTH_ROLE_FORBIDDEN"


def test_address_routes_need_a_token(api: TestClient) -> None:
    for response in (
        api.get(LOOKUP, params={"lat": 30.0, "lng": 31.0}),
        api.put(ADDRESS, json=BODY),
    ):
        assert response.status_code == 401
        assert response.json()["code"] == "AUTH_REQUIRED"
