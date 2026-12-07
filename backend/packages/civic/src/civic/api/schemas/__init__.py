"""Pydantic DTOs of the civic API (field names = SAD §4.9 / architecture.md §17)."""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from civic.domain.geo import LatLng as DomainLatLng


class LatLng(BaseModel):
    """WGS 84 decimal degrees."""

    model_config = ConfigDict(extra="forbid")

    lat: Annotated[float, Field(ge=-90, le=90, examples=[30.0444])]
    lng: Annotated[float, Field(ge=-180, le=180, examples=[31.2357])]

    @classmethod
    def of(cls, point: DomainLatLng) -> LatLng:
        return cls(lat=point.lat, lng=point.lng)


class Paged(BaseModel):
    next_cursor: str | None = Field(
        description="Opaque cursor of the next page; null on the last page."
    )
