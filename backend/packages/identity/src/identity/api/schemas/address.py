"""DTOs of the Address controller (SAD Table 4.3: ``/address/lookup``, ``/me/address``)."""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

from identity.domain.address import LAT_MAX, LAT_MIN, LNG_MAX, LNG_MIN, SHORT_MAX, TEXT_MAX

Text100 = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=TEXT_MAX)
]
Text20 = Annotated[str, StringConstraints(strip_whitespace=True, max_length=SHORT_MAX)]


class Coordinates(BaseModel):
    lat: float = Field(ge=LAT_MIN, le=LAT_MAX, examples=[30.0444])
    lng: float = Field(ge=LNG_MIN, le=LNG_MAX, examples=[31.2357])


class AddressLookupResponse(BaseModel):
    governorate: str | None
    district: str | None
    street: str | None


class HomeAddressRequest(BaseModel):
    home: Coordinates = Field(description="The pin; must be inside Egypt.")
    governorate: Text100
    district: Text100
    street: Text100
    building: Text100
    floor: Text20 | None = None
    apartment: Text20 | None = None


class AddressView(BaseModel):
    home: Coordinates
    governorate: str
    district: str
    street: str
    building: str
    floor: str | None = None
    apartment: str | None = None


class AddressResponse(BaseModel):
    address: AddressView
