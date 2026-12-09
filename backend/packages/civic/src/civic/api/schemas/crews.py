"""Crew DTOs (``GET /crews``, tag ``Admin & Analytics``; P6-01 adds the writes)."""

from __future__ import annotations

from pydantic import BaseModel

from civic.domain.work_orders import Crew


class CrewOut(BaseModel):
    id: int
    name: str
    zone_id: int
    department_id: int
    is_active: bool

    @classmethod
    def of(cls, c: Crew) -> CrewOut:
        return cls(
            id=c.id,
            name=c.name,
            zone_id=c.zone_id,
            department_id=c.department_id,
            is_active=c.is_active,
        )
