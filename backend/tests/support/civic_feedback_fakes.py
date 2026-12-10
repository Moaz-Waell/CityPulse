"""In-memory fakes of the P5-02 ports (``FeedbackTx``, ``DisputeReader``, signer), built on the
P5-01 fakes (``civic_workflow_fakes``). The unit of work commits a deep copy only when the block
ends normally, so a raised error rolls everything back.
"""

from __future__ import annotations

import copy
from collections.abc import AsyncIterator
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass, field, replace
from datetime import timedelta
from uuid import UUID, uuid4

from civic.domain.feedback_service import (
    Dispute,
    DisputePhotoRow,
    DisputeRow,
    DisputeStatus,
    DisputeTicket,
)
from civic.domain.media_rules import DownloadUrl, UploadUrl
from civic.domain.ticket_reads import CursorKey
from civic.domain.tickets import MediaType, TicketStatus
from civic.domain.work_orders import WorkOrder, WorkOrderStatus
from civic.domain.workflow import LockedTicket
from civic_workflow_fakes import NOW, FakeDb, FakeTx, add_work_order


@dataclass
class Rating:
    work_order_id: UUID
    rated_by: UUID
    speed: int
    quality: int
    comment: str | None


@dataclass
class StoredDispute:
    dispute: Dispute
    photo_media_id: UUID
    raised_by: UUID
    decided_by: UUID | None = None


@dataclass
class FeedbackDb(FakeDb):
    ratings: dict[UUID, Rating] = field(default_factory=dict)
    disputes: dict[UUID, StoredDispute] = field(default_factory=dict)
    #: storage_key -> (media id, ticket id, work order id, uploaded_by)
    dispute_media: dict[str, tuple[UUID, UUID, UUID, UUID]] = field(default_factory=dict)
    #: make the next insert_rating / insert_dispute hit the unique index (race)
    rating_race: bool = False
    dispute_race: bool = False


class FakeFeedbackTx(FakeTx):
    db: FeedbackDb

    def __init__(self, db: FeedbackDb) -> None:
        super().__init__(db)

    async def resolving_work_order(self, ticket_id: UUID) -> UUID | None:
        done = [
            w
            for w in self.db.work_orders.values()
            if w.ticket_id == ticket_id and w.status is WorkOrderStatus.COMPLETED
        ]
        done.sort(key=lambda w: w.completed_at or NOW)
        return done[-1].id if done else None

    async def insert_rating(
        self,
        *,
        work_order_id: UUID,
        rated_by: UUID,
        speed_rating: int,
        quality_rating: int,
        comment: str | None,
    ) -> bool:
        self.calls.append("insert_rating")
        if self.db.rating_race or work_order_id in self.db.ratings:
            return False
        self.db.ratings[work_order_id] = Rating(
            work_order_id, rated_by, speed_rating, quality_rating, comment
        )
        return True

    async def dispute_exists(self, work_order_id: UUID) -> bool:
        return any(d.dispute.work_order_id == work_order_id for d in self.db.disputes.values())

    async def insert_dispute_photo(
        self, *, ticket_id: UUID, work_order_id: UUID, media_key: str, uploaded_by: UUID
    ) -> UUID | None:
        self.calls.append("insert_dispute_photo")
        if media_key in self.db.dispute_media or media_key in self.db.media:
            return None
        media_id = uuid4()
        self.db.dispute_media[media_key] = (media_id, ticket_id, work_order_id, uploaded_by)
        return media_id

    async def insert_dispute(
        self,
        *,
        ticket_id: UUID,
        work_order_id: UUID,
        photo_media_id: UUID,
        raised_by: UUID,
        reason: str,
    ) -> Dispute | None:
        self.calls.append("insert_dispute")
        if self.db.dispute_race or await self.dispute_exists(work_order_id):
            return None
        d = Dispute(uuid4(), ticket_id, work_order_id, DisputeStatus.OPEN, reason, NOW, None, None)
        self.db.disputes[d.id] = StoredDispute(d, photo_media_id, raised_by)
        return d

    async def lock_dispute(self, dispute_id: UUID) -> Dispute | None:
        self.calls.append("lock_dispute")
        stored = self.db.disputes.get(dispute_id)
        return None if stored is None else stored.dispute

    async def decide_dispute(
        self, dispute_id: UUID, status: DisputeStatus, decided_by: UUID, reason: str
    ) -> Dispute:
        stored = self.db.disputes[dispute_id]
        decided = replace(
            stored.dispute,
            status=status,
            decided_at=NOW + timedelta(minutes=5),
            decision_reason=reason,
        )
        self.db.disputes[dispute_id] = replace(stored, dispute=decided, decided_by=decided_by)
        return decided


class FeedbackUow:
    def __init__(self, db: FeedbackDb | None = None) -> None:
        self.db = db or FeedbackDb()
        self.commits = 0
        self.rollbacks = 0
        self.last: FakeFeedbackTx | None = None

    def begin(self) -> AbstractAsyncContextManager[FakeFeedbackTx]:
        return self._tx()

    @asynccontextmanager
    async def _tx(self) -> AsyncIterator[FakeFeedbackTx]:
        work = copy.deepcopy(self.db)
        tx = FakeFeedbackTx(work)
        self.last = tx
        try:
            yield tx
        except BaseException:
            self.rollbacks += 1
            raise
        self.db.__dict__.update(work.__dict__)
        self.commits += 1


class FakeSigner:
    def upload_url(self, media_key: str) -> UploadUrl:  # pragma: no cover - unused here
        raise NotImplementedError

    def download_url(self, media_key: str) -> DownloadUrl:
        return DownloadUrl(
            url=f"http://storage/media/civic-media/{media_key}?sig=x", expires_at=NOW
        )


class FakeDisputes:
    """``DisputeReader`` over a fixed list of rows and photos; records its calls."""

    def __init__(
        self, rows: list[DisputeRow] | None = None, photos: list[DisputePhotoRow] | None = None
    ) -> None:
        self.rows = rows or []
        self.photo_rows = photos or []
        self.page_calls: list[tuple[DisputeStatus, int, CursorKey | None]] = []
        self.photo_calls: list[tuple[list[UUID], list[UUID], list[UUID]]] = []

    async def page(
        self, status: DisputeStatus, *, limit: int, after: CursorKey | None
    ) -> list[DisputeRow]:
        self.page_calls.append((status, limit, after))
        rows = [r for r in self.rows if r.dispute.status is status]
        if after is not None:
            rows = [
                r
                for r in rows
                if (r.dispute.created_at, r.dispute.id) < (after.created_at, after.id)
            ]
        rows.sort(key=lambda r: (r.dispute.created_at, r.dispute.id), reverse=True)
        return rows[:limit]

    async def photos(
        self, *, ticket_ids: list[UUID], work_order_ids: list[UUID], photo_ids: list[UUID]
    ) -> list[DisputePhotoRow]:
        self.photo_calls.append((ticket_ids, work_order_ids, photo_ids))
        return [
            p
            for p in self.photo_rows
            if (p.media_type is MediaType.INITIAL and p.ticket_id in ticket_ids)
            or (p.media_type is MediaType.COMPLETION and p.work_order_id in work_order_ids)
            or p.id in photo_ids
        ]


def resolved(db: FeedbackDb, ticket: LockedTicket, crew_id: int = 1) -> WorkOrder:
    """Put ``ticket`` in RESOLVED with a COMPLETED work order (the resolving one)."""
    db.tickets[ticket.id] = replace(ticket, status=TicketStatus.RESOLVED, resolved_at=NOW)
    w = add_work_order(db, ticket, crew_id, WorkOrderStatus.COMPLETED)
    w = replace(w, completed_at=NOW)
    db.work_orders[w.id] = w
    return w


def dispute_ticket(ticket_id: UUID | None = None) -> DisputeTicket:
    from civic_workflow_fakes import PIN

    return DisputeTicket(
        id=ticket_id or uuid4(),
        category_id=1,
        status=TicketStatus.DISPUTED_ESCALATED,
        severity="HIGH",
        location=PIN,
        landmark_text="by the bridge",
        zone_id=1,
        upvote_count=2,
    )


__all__ = [
    "FakeDisputes",
    "FakeFeedbackTx",
    "FakeSigner",
    "FeedbackDb",
    "FeedbackUow",
    "Rating",
    "StoredDispute",
    "dispute_ticket",
    "resolved",
]
