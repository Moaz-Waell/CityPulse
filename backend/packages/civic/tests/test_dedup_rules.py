"""P3-02 R8: the ``decide()`` table of architecture.md §17, lock keys, push names (pure, no I/O)."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from civic.domain.dedup import (
    Decision,
    UpvoteTarget,
    decide,
    intake_category,
    intake_lock_keys,
    needs_nearby,
)
from civic.domain.geo import LatLng, NearbyRow, advisory_lock_key, lock_cells
from civic.domain.intake import IntakeMessage
from civic.domain.notifications import (
    REPORT_ACCEPTED,
    REPORT_FAILED,
    REPORT_MERGED,
    deep_link_for,
    push_for,
)
from civic.domain.receipts import INTAKE_FAILED, UPVOTE_TARGET_CLOSED, ReceiptStatus
from civic.domain.tickets import OPEN_STATUSES, TicketStatus

TAHRIR = LatLng(30.0444, 31.2357)
REPORTER = UUID("11111111-1111-4111-8111-111111111111")
OTHER_USER = UUID("22222222-2222-4222-8222-222222222222")
TARGET_ID = UUID("33333333-3333-4333-8333-333333333333")
NEAR_ID = UUID("44444444-4444-4444-8444-444444444444")
POTHOLE, LIGHT = 1, 2


def key(user: UUID = REPORTER) -> str:
    return f"uploads/{user}/{uuid4()}.jpg"


def report(category_id: int = POTHOLE, photos: int = 1) -> IntakeMessage:
    return IntakeMessage(
        receipt_id=uuid4(),
        reporter_id=REPORTER,
        category_id=category_id,
        location=TAHRIR,
        landmark_text=None,
        media_keys=tuple(key() for _ in range(photos)),
        upvote_ticket_id=None,
        submitted_at=datetime(2026, 12, 7, 10, 0, tzinfo=UTC),
    )


def upvote(photos: int = 0, target: UUID = TARGET_ID, user: UUID = REPORTER) -> IntakeMessage:
    return IntakeMessage(
        receipt_id=uuid4(),
        reporter_id=user,
        category_id=None,
        location=TAHRIR,
        landmark_text=None,
        media_keys=tuple(key(user) for _ in range(photos)),
        upvote_ticket_id=target,
        submitted_at=datetime(2026, 12, 7, 10, 0, tzinfo=UTC),
    )


def target(status: TicketStatus, category_id: int = LIGHT) -> UpvoteTarget:
    return UpvoteTarget(ticket_id=TARGET_ID, category_id=category_id, status=status.value)


NEAR = NearbyRow(ticket_id=NEAR_ID, status="SUBMITTED", distance_m=10.0, upvote_count=0)
CLOSED = TicketStatus.CLOSED_VERIFIED


# ---------------------------------------------------------------- decide() table
@pytest.mark.parametrize(
    ("message", "tgt", "nearby", "expected"),
    [
        pytest.param(report(), None, None, Decision.new_ticket(POTHOLE), id="report-no-match"),
        pytest.param(report(), None, NEAR, Decision.merge(NEAR_ID), id="report-match-30m"),
        pytest.param(
            report(LIGHT), None, None, Decision.new_ticket(LIGHT), id="report-other-category"
        ),
        pytest.param(
            upvote(), target(TicketStatus.SUBMITTED), None, Decision.merge(TARGET_ID),
            id="upvote-open",
        ),
        pytest.param(
            upvote(photos=2), target(TicketStatus.IN_PROGRESS), None, Decision.merge(TARGET_ID),
            id="upvote-open-with-photos",
        ),
        pytest.param(
            upvote(user=REPORTER), target(TicketStatus.TRIAGED), None, Decision.merge(TARGET_ID),
            id="self-upvote-merges-count-unchanged-by-repo",
        ),
        pytest.param(
            upvote(user=OTHER_USER), target(TicketStatus.REOPENED), None,
            Decision.merge(TARGET_ID), id="repeat-upvote-merges-count-unchanged-by-repo",
        ),
        pytest.param(
            upvote(), target(CLOSED), None, Decision.fail(UPVOTE_TARGET_CLOSED),
            id="upvote-closed-no-photos",
        ),
        pytest.param(
            upvote(photos=1), target(CLOSED), None, Decision.new_ticket(LIGHT),
            id="upvote-closed-photos-new-ticket-of-target-category",
        ),
        pytest.param(
            upvote(photos=1), target(CLOSED), NEAR, Decision.merge(NEAR_ID),
            id="upvote-closed-photos-merges-nearby",
        ),
        pytest.param(
            upvote(), None, None, Decision.fail(UPVOTE_TARGET_CLOSED),
            id="upvote-unknown-no-photos",
        ),
        pytest.param(
            upvote(photos=2), None, None, Decision.fail(UPVOTE_TARGET_CLOSED),
            id="upvote-unknown-with-photos",
        ),
        pytest.param(
            upvote(photos=1), None, NEAR, Decision.fail(UPVOTE_TARGET_CLOSED),
            id="upvote-unknown-ignores-nearby",
        ),
    ],
)  # fmt: skip
def test_decide(
    message: IntakeMessage, tgt: UpvoteTarget | None, nearby: NearbyRow | None, expected: Decision
) -> None:
    assert decide(message, tgt, nearby) == expected


@pytest.mark.parametrize("status", list(TicketStatus))
def test_upvote_target_open_matches_kernel_open_statuses(status: TicketStatus) -> None:
    expected = Decision.merge(TARGET_ID) if status in OPEN_STATUSES else None
    result = decide(upvote(), target(status), None)
    if expected is None:
        assert result == Decision.fail(UPVOTE_TARGET_CLOSED)
    else:
        assert result == expected


def test_intake_category() -> None:
    assert intake_category(report(LIGHT), None) == LIGHT
    assert intake_category(upvote(), target(TicketStatus.SUBMITTED, POTHOLE)) == POTHOLE
    assert intake_category(upvote(photos=1), None) is None  # unknown target: no category


def test_needs_nearby() -> None:
    assert needs_nearby(report(), None)
    assert not needs_nearby(upvote(photos=1), target(TicketStatus.SUBMITTED))
    assert not needs_nearby(upvote(), target(CLOSED))
    assert needs_nearby(upvote(photos=1), target(CLOSED))
    assert not needs_nearby(upvote(photos=1), None)


# ---------------------------------------------------------------- lock keys
def test_lock_keys_follow_sorted_cells_and_category() -> None:
    keys = intake_lock_keys(POTHOLE, TAHRIR.lat, TAHRIR.lng)
    cells = lock_cells(TAHRIR.lat, TAHRIR.lng)
    assert cells == sorted(cells)
    assert len(keys) == len(cells) == 9
    assert keys == [advisory_lock_key(POTHOLE, c) for c in cells]
    assert all(-(2**63) <= k < 2**63 for k in keys)
    assert set(keys).isdisjoint(intake_lock_keys(LIGHT, TAHRIR.lat, TAHRIR.lng))


def test_close_points_share_a_lock_key() -> None:
    # ~20 m north-east of Tahrir: the 3 x 3 blocks must overlap (same cell or neighbours).
    a = set(intake_lock_keys(POTHOLE, 30.0444, 31.2357))
    b = set(intake_lock_keys(POTHOLE, 30.04453, 31.23584))
    assert a & b


# ---------------------------------------------------------------- push names
def test_push_for_each_outcome() -> None:
    tid = UUID("abcdef01-2345-4678-9abc-def012345678")
    accepted = push_for(ReceiptStatus.ACCEPTED, tid, None)
    assert accepted.template == REPORT_ACCEPTED
    assert accepted.params == {"ticket_ref": "CP-ABCDEF01", "ticket_id": str(tid)}
    assert accepted.deep_link == f"citypulse://tickets/{tid}"
    merged = push_for(ReceiptStatus.MERGED, tid, None)
    assert (merged.template, merged.deep_link) == (REPORT_MERGED, deep_link_for(tid))
    failed = push_for(ReceiptStatus.FAILED, None, INTAKE_FAILED)
    assert failed.template == REPORT_FAILED
    assert failed.params == {"failure_code": INTAKE_FAILED}
    assert failed.deep_link == "citypulse://tickets"


def test_push_for_rejects_incomplete_outcomes() -> None:
    with pytest.raises(ValueError, match="failure code"):
        push_for(ReceiptStatus.FAILED, None, None)
    with pytest.raises(ValueError, match="ticket id"):
        push_for(ReceiptStatus.ACCEPTED, None, None)
    with pytest.raises(ValueError, match="QUEUED"):
        push_for(ReceiptStatus.QUEUED, uuid4(), None)
