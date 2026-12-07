"""Workflow DTOs: the staff ticket list (read-only in P3-01; P5-01 adds the actions)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from civic.api.schemas import LatLng, Paged
from civic.domain.ticket_reads import TicketRow
from civic.domain.tickets import TicketStatus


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
