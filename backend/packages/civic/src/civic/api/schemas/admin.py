"""Admin & Analytics DTOs: categories, zones, departments (P3-01 reads, P6-01 writes, §21.1).

Request models check only types, required fields and ``extra="forbid"`` (a ``code`` in a
``PATCH`` body → ``422`` on field ``code``). Lengths and ranges are checked by the use case
**after** the ``404`` (§21.1 order); ``json_schema_extra`` still documents them in OpenAPI.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from civic.domain.admin_config import (
    DISPLAY_NAME_MAX,
    NAME_MAX,
    SLA_HOURS_MAX,
    SLA_HOURS_MIN,
    SORT_ORDER_MAX,
    SORT_ORDER_MIN,
    CategoryPatch,
    Department,
    DepartmentPatch,
    NewCategory,
    ZonePatch,
)
from civic.domain.categories import Zone
from civic.domain.ports import Category

CODE_DOC = {"pattern": r"^[A-Z][A-Z0-9_]{1,39}$"}
NAME_DOC = {"minLength": 1, "maxLength": NAME_MAX}
DISPLAY_NAME_DOC = {"minLength": 1, "maxLength": DISPLAY_NAME_MAX}
SLA_DOC = {"minimum": SLA_HOURS_MIN, "maximum": SLA_HOURS_MAX}
SORT_DOC = {"minimum": SORT_ORDER_MIN, "maximum": SORT_ORDER_MAX}

Code = Annotated[
    str,
    Field(
        json_schema_extra=CODE_DOC,
        description="Trimmed; set on create and never changed (clients key i18n on it).",
        examples=["PARKS_MAINT"],
    ),
]
Name = Annotated[str, Field(json_schema_extra=NAME_DOC, description="Trimmed.")]


class PatchIn(BaseModel):
    """A ``PATCH`` body: at least one field, and a given field is never ``null``."""

    model_config = ConfigDict(extra="forbid")

    @field_validator("*", mode="before")
    @classmethod
    def _not_null(cls, value: Any) -> Any:
        if value is None:
            raise ValueError("must not be null; leave the field out to keep its value")
        return value

    @model_validator(mode="after")
    def _not_empty(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("give at least one field to change")
        return self


# ---------------------------------------------------------------- categories
class CategoryOut(BaseModel):
    id: int
    code: str
    name: str
    department_id: int
    sla_hours: int
    sort_order: int = 0
    is_active: bool = True

    @classmethod
    def of(cls, c: Category) -> CategoryOut:
        return cls(
            id=c.id,
            code=c.code,
            name=c.name,
            department_id=c.department_id,
            sla_hours=c.sla_hours,
            sort_order=c.sort_order,
            is_active=c.is_active,
        )


class CategoryIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: Code
    name: Name
    department_id: int
    sla_hours: Annotated[int, Field(json_schema_extra=SLA_DOC, examples=[72])]
    sort_order: Annotated[
        int | None,
        Field(json_schema_extra=SORT_DOC, description="Default: the largest + 1."),
    ] = None

    def to_domain(self) -> NewCategory:
        return NewCategory(
            code=self.code,
            name=self.name,
            department_id=self.department_id,
            sla_hours=self.sla_hours,
            sort_order=self.sort_order,
        )


class CategoryPatchIn(PatchIn):
    name: Name | None = None
    department_id: int | None = None
    sla_hours: Annotated[int | None, Field(json_schema_extra=SLA_DOC)] = None
    sort_order: Annotated[int | None, Field(json_schema_extra=SORT_DOC)] = None
    is_active: bool | None = None

    def to_domain(self) -> CategoryPatch:
        return CategoryPatch(
            name=self.name,
            department_id=self.department_id,
            sla_hours=self.sla_hours,
            sort_order=self.sort_order,
            is_active=self.is_active,
        )


# ---------------------------------------------------------------- departments
class DepartmentOut(BaseModel):
    id: int
    code: str
    name: str
    is_active: bool
    created_at: datetime

    @classmethod
    def of(cls, d: Department) -> DepartmentOut:
        return cls(
            id=d.id, code=d.code, name=d.name, is_active=d.is_active, created_at=d.created_at
        )


class DepartmentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: Code
    name: Name


class DepartmentPatchIn(PatchIn):
    name: Name | None = None
    is_active: bool | None = None

    def to_domain(self) -> DepartmentPatch:
        return DepartmentPatch(name=self.name, is_active=self.is_active)


# ---------------------------------------------------------------- zones
class GeoJsonPolygon(BaseModel):
    type: Literal["Polygon"]
    coordinates: list[list[list[float]]] = Field(
        description="Linear rings of [lng, lat] positions (RFC 7946)."
    )


#: Typed loosely on purpose: any shape error (a MultiPolygon, a hole, an open ring) answers
#: ``422 INVALID_GEOMETRY`` from the use case, not a generic ``VALIDATION_FAILED``.
Boundary = Annotated[
    dict[str, Any],
    Field(
        description=(
            "GeoJSON Polygon with exactly one closed ring of 4-500 [lng, lat] positions; must be "
            "valid (no self-intersection) with an area > 0, else `422 INVALID_GEOMETRY`."
        ),
        examples=[
            {
                "type": "Polygon",
                "coordinates": [
                    [[31.20, 30.00], [31.21, 30.00], [31.21, 30.01], [31.20, 30.01], [31.20, 30.00]]
                ],
            }
        ],
    ),
]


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


class ZoneIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name
    boundary: Boundary


class ZonePatchIn(PatchIn):
    name: Name | None = None
    boundary: Boundary | None = None
    is_active: bool | None = None

    def to_domain(self) -> ZonePatch:
        return ZonePatch(name=self.name, boundary=self.boundary, is_active=self.is_active)
