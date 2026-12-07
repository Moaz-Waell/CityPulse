"""Civic push notifications of the intake worker (architecture.md §17 "Push templates").

Names only: the texts live in the worker's one template registry
(``worker/identity/notify/templates.py``). ``ticket_ref`` = ``civic.domain.tickets.ticket_ref``.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final
from uuid import UUID

from civic.domain.receipts import ReceiptStatus
from civic.domain.tickets import ticket_ref

REPORT_ACCEPTED: Final = "REPORT_ACCEPTED"
REPORT_MERGED: Final = "REPORT_MERGED"
REPORT_FAILED: Final = "REPORT_FAILED"

TEMPLATES: Final = frozenset({REPORT_ACCEPTED, REPORT_MERGED, REPORT_FAILED})

DEEP_LINK_TICKETS: Final = "citypulse://tickets"


def deep_link_for(ticket_id: UUID | None) -> str:
    """``citypulse://tickets/{ticket_id}``, or the list ``citypulse://tickets`` without one."""
    return DEEP_LINK_TICKETS if ticket_id is None else f"{DEEP_LINK_TICKETS}/{ticket_id}"


@dataclass(frozen=True, slots=True)
class CivicPush:
    template: str
    params: Mapping[str, str]
    deep_link: str


def push_for(status: ReceiptStatus, ticket_id: UUID | None, failure_code: str | None) -> CivicPush:
    """The push that tells the submitter how their report ended."""
    if status is ReceiptStatus.FAILED:
        if failure_code is None:
            raise ValueError("a FAILED push needs a failure code")
        return CivicPush(REPORT_FAILED, {"failure_code": failure_code}, deep_link_for(None))
    if ticket_id is None:
        raise ValueError("an ACCEPTED or MERGED push needs a ticket id")
    template = {ReceiptStatus.ACCEPTED: REPORT_ACCEPTED, ReceiptStatus.MERGED: REPORT_MERGED}.get(
        status
    )
    if template is None:
        raise ValueError("no push for a QUEUED receipt")
    params = {"ticket_ref": ticket_ref(ticket_id), "ticket_id": str(ticket_id)}
    return CivicPush(template, params, deep_link_for(ticket_id))


__all__ = [
    "DEEP_LINK_TICKETS",
    "REPORT_ACCEPTED",
    "REPORT_FAILED",
    "REPORT_MERGED",
    "TEMPLATES",
    "CivicPush",
    "deep_link_for",
    "push_for",
]
