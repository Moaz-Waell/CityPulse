"""Intake DTOs: nearby, submission, receipt, my tickets, one ticket (SAD §4.9, §17)."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from civic.api.schemas import LatLng, Paged
from civic.domain.geo import LatLng as DomainLatLng
from civic.domain.intake import MAX_MEDIA
from civic.domain.intake_service import LANDMARK_MAX, Submission
from civic.domain.receipts import Receipt, ReceiptStatus
from civic.domain.ticket_reads import (
    HistoryRow,
    NearbyMatch,
    Photo,
    TicketDetail,
    TicketRow,
    WorkOrderRef,
)
from civic.domain.tickets import MediaType, TicketSource, TicketStatus
from civic.domain.work_orders import WorkOrderStatus

MEDIA_KEY_PATTERN = r"^uploads/[0-9a-f-]{36}/[0-9a-f-]{36}\.jpg$"
MediaKey = Annotated[str, StringConstraints(pattern=MEDIA_KEY_PATTERN)]


# ---------------------------------------------------------------- nearby
class NearbyMatchOut(BaseModel):
    ticket_id: UUID
    status: TicketStatus
    distance_m: float = Field(le=30, description="Rounded to 0.1 m.")
    upvote_count: int
    photo_url: str | None = Field(
        description="Presigned GET (15 min) of the earliest INITIAL photo, or null."
    )

    @classmethod
    def of(cls, m: NearbyMatch) -> NearbyMatchOut:
        return cls(
            ticket_id=m.ticket_id,
            status=TicketStatus(m.status),
            distance_m=m.distance_m,
            upvote_count=m.upvote_count,
            photo_url=m.photo_url,
        )


class NearbyOut(BaseModel):
    match: NearbyMatchOut | None


# ---------------------------------------------------------------- submission / receipts
class TicketSubmissionIn(BaseModel):
    """A report (``category_id`` + 1-3 photos) or an upvote (``upvote_ticket_id`` + 0-3)."""

    model_config = ConfigDict(extra="forbid")

    category_id: int | None = Field(default=None, ge=1, description="Set for a new report.")
    upvote_ticket_id: UUID | None = Field(default=None, description="Set for an upvote.")
    location: LatLng
    landmark_text: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=LANDMARK_MAX)] | None
    ) = None
    media_keys: list[MediaKey] = Field(max_length=MAX_MEDIA)

    def to_domain(self) -> Submission:
        return Submission(
            category_id=self.category_id,
            upvote_ticket_id=self.upvote_ticket_id,
            location=DomainLatLng(self.location.lat, self.location.lng),
            landmark_text=self.landmark_text,
            media_keys=tuple(self.media_keys),
        )


class QueuedOut(BaseModel):
    receipt_id: UUID
    status: Literal["QUEUED"]
    poll: str = Field(examples=["/api/civic/receipts/5f0c…"])


class ReceiptOut(BaseModel):
    receipt_id: UUID
    status: ReceiptStatus
    ticket_id: UUID | None
    failure_code: str | None

    @classmethod
    def of(cls, r: Receipt) -> ReceiptOut:
        return cls(
            receipt_id=r.receipt_id,
            status=r.status,
            ticket_id=r.ticket_id,
            failure_code=r.failure_code,
        )


# ---------------------------------------------------------------- my tickets / one ticket
class MyTicketItem(BaseModel):
    id: UUID
    category_id: int
    status: TicketStatus
    location: LatLng
    landmark_text: str | None
    upvote_count: int
    source: TicketSource
    created_at: datetime
    updated_at: datetime

    @classmethod
    def of(cls, t: TicketRow) -> MyTicketItem:
        return cls(
            id=t.id,
            category_id=t.category_id,
            status=TicketStatus(t.status),
            location=LatLng.of(t.location),
            landmark_text=t.landmark_text,
            upvote_count=t.upvote_count,
            source=TicketSource(t.source or TicketSource.REPORTER),
            created_at=t.created_at,
            updated_at=t.updated_at,
        )


class MyTicketPage(Paged):
    items: list[MyTicketItem]


class HistoryOut(BaseModel):
    from_status: TicketStatus | None
    to_status: TicketStatus
    actor_role: str
    reason: str | None
    changed_at: datetime

    @classmethod
    def of(cls, h: HistoryRow) -> HistoryOut:
        return cls(
            from_status=None if h.from_status is None else TicketStatus(h.from_status),
            to_status=TicketStatus(h.to_status),
            actor_role=h.actor_role,
            reason=h.reason,
            changed_at=h.changed_at,
        )


class PhotoOut(BaseModel):
    id: UUID
    media_type: MediaType
    url: str = Field(description="Presigned GET URL (15 min).")
    expires_at: datetime
    captured_at: datetime | None
    created_at: datetime

    @classmethod
    def of(cls, p: Photo) -> PhotoOut:
        return cls(
            id=p.id,
            media_type=MediaType(p.media_type),
            url=p.url,
            expires_at=p.expires_at,
            captured_at=p.captured_at,
            created_at=p.created_at,
        )


class TicketWorkOrderOut(BaseModel):
    """The ticket's ``ACTIVE`` work order, else its latest one (§20.3)."""

    id: UUID
    crew_id: int
    status: WorkOrderStatus
    assigned_at: datetime
    completed_at: datetime | None

    @classmethod
    def of(cls, w: WorkOrderRef) -> TicketWorkOrderOut:
        return cls(
            id=w.id,
            crew_id=w.crew_id,
            status=WorkOrderStatus(w.status),
            assigned_at=w.assigned_at,
            completed_at=w.completed_at,
        )


class TicketDetailOut(BaseModel):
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
    resolved_at: datetime | None
    closed_at: datetime | None
    source: TicketSource | None = Field(
        description="Citizens: their relation to the ticket. Staff: null."
    )
    history: list[HistoryOut]
    photos: list[PhotoOut]
    # Default None: always sent, but optional in the schema, so clients built before P5-01
    # (and their typed mocks) keep compiling (additive change).
    work_order: TicketWorkOrderOut | None = Field(
        default=None,
        description=(
            "P5-01: ACTIVE work order, else the latest one; null when the ticket has none. "
            "Always present in responses."
        ),
    )

    @classmethod
    def of(cls, d: TicketDetail) -> TicketDetailOut:
        t = d.ticket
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
            resolved_at=t.resolved_at,
            closed_at=t.closed_at,
            source=None if t.source is None else TicketSource(t.source),
            history=[HistoryOut.of(h) for h in d.history],
            photos=[PhotoOut.of(p) for p in d.photos],
            work_order=None if d.work_order is None else TicketWorkOrderOut.of(d.work_order),
        )
