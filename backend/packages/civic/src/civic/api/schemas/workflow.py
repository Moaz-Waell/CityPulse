"""Workflow DTOs: the staff ticket list (P3-01) and the triage / assignment / crew actions
(P5-01, architecture.md §20.3)."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
)

from civic.api.schemas import LatLng, Paged
from civic.domain.ticket_reads import TicketRow
from civic.domain.tickets import TicketStatus
from civic.domain.work_orders import (
    Severity,
    WorkOrderStatus,
    WorkOrderView,
)
from civic.domain.work_orders import WorkOrderItem as WorkOrderRow


class TicketListItem(BaseModel):
    id: UUID
    category_id: int
    status: TicketStatus
    severity: str
    location: LatLng
    landmark_text: str | None
    upvote_count: int
    zone_id: int | None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def of(cls, t: TicketRow) -> TicketListItem:
        return cls(
            id=t.id,
            category_id=t.category_id,
            status=TicketStatus(t.status),
            severity=t.severity,
            location=LatLng.of(t.location),
            landmark_text=t.landmark_text,
            upvote_count=t.upvote_count,
            zone_id=t.zone_id,
            created_at=t.created_at,
            updated_at=t.updated_at,
        )


class TicketPage(Paged):
    items: list[TicketListItem]


# ---------------------------------------------------------------- P5-01 actions (§20.3)
def _note(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


class TriageIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    severity: Severity
    note: Annotated[str | None, Field(max_length=500)] = None

    @field_validator("note", mode="before")
    @classmethod
    def _trim(cls, value: object) -> object:
        return _note(value) if isinstance(value, str) else value


class RejectIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class AssignmentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    crew_id: Annotated[int, Field(ge=1)]


class StatusActionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["START_TRAVEL", "START_WORK"]


class CaptureLocationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lat: Annotated[float, Field(ge=-90, le=90, examples=[30.0444])]
    lng: Annotated[float, Field(ge=-180, le=180, examples=[31.2357])]
    accuracy_m: Annotated[float, Field(ge=0, le=10_000, examples=[8.0])]


class CompletionIn(BaseModel):
    """FR-10 proof. The key format and ``captured_at`` window are checked by the use case in
    the order of architecture.md §20.3."""

    model_config = ConfigDict(extra="forbid")

    media_key: Annotated[str, Field(examples=["uploads/<sub>/<uuid>.jpg"])]
    capture_location: CaptureLocationIn
    captured_at: AwareDatetime = Field(description="Shutter time, UTC ISO 8601 with Z.")


class WorkOrderOut(BaseModel):
    id: UUID
    ticket_id: UUID
    crew_id: int
    status: WorkOrderStatus
    ticket_status: TicketStatus
    assigned_at: datetime
    completed_at: datetime | None

    @classmethod
    def of(cls, v: WorkOrderView) -> WorkOrderOut:
        w = v.work_order
        return cls(
            id=w.id,
            ticket_id=w.ticket_id,
            crew_id=w.crew_id,
            status=w.status,
            ticket_status=v.ticket_status,
            assigned_at=w.assigned_at,
            completed_at=w.completed_at,
        )


class WorkOrderItem(WorkOrderOut):
    category_id: int
    severity: Severity
    location: LatLng
    landmark_text: str | None
    distance_m: float | None = Field(
        description="Metres from the given position, rounded to 0.1; null without lat/lng."
    )

    @classmethod
    def of_item(cls, i: WorkOrderRow) -> WorkOrderItem:
        w = i.work_order
        return cls(
            id=w.id,
            ticket_id=w.ticket_id,
            crew_id=w.crew_id,
            status=w.status,
            ticket_status=i.ticket_status,
            assigned_at=w.assigned_at,
            completed_at=w.completed_at,
            category_id=i.category_id,
            severity=Severity(i.severity),
            location=LatLng.of(i.location),
            landmark_text=i.landmark_text,
            distance_m=i.distance_m,
        )


class WorkOrderPage(BaseModel):
    items: list[WorkOrderItem]
