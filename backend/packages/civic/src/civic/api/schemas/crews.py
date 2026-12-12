"""Crew DTOs (``GET /crews`` from P5-01; P6-01 adds the writes and members, §21.1)."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from civic.api.schemas.admin import DISPLAY_NAME_DOC, Name, PatchIn
from civic.domain.admin_config import CrewMember, CrewPatch, MemberWrite, NewCrew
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


class CrewIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name
    zone_id: int
    department_id: int

    def to_domain(self) -> NewCrew:
        return NewCrew(name=self.name, zone_id=self.zone_id, department_id=self.department_id)


class CrewPatchIn(PatchIn):
    name: Name | None = None
    zone_id: int | None = None
    department_id: int | None = None
    is_active: bool | None = None

    def to_domain(self) -> CrewPatch:
        return CrewPatch(
            name=self.name,
            zone_id=self.zone_id,
            department_id=self.department_id,
            is_active=self.is_active,
        )


class CrewMemberIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: UUID = Field(description="A WORKER staff user from `GET /api/identity/staff`.")
    display_name: Annotated[
        str,
        Field(
            json_schema_extra=DISPLAY_NAME_DOC,
            description="Snapshot of the staff `full_name`; trimmed.",
        ),
    ]
    is_lead: bool | None = Field(
        default=None, description="New member: default false. Existing: unchanged when left out."
    )

    def to_domain(self) -> MemberWrite:
        return MemberWrite(
            user_id=self.user_id, display_name=self.display_name, is_lead=self.is_lead
        )


class CrewMemberOut(BaseModel):
    crew_id: int
    user_id: UUID
    display_name: str
    is_lead: bool
    joined_at: datetime

    @classmethod
    def of(cls, m: CrewMember) -> CrewMemberOut:
        return cls(
            crew_id=m.crew_id,
            user_id=m.user_id,
            display_name=m.display_name,
            is_lead=m.is_lead,
            joined_at=m.joined_at,
        )
