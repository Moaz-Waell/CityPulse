"""Address Controller (SAD Table 3.6 / 4.3, tag ``Address``): home pin + manual details (FR-01)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from citypulse_common.auth import Principal, require_roles
from citypulse_common.problems import NOT_FOUND, ProblemException, problem_responses
from identity.api.deps import Addresses, validation_problem
from identity.api.schemas.address import (
    AddressLookupResponse,
    AddressResponse,
    AddressView,
    HomeAddressRequest,
)
from identity.domain.address import (
    LAT_MAX,
    LAT_MIN,
    LNG_MAX,
    LNG_MIN,
    GeocodingUnavailableError,
    InvalidAddressError,
    build_home_address,
)

router = APIRouter(tags=["Address"])

GEOCODING_UNAVAILABLE = "GEOCODING_UNAVAILABLE"
GEOCODING_RETRY_AFTER_S = 30

Citizen = Annotated[Principal, Depends(require_roles("CITIZEN"))]


@router.get(
    "/address/lookup",
    summary="Reverse-geocode the home pin (governorate, district, street)",
    response_model=AddressLookupResponse,
    responses=problem_responses(401, 403, 422, 503),
)
async def lookup(
    _: Citizen,
    addresses: Addresses,
    lat: Annotated[float, Query(ge=LAT_MIN, le=LAT_MAX, examples=[30.0444])],
    lng: Annotated[float, Query(ge=LNG_MIN, le=LNG_MAX, examples=[31.2357])],
) -> AddressLookupResponse:
    """CITIZEN. Any field may be null. 503 `GEOCODING_UNAVAILABLE` (retryable, `Retry-After`)
    when the provider is down or slow: the app then shows the manual fields."""
    try:
        result = await addresses.lookup(lat, lng)
    except InvalidAddressError as exc:
        raise validation_problem(exc.field, exc.message) from None
    except GeocodingUnavailableError:
        raise ProblemException(
            code=GEOCODING_UNAVAILABLE,
            status=503,
            title="Address lookup unavailable",
            detail="The address could not be looked up. Enter it manually.",
            retryable=True,
            headers={"Retry-After": str(GEOCODING_RETRY_AFTER_S)},
        ) from None
    return AddressLookupResponse(
        governorate=result.governorate, district=result.district, street=result.street
    )


@router.put(
    "/me/address",
    summary="Save the home address (pin + manual details)",
    response_model=AddressResponse,
    responses=problem_responses(401, 403, 404, 422),
)
async def put_address(
    body: HomeAddressRequest, principal: Citizen, addresses: Addresses
) -> AddressResponse:
    """CITIZEN. `home` inside Egypt; governorate, district, street, building 1-100 characters;
    floor and apartment at most 20. Returns the stored object (`GET /me` shows it too)."""
    try:
        address = build_home_address(
            lat=body.home.lat,
            lng=body.home.lng,
            governorate=body.governorate,
            district=body.district,
            street=body.street,
            building=body.building,
            floor=body.floor,
            apartment=body.apartment,
        )
    except InvalidAddressError as exc:
        raise validation_problem(exc.field, exc.message) from None
    if not await addresses.set_home(principal.sub, address):
        raise ProblemException(
            code=NOT_FOUND, status=404, title="Not Found", detail="The account no longer exists."
        )
    return AddressResponse(address=AddressView.model_validate(address.to_view()))
