"""Feedback DTOs (architecture.md §20.4): confirmation, dispute, decision, ``DisputeOut``,
``DisputeItem``, ``DisputePage``.

The request models check only types and required fields: the ranges (ratings 1-5, text 1-500,
the media key) are checked by the use case **after** the ``404`` / ``403`` checks (§20.4 order).
``json_schema_extra`` still documents them in OpenAPI.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from civic.api.schemas import LatLng, Paged
from civic.api.schemas.intake import PhotoOut
from civic.domain.feedback_service import (
    RATING_MAX,
    RATING_MIN,
    TEXT_MAX,
    Decision,
    Dispute,
    DisputeStatus,
)
from civic.domain.feedback_service import (
    DisputeItem as DisputeItemModel,
)
from civic.domain.tickets import TicketStatus
from civic.domain.work_orders import Severity

_RATING = {"minimum": RATING_MIN, "maximum": RATING_MAX}
_TEXT = {"minLength": 1, "maxLength": TEXT_MAX}


class ConfirmationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    speed_rating: Annotated[int, Field(json_schema_extra=_RATING, examples=[5])]
    quality_rating: Annotated[int, Field(json_schema_extra=_RATING, examples=[4])]
    comment: Annotated[
        str | None,
        Field(
            json_schema_extra={"maxLength": TEXT_MAX},
            description="Trimmed; empty becomes null.",
        ),
    ] = None


class DisputeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: Annotated[str, Field(json_schema_extra=_TEXT, description="Trimmed.")]
    media_key: Annotated[
        str,
        Field(
            description="`uploads/{your sub}/{uuid}.jpg` from `POST /media/upload-urls` "
            "(`media_type: DISPUTE`).",
            examples=["uploads/<sub>/<uuid>.jpg"],
        ),
    ]


class DecisionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Decision
    reason: Annotated[str, Field(json_schema_extra=_TEXT, description="Trimmed.")]


class DisputeOut(BaseModel):
    id: UUID
    ticket_id: UUID
    work_order_id: UUID
    status: DisputeStatus
    reason: str
    created_at: datetime
    decided_at: datetime | None
    decision_reason: str | None

    @classmethod
    def of(cls, d: Dispute) -> DisputeOut:
        return cls(**cls._fields(d))

    @staticmethod
    def _fields(d: Dispute) -> dict[str, object]:
        return {
            "id": d.id,
            "ticket_id": d.ticket_id,
            "work_order_id": d.work_order_id,
            "status": d.status,
            "reason": d.reason,
            "created_at": d.created_at,
            "decided_at": d.decided_at,
            "decision_reason": d.decision_reason,
        }


class DisputeTicketOut(BaseModel):
    id: UUID
    category_id: int
    status: TicketStatus
    severity: Severity
    location: LatLng
    landmark_text: str | None
    zone_id: int | None
    upvote_count: int


class DisputePhotosOut(BaseModel):
    before: list[PhotoOut] = Field(description="The ticket's INITIAL photos.")
    after: list[PhotoOut] = Field(description="The resolving work order's COMPLETION photo.")
    dispute: PhotoOut | None = Field(description="The citizen's dispute photo.")


class DisputeItem(DisputeOut):
    crew_id: int
    ticket: DisputeTicketOut
    photos: DisputePhotosOut

    @classmethod
    def of_item(cls, i: DisputeItemModel) -> DisputeItem:
        t = i.ticket
        return cls(
            **cls._fields(i.dispute),
            crew_id=i.crew_id,
            ticket=DisputeTicketOut(
                id=t.id,
                category_id=t.category_id,
                status=t.status,
                severity=Severity(t.severity),
                location=LatLng.of(t.location),
                landmark_text=t.landmark_text,
                zone_id=t.zone_id,
                upvote_count=t.upvote_count,
            ),
            photos=DisputePhotosOut(
                before=[PhotoOut.of(p) for p in i.photos.before],
                after=[PhotoOut.of(p) for p in i.photos.after],
                dispute=None if i.photos.dispute is None else PhotoOut.of(i.photos.dispute),
            ),
        )


class DisputePage(Paged):
    items: list[DisputeItem]
