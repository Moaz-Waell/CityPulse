"""Ticket reads: nearby pre-check, my tickets, staff list, one ticket (architecture.md §17).

Visibility (decided here, applied in SQL by the reader): a citizen sees a ticket only through a
``ticket_subscribers`` row (reporter or upvoter); DISPATCHER and MANAGER see all; a WORKER sees
tickets that have a work order for a crew they belong to; anything else → ``404
TICKET_NOT_FOUND``. Reads never carry another user's ``reporter_id`` or any phone number.
Pagination: newest first, keyset on ``(created_at, id)``, opaque cursor (:func:`encode_cursor`).
"""

from __future__ import annotations

import base64
import binascii
import math
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol
from uuid import UUID

from civic.domain.access import (
    CITIZEN,
    STAFF_ROLES,
    TICKET_NOT_FOUND,
    WORKER,
    Caller,
    InvalidInputError,
    NotFoundError,
)
from civic.domain.categories import CategoryService
from civic.domain.geo import EGYPT_BOUNDS, LatLng
from civic.domain.media_rules import MediaSigner
from civic.domain.ports import NearbyFinder
from civic.domain.tickets import TicketStatus

DEFAULT_LIMIT = 20
MAX_LIMIT = 100


# ---------------------------------------------------------------- read models
@dataclass(frozen=True, slots=True)
class TicketRow:
    id: UUID
    category_id: int
    status: str
    severity: str
    location: LatLng
    landmark_text: str | None
    upvote_count: int
    zone_id: int | None
    created_at: datetime
    updated_at: datetime
    resolved_at: datetime | None
    closed_at: datetime | None
    #: The viewer's relation (REPORTER | UPVOTE) for citizens; ``None`` for staff.
    source: str | None


@dataclass(frozen=True, slots=True)
class HistoryRow:
    from_status: str | None
    to_status: str
    actor_role: str
    reason: str | None
    changed_at: datetime


@dataclass(frozen=True, slots=True)
class PhotoRow:
    id: UUID
    media_type: str
    storage_key: str
    captured_at: datetime | None
    created_at: datetime


@dataclass(frozen=True, slots=True)
class Photo:
    id: UUID
    media_type: str
    url: str
    expires_at: datetime
    captured_at: datetime | None
    created_at: datetime


@dataclass(frozen=True, slots=True)
class WorkOrderRef:
    """The ticket's ``ACTIVE`` work order, else its latest one (§20.3 "ticket detail addition").

    Never ``assigned_by``.
    """

    id: UUID
    crew_id: int
    status: str
    assigned_at: datetime
    completed_at: datetime | None


@dataclass(frozen=True, slots=True)
class TicketDetail:
    ticket: TicketRow
    history: list[HistoryRow]
    photos: list[Photo]
    work_order: WorkOrderRef | None = None


@dataclass(frozen=True, slots=True)
class Page:
    items: list[TicketRow]
    next_cursor: str | None


@dataclass(frozen=True, slots=True)
class NearbyMatch:
    ticket_id: UUID
    status: str
    distance_m: float
    upvote_count: int
    photo_url: str | None


# ---------------------------------------------------------------- cursor / filters
@dataclass(frozen=True, slots=True)
class CursorKey:
    created_at: datetime
    id: UUID


def encode_cursor(key: CursorKey) -> str:
    """Opaque URL-safe base64 (no padding) of ``"<created_at ISO>|<id>"``."""
    raw = f"{key.created_at.isoformat()}|{key.id}".encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(cursor: str) -> CursorKey:
    """Inverse of :func:`encode_cursor`; anything else → ``422 VALIDATION_FAILED`` (``cursor``)."""
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode()
        moment, ident = raw.split("|")
        created_at = datetime.fromisoformat(moment)
        if created_at.utcoffset() is None:
            raise ValueError("naive")
        return CursorKey(created_at=created_at, id=UUID(ident))
    except ValueError, UnicodeDecodeError, binascii.Error:
        raise InvalidInputError(
            "cursor", "The cursor is not valid. Start again from page 1."
        ) from None


@dataclass(frozen=True, slots=True)
class BBox:
    min_lng: float
    min_lat: float
    max_lng: float
    max_lat: float


def parse_bbox(text: str) -> BBox:
    """``min_lng,min_lat,max_lng,max_lat`` (WGS 84) → :class:`BBox`, else 422 (``bbox``)."""
    error = InvalidInputError("bbox", "Use bbox=min_lng,min_lat,max_lng,max_lat in degrees.")
    parts = text.split(",")
    if len(parts) != 4:
        raise error
    try:
        min_lng, min_lat, max_lng, max_lat = (float(p) for p in parts)
    except ValueError:
        raise error from None
    values = (min_lng, min_lat, max_lng, max_lat)
    if not all(math.isfinite(v) for v in values):
        raise error
    if not (-180 <= min_lng < max_lng <= 180 and -90 <= min_lat < max_lat <= 90):
        raise error
    return BBox(min_lng=min_lng, min_lat=min_lat, max_lng=max_lng, max_lat=max_lat)


@dataclass(frozen=True, slots=True)
class TicketFilter:
    statuses: tuple[TicketStatus, ...] = ()
    zone_id: int | None = None
    category_id: int | None = None
    bbox: BBox | None = None


class ViewScope(StrEnum):
    """Which tickets a viewer may read (see module docstring)."""

    ALL = "ALL"  # DISPATCHER, MANAGER
    SUBSCRIBER = "SUBSCRIBER"  # CITIZEN: reporter or upvoter
    CREW = "CREW"  # WORKER: a work order of one of their crews


def scope_for(caller: Caller) -> ViewScope | None:
    if caller.role in STAFF_ROLES:
        return ViewScope.ALL
    if caller.role == CITIZEN:
        return ViewScope.SUBSCRIBER
    if caller.role == WORKER:
        return ViewScope.CREW
    return None


# ---------------------------------------------------------------- port
class TicketReader(Protocol):
    async def list_mine(
        self, user_id: UUID, *, limit: int, after: CursorKey | None
    ) -> list[TicketRow]:
        """Up to ``limit`` tickets the user reported or upvoted, newest first."""
        ...

    async def list_all(
        self, filters: TicketFilter, *, limit: int, after: CursorKey | None
    ) -> list[TicketRow]:
        """Up to ``limit`` tickets matching ``filters``, newest first (one SQL query)."""
        ...

    async def get(self, ticket_id: UUID, *, scope: ViewScope, user_id: UUID) -> TicketRow | None:
        """The ticket if visible in ``scope`` for ``user_id``, else ``None``."""
        ...

    async def history(self, ticket_id: UUID) -> list[HistoryRow]: ...

    async def photos(self, ticket_id: UUID) -> list[PhotoRow]: ...

    async def earliest_initial_photo(self, ticket_id: UUID) -> str | None:
        """Storage key of the ticket's earliest ``INITIAL`` photo."""
        ...

    async def current_work_order(self, ticket_id: UUID) -> WorkOrderRef | None:
        """The ``ACTIVE`` work order, else the latest by ``assigned_at``, else ``None``."""
        ...


# ---------------------------------------------------------------- use cases
def _check_limit(limit: int) -> int:
    if not 1 <= limit <= MAX_LIMIT:
        raise InvalidInputError("limit", f"limit must be between 1 and {MAX_LIMIT}.")
    return limit


def _page(rows: list[TicketRow], limit: int) -> Page:
    items = rows[:limit]
    more = len(rows) > limit
    cursor = encode_cursor(CursorKey(items[-1].created_at, items[-1].id)) if more else None
    return Page(items=items, next_cursor=cursor)


class TicketReadService:
    def __init__(
        self,
        reader: TicketReader,
        finder: NearbyFinder,
        categories: CategoryService,
        signer: MediaSigner,
    ) -> None:
        self._reader = reader
        self._finder = finder
        self._categories = categories
        self._signer = signer

    async def nearby(self, lat: float, lng: float, category_id: int) -> NearbyMatch | None:
        """FR-05 pre-check: the closest open ticket of the category within 30 m, or ``None``."""
        if not EGYPT_BOUNDS.lat_min <= lat <= EGYPT_BOUNDS.lat_max:
            raise InvalidInputError("lat", "The location must be inside Egypt.")
        if not EGYPT_BOUNDS.lng_min <= lng <= EGYPT_BOUNDS.lng_max:
            raise InvalidInputError("lng", "The location must be inside Egypt.")
        await self._categories.require_active(category_id)
        row = await self._finder.find_open_nearby(lat=lat, lng=lng, category_id=category_id)
        if row is None:
            return None
        key = await self._reader.earliest_initial_photo(row.ticket_id)
        return NearbyMatch(
            ticket_id=row.ticket_id,
            status=row.status,
            distance_m=round(row.distance_m, 1),
            upvote_count=row.upvote_count,
            photo_url=None if key is None else self._signer.download_url(key).url,
        )

    async def mine(self, caller: Caller, *, limit: int, cursor: str | None) -> Page:
        limit = _check_limit(limit)
        after = decode_cursor(cursor) if cursor else None
        rows = await self._reader.list_mine(caller.sub, limit=limit + 1, after=after)
        return _page(rows, limit)

    async def list(self, filters: TicketFilter, *, limit: int, cursor: str | None) -> Page:
        limit = _check_limit(limit)
        after = decode_cursor(cursor) if cursor else None
        rows = await self._reader.list_all(filters, limit=limit + 1, after=after)
        return _page(rows, limit)

    async def detail(self, caller: Caller, ticket_id: UUID) -> TicketDetail:
        scope = scope_for(caller)
        ticket = (
            None
            if scope is None
            else await self._reader.get(ticket_id, scope=scope, user_id=caller.sub)
        )
        if ticket is None:
            raise NotFoundError(TICKET_NOT_FOUND, "No ticket with this id is visible to you.")
        history = await self._reader.history(ticket_id)
        photos = []
        for row in await self._reader.photos(ticket_id):
            signed = self._signer.download_url(row.storage_key)
            photos.append(
                Photo(
                    id=row.id,
                    media_type=row.media_type,
                    url=signed.url,
                    expires_at=signed.expires_at,
                    captured_at=row.captured_at,
                    created_at=row.created_at,
                )
            )
        work_order = await self._reader.current_work_order(ticket_id)
        return TicketDetail(ticket=ticket, history=history, photos=photos, work_order=work_order)
