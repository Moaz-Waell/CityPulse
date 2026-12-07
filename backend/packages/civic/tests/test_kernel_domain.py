"""P3-01 Part A: tickets, receipts, media keys and the ``civic.report.submitted`` v1 message."""

from __future__ import annotations

import copy
import json
from datetime import UTC, datetime, timedelta, timezone
from typing import Any
from uuid import UUID, uuid4

import pytest

from civic.adapters.models import OPEN_TICKET_STATUSES, ticket_status
from civic.domain import intake
from civic.domain.geo import LatLng
from civic.domain.intake import IntakeMessage
from civic.domain.media import (
    MAX_BYTES,
    MEDIA_KEY_RE,
    is_media_key,
    key_owned_by,
    new_media_key,
    object_key,
)
from civic.domain.receipts import FAILURE_CODES, ReceiptStatus
from civic.domain.tickets import OPEN_STATUSES, MediaType, TicketSource, TicketStatus, ticket_ref

USER = UUID("abcdef11-2222-4333-8444-555555555555")
OTHER = UUID("99999999-2222-4333-8444-555555555555")


# ---------------------------------------------------------------- tickets / receipts
def test_ticket_states_match_the_database_enum() -> None:
    assert [s.value for s in TicketStatus] == list(ticket_status.enums)
    assert len(TicketStatus) == 12
    assert tuple(s.value for s in OPEN_STATUSES) == OPEN_TICKET_STATUSES
    assert {s.value for s in TicketSource} == {"REPORTER", "UPVOTE"}
    assert {m.value for m in MediaType} == {"INITIAL", "COMPLETION", "DISPUTE"}


def test_ticket_ref() -> None:
    assert ticket_ref(UUID("7b1cdeaf-0000-4000-8000-000000000000")) == "CP-7B1CDEAF"


def test_receipt_vocabulary() -> None:
    assert [s.value for s in ReceiptStatus] == ["QUEUED", "ACCEPTED", "MERGED", "FAILED"]
    assert {
        "MEDIA_MISSING",
        "CATEGORY_INACTIVE",
        "UPVOTE_TARGET_CLOSED",
        "INTAKE_FAILED",
    } == FAILURE_CODES


# ---------------------------------------------------------------- media keys
def test_media_keys() -> None:
    media_id = uuid4()
    key = new_media_key(USER, media_id)
    assert key == f"uploads/{USER}/{media_id}.jpg"
    assert MEDIA_KEY_RE.pattern == r"^uploads/[0-9a-f-]{36}/[0-9a-f-]{36}\.jpg$"
    assert is_media_key(key)
    assert key_owned_by(key, USER)
    assert key_owned_by(key, str(USER).upper())
    assert not key_owned_by(key, OTHER)
    assert object_key(key) == f"civic-media/{key}"
    assert MAX_BYTES == 1_048_576


@pytest.mark.parametrize(
    "key",
    [
        f"uploads/{USER}/{USER}.png",
        f"uploads/{USER}/../{USER}.jpg",
        f"civic-media/uploads/{USER}/{USER}.jpg",
        f"uploads/{str(USER).upper()}/{USER}.jpg",
        f"uploads/{USER}/{USER}.jpg\n",
        "",
    ],
)
def test_malformed_keys_are_not_owned(key: str) -> None:
    assert not is_media_key(key)
    assert not key_owned_by(key, USER)


# ---------------------------------------------------------------- IntakeMessage
def report(**changes: Any) -> IntakeMessage:
    values: dict[str, Any] = {
        "receipt_id": uuid4(),
        "reporter_id": USER,
        "category_id": 1,
        "location": LatLng(30.0444, 31.2357),
        "landmark_text": "قرب محطة المترو",
        "media_keys": (new_media_key(USER, uuid4()),),
        "upvote_ticket_id": None,
        "submitted_at": datetime(2026, 12, 7, 10, 0, tzinfo=UTC),
    }
    values.update(changes)
    return IntakeMessage(**values)


def test_constants() -> None:
    assert intake.STREAM == "civic.intake"
    assert intake.GROUP == "civic-workers"
    assert intake.MESSAGE_TYPE == "civic.report.submitted"
    assert intake.VERSION == 1


def test_round_trip_report_and_upvote() -> None:
    message = report()
    data = message.to_data()
    assert list(data) == list(intake.FIELDS)
    assert data["submitted_at"] == "2026-12-07T10:00:00Z"
    assert data["location"] == {"lat": 30.0444, "lng": 31.2357}
    assert IntakeMessage.from_data(json.loads(json.dumps(data))) == message
    assert message.is_report
    assert not message.is_upvote

    upvote = report(category_id=None, upvote_ticket_id=uuid4(), media_keys=(), landmark_text=None)
    assert IntakeMessage.from_data(json.loads(json.dumps(upvote.to_data()))) == upvote
    assert upvote.is_upvote


def test_submitted_at_keeps_the_instant_from_another_offset() -> None:
    cairo = timezone(timedelta(hours=2))
    message = report(submitted_at=datetime(2026, 12, 7, 12, 0, tzinfo=cairo))
    assert message.to_data()["submitted_at"] == "2026-12-07T10:00:00Z"


def _mutated(**changes: Any) -> dict[str, Any]:
    data = copy.deepcopy(report().to_data())
    for name, value in changes.items():
        if value is KeyError:
            del data[name]
        else:
            data[name] = value
    return data


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (_mutated(extra=1), "unknown field"),
        (_mutated(media_keys=KeyError), "missing field"),
        (_mutated(landmark_text=KeyError), "missing field"),
        (_mutated(receipt_id="nope"), "receipt_id"),
        (_mutated(receipt_id=5), "receipt_id"),
        (_mutated(category_id="1"), "category_id"),
        (_mutated(category_id=True), "category_id"),
        (_mutated(category_id=0), "category_id"),
        (_mutated(category_id=None), "exactly one"),
        (_mutated(upvote_ticket_id=str(uuid4())), "exactly one"),
        (_mutated(location={"lat": 30.0}), "location"),
        (_mutated(location={"lat": 30.0, "lng": 31.0, "alt": 1}), "location"),
        (_mutated(location={"lat": "30", "lng": 31.0}), "location.lat"),
        (_mutated(location={"lat": 95.0, "lng": 31.0}), "location"),
        (_mutated(landmark_text=7), "landmark_text"),
        (_mutated(landmark_text="  "), "landmark_text"),
        (_mutated(media_keys="k"), "media_keys"),
        (_mutated(media_keys=[]), "media_keys"),
        (_mutated(media_keys=["uploads/x.jpg"]), "media_keys"),
        (_mutated(submitted_at="yesterday"), "submitted_at"),
        (_mutated(submitted_at="2026-12-07T10:00:00"), "submitted_at"),
        ([], "not a JSON object"),
    ],
)
def test_from_data_is_strict(data: Any, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        IntakeMessage.from_data(data)


def test_errors_never_quote_values() -> None:
    secret = "uploads/not-a-key-of-anyone.jpg"
    with pytest.raises(ValueError, match="media_keys") as info:
        IntakeMessage.from_data(_mutated(media_keys=[secret]))
    assert secret not in str(info.value)


def test_media_count_and_duplicates() -> None:
    keys = tuple(new_media_key(USER, uuid4()) for _ in range(4))
    with pytest.raises(ValueError, match="1-3"):
        report(media_keys=keys)
    with pytest.raises(ValueError, match="duplicates"):
        report(media_keys=(keys[0], keys[0]))
    with pytest.raises(ValueError, match="0-3"):
        report(category_id=None, upvote_ticket_id=uuid4(), media_keys=keys)
    assert report(media_keys=keys[:3]).media_keys == keys[:3]
