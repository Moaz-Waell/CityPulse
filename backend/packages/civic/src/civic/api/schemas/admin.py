"""Admin & Analytics DTOs (read-only in P3-01; P6-01 adds the writes with the same shapes)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from civic.domain.categories import Zone
from civic.domain.ports import Category


class CategoryOut(BaseModel):
    id: int
    code: str
    name: str
    department_id: int
    sla_hours: int

    @classmethod
    def of(cls, c: Category) -> CategoryOut:
        return cls(
            id=c.id, code=c.code, name=c.name, department_id=c.department_id, sla_hours=c.sla_hours
        )


class GeoJsonPolygon(BaseModel):
    type: Literal["Polygon"]
    coordinates: list[list[list[float]]] = Field(
        description="Linear rings of [lng, lat] positions (RFC 7946)."
    )


class ZoneOut(BaseModel):
    id: int
    name: str
    is_active: bool
    boundary: GeoJsonPolygon

    @classmethod
    def of(cls, z: Zone) -> ZoneOut:
        return cls(
            id=z.id,
            name=z.name,
            is_active=z.is_active,
            boundary=GeoJsonPolygon.model_validate(z.boundary),
        )
