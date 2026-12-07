"""Ticket vocabulary shared by the Civic API and the ``civic.intake`` worker (SAD Table 1.3).

Pure Python: no framework, no persistence. The names match the PostgreSQL enums of schema
``civic`` (``ticket_status``, ``subscriber_source``, ``media_type``) one to one.
"""

from __future__ import annotations

from enum import StrEnum
from uuid import UUID


class TicketStatus(StrEnum):
    """All 12 civic ticket states (SAD Table 1.3, architecture.md §3.E)."""

    SUBMITTED = "SUBMITTED"
    TRIAGED = "TRIAGED"
    ASSIGNED = "ASSIGNED"
    EN_ROUTE = "EN_ROUTE"
    IN_PROGRESS = "IN_PROGRESS"
    RESOLVED = "RESOLVED"
    CLOSED_VERIFIED = "CLOSED_VERIFIED"
    CLOSED_AUTO = "CLOSED_AUTO"
    DISPUTED_ESCALATED = "DISPUTED_ESCALATED"
    REOPENED = "REOPENED"
    CLOSED_BY_MANAGER = "CLOSED_BY_MANAGER"
    REJECTED = "REJECTED"


#: The 8 "open" states of the 30 m dedup rule (architecture.md §3.E), in Table 1.3 order.
OPEN_STATUSES: tuple[TicketStatus, ...] = (
    TicketStatus.SUBMITTED,
    TicketStatus.TRIAGED,
    TicketStatus.ASSIGNED,
    TicketStatus.EN_ROUTE,
    TicketStatus.IN_PROGRESS,
    TicketStatus.RESOLVED,
    TicketStatus.DISPUTED_ESCALATED,
    TicketStatus.REOPENED,
)


class TicketSource(StrEnum):
    """How a user is linked to a ticket (``ticket_subscribers.source``)."""

    REPORTER = "REPORTER"
    UPVOTE = "UPVOTE"


class MediaType(StrEnum):
    """``ticket_media.media_type`` and the ``media_type`` of ``POST /media/upload-urls``."""

    INITIAL = "INITIAL"
    COMPLETION = "COMPLETION"
    DISPUTE = "DISPUTE"


def ticket_ref(ticket_id: UUID) -> str:
    """Human label of a ticket: ``"CP-"`` + the first 8 hex digits, upper case (§17)."""
    return "CP-" + ticket_id.hex[:8].upper()
