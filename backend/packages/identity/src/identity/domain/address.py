"""Home address (FR-01): reverse-geocoding lookup and the manual details (SAD Table 4.3).

* :class:`ReverseGeocoder` is the port of the Geocoding Client (``fake`` | ``nominatim``,
  ADR-012). Any provider failure is :class:`GeocodingUnavailableError` → 503, and the app shows
  the manual fields.
* :class:`HomeAddress` is what ``PUT /me/address`` stores in ``users.home_lat/home_lng`` +
  ``users.address_details`` and what ``GET /me`` returns as ``address``.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Final, Protocol
from uuid import UUID

# Egypt bounding box (task P2-01 R4): coordinates outside → 422 VALIDATION_FAILED.
LAT_MIN: Final = 22.0
LAT_MAX: Final = 31.8
LNG_MIN: Final = 24.6
LNG_MAX: Final = 37.0

TEXT_MAX: Final = 100  # governorate, district, street, building
SHORT_MAX: Final = 20  # floor, apartment


def inside_egypt(lat: float, lng: float) -> bool:
    return LAT_MIN <= lat <= LAT_MAX and LNG_MIN <= lng <= LNG_MAX


@dataclass(frozen=True, slots=True)
class AddressLookup:
    """Reverse-geocoding answer; any field may be ``None``."""

    governorate: str | None
    district: str | None
    street: str | None


class GeocodingUnavailableError(Exception):
    """Provider down, slow, throttled, breaker open or not configured (no contact email)."""


class ReverseGeocoder(Protocol):
    async def reverse(self, lat: float, lng: float) -> AddressLookup:
        """Raises :class:`GeocodingUnavailableError`."""
        ...


@dataclass(frozen=True, slots=True)
class HomeAddress:
    lat: float
    lng: float
    governorate: str
    district: str
    street: str
    building: str
    floor: str | None = None
    apartment: str | None = None

    def details(self) -> dict[str, str | None]:
        """The ``users.address_details`` JSONB object (architecture.md §4.1)."""
        return {
            "governorate": self.governorate,
            "district": self.district,
            "street": self.street,
            "building": self.building,
            "floor": self.floor,
            "apartment": self.apartment,
        }

    def to_view(self) -> dict[str, Any]:
        """The API ``address`` object: ``{home: {lat, lng}, governorate, …, apartment}``."""
        return {"home": {"lat": self.lat, "lng": self.lng}, **self.details()}

    @classmethod
    def from_view(cls, view: Mapping[str, Any]) -> HomeAddress:
        home = view["home"]
        return cls(
            lat=float(home["lat"]),
            lng=float(home["lng"]),
            governorate=str(view["governorate"]),
            district=str(view["district"]),
            street=str(view["street"]),
            building=str(view["building"]),
            floor=view.get("floor"),
            apartment=view.get("apartment"),
        )


class InvalidAddressError(ValueError):
    """``field`` names the offending body field; the message never repeats the value."""

    def __init__(self, field: str, message: str) -> None:
        super().__init__(message)
        self.field = field
        self.message = message


def _clean(field: str, value: str | None, maximum: int, *, required: bool) -> str | None:
    text = value.strip() if value is not None else None
    if not text:
        if required:
            raise InvalidAddressError(field, f"must be 1-{maximum} characters")
        return None
    if len(text) > maximum:
        raise InvalidAddressError(field, f"must be at most {maximum} characters")
    return text


def build_home_address(
    *,
    lat: float,
    lng: float,
    governorate: str,
    district: str,
    street: str,
    building: str,
    floor: str | None,
    apartment: str | None,
) -> HomeAddress:
    """Validate and trim (R5). Raises :class:`InvalidAddressError`."""
    if not inside_egypt(lat, lng):
        raise InvalidAddressError("home", "must be inside Egypt")
    return HomeAddress(
        lat=round(lat, 6),
        lng=round(lng, 6),
        governorate=_clean("governorate", governorate, TEXT_MAX, required=True) or "",
        district=_clean("district", district, TEXT_MAX, required=True) or "",
        street=_clean("street", street, TEXT_MAX, required=True) or "",
        building=_clean("building", building, TEXT_MAX, required=True) or "",
        floor=_clean("floor", floor, SHORT_MAX, required=False),
        apartment=_clean("apartment", apartment, SHORT_MAX, required=False),
    )


class AddressRepository(Protocol):
    async def set_home_address(self, user_id: UUID, address: HomeAddress) -> bool:
        """Store the address; ``False`` if the user does not exist."""
        ...


class AddressService:
    def __init__(self, *, geocoder: ReverseGeocoder, repository: AddressRepository) -> None:
        self._geocoder = geocoder
        self._repository = repository

    async def lookup(self, lat: float, lng: float) -> AddressLookup:
        if not inside_egypt(lat, lng):
            raise InvalidAddressError("lat", "must be inside Egypt")
        return await self._geocoder.reverse(lat, lng)

    async def set_home(self, user_id: UUID, address: HomeAddress) -> bool:
        return await self._repository.set_home_address(user_id, address)
