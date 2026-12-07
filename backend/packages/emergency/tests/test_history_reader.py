"""``SqlHistoryReader`` on real PostGIS, read as ``emergency_svc`` (SELECT only, D4-6; task R8).

Rows are written as the admin login (like the P4-03 archive consumer would), in a 2030 window of
their own so the shared session server needs no cleanup.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import pytest
from alembic import command

from emergency.adapters.history_reader import SqlHistoryReader
from emergency.domain.alerts import AlertStatus, Branch, Priority
from emergency.domain.ports import HistoryQuery

T0 = datetime(2030, 3, 1, 12, 0, 0, tzinfo=UTC)
PHONE = "+201000000003"

INSERT_ALERT = """
INSERT INTO emergency.emergencies (id, reporter_id, reporter_phone, reporter_kyc_status, branch,
    sub_type, priority, status, initial_location, audio_key, handled_by, last_event_seq,
    created_at, acknowledged_at, closed_at)
VALUES (CAST(:id AS uuid), CAST(:reporter AS uuid), :phone, 'VERIFIED', :branch, :sub_type,
    :priority, :status, ST_GeogFromText(:point), :audio_key, CAST(:handler AS uuid), :seq,
    :created_at, :acknowledged_at, :closed_at)
"""
INSERT_HISTORY = """
INSERT INTO emergency.emergency_status_history (emergency_id, source_event_id, from_status,
    to_status, actor_id, changed_at)
VALUES (CAST(:id AS uuid), :source, :from_status, :to_status, CAST(:actor AS uuid), :at)
"""
INSERT_CALL = """
INSERT INTO emergency.emergency_calls (id, emergency_id, dispatcher_id, status, last_event_seq,
    requested_at, answered_at, ended_at, duration_sec)
VALUES (CAST(:call AS uuid), CAST(:id AS uuid), CAST(:dispatcher AS uuid), 'COMPLETED', 7,
    :requested, :answered, :ended, 45)
"""


@pytest.fixture(scope="module")
def emergency_db(postgres: Any) -> Any:
    db = postgres.package("emergency")
    db.alembic(command.upgrade, "head")
    return db


def alert_row(alert_id: str, minutes: int, **changes: Any) -> tuple[str, dict[str, Any]]:
    values: dict[str, Any] = {
        "id": alert_id,
        "reporter": str(uuid4()),
        "phone": PHONE,
        "branch": "AMBULANCE",
        "sub_type": "UNCONSCIOUS",
        "priority": "P1",
        "status": "CLOSED",
        "point": "POINT(31.2357 30.0444)",
        "audio_key": None,
        "handler": str(uuid4()),
        "seq": 5,
        "created_at": T0 + timedelta(minutes=minutes),
        "acknowledged_at": T0 + timedelta(minutes=minutes, seconds=20),
        "closed_at": T0 + timedelta(minutes=minutes + 30),
    }
    values.update(changes)
    return INSERT_ALERT, values


@pytest.fixture(scope="module")
def seeded(emergency_db: Any) -> dict[str, Any]:
    ids = [str(uuid4()) for _ in range(5)]
    dispatcher = str(uuid4())
    statements: list[Any] = [
        alert_row(ids[0], 0, audio_key=f"sos/{ids[0]}/audio.m4a"),
        alert_row(ids[1], 10, branch="FIRE", sub_type="GAS_LEAK", status="FALSE_ALARM"),
        alert_row(ids[2], 20, branch="POLICE", sub_type=None, priority="P2", handler=None),
        alert_row(ids[3], 30),
        alert_row(ids[4], 30),  # same created_at as ids[3]: the id breaks the tie
        (
            INSERT_HISTORY,
            {
                "id": ids[0],
                "source": f"{uuid4()}-1",
                "from_status": None,
                "to_status": "RECEIVED",
                "actor": str(uuid4()),
                "at": T0,
            },
        ),
        (
            INSERT_HISTORY,
            {
                "id": ids[0],
                "source": f"{uuid4()}-2",
                "from_status": "RECEIVED",
                "to_status": "ACKNOWLEDGED",
                "actor": dispatcher,
                "at": T0 + timedelta(seconds=20),
            },
        ),
        (
            INSERT_CALL,
            {
                "call": str(uuid4()),
                "id": ids[0],
                "dispatcher": dispatcher,
                "requested": T0 + timedelta(minutes=1),
                "answered": T0 + timedelta(minutes=1, seconds=5),
                "ended": T0 + timedelta(minutes=1, seconds=50),
            },
        ),
    ]
    emergency_db.run(*statements, commit=True)
    return {"ids": ids, "dispatcher": dispatcher}


@pytest.fixture
async def reader(emergency_db: Any) -> AsyncIterator[SqlHistoryReader]:
    url = emergency_db.url("emergency_svc")
    history = SqlHistoryReader(lambda: url)
    yield history
    await history.aclose()


async def test_alert_view_from_the_archive(reader: SqlHistoryReader, seeded: Any) -> None:
    first = seeded["ids"][0]
    view = await reader.alert(first)
    assert view is not None
    assert view.id == first
    assert view.branch is Branch.AMBULANCE
    assert view.sub_type == "UNCONSCIOUS"
    assert view.priority is Priority.P1
    assert view.status is AlertStatus.CLOSED
    assert (round(view.lat, 4), round(view.lng, 4)) == (30.0444, 31.2357)
    assert view.accuracy_m is None
    assert view.audio_available is True
    assert view.seq == 5
    assert view.created_at == T0
    assert view.closed_at == T0 + timedelta(minutes=30)
    assert PHONE not in repr(view.to_dict())
    assert await reader.audio_key(first) == f"sos/{first}/audio.m4a"
    assert await reader.alert(str(uuid4())) is None
    assert await reader.audio_key(str(uuid4())) is None


async def test_history_and_calls(reader: SqlHistoryReader, seeded: Any) -> None:
    first = seeded["ids"][0]
    entries = await reader.history(first)
    assert [(e.from_status, e.to_status) for e in entries] == [
        (None, AlertStatus.RECEIVED),
        (AlertStatus.RECEIVED, AlertStatus.ACKNOWLEDGED),
    ]
    assert entries[1].actor_id == seeded["dispatcher"]
    (call,) = await reader.calls(first)
    assert call.status == "COMPLETED"
    assert call.duration_sec == 45
    assert call.answered_at == T0 + timedelta(minutes=1, seconds=5)
    assert await reader.history(seeded["ids"][1]) == []


async def test_search_newest_first_with_keyset_pages(reader: SqlHistoryReader, seeded: Any) -> None:
    ids = seeded["ids"]
    window: Any = {"since": T0, "until": T0 + timedelta(days=1)}
    page = await reader.search(HistoryQuery(limit=2, **window))
    tied = sorted([ids[3], ids[4]], reverse=True)  # created_at DESC, id DESC
    assert [v.id for v in page.items] == tied
    assert page.next_after == (T0 + timedelta(minutes=30), tied[1])
    rest = await reader.search(HistoryQuery(limit=2, after=page.next_after, **window))
    assert [v.id for v in rest.items] == [ids[2], ids[1]]
    last = await reader.search(HistoryQuery(limit=2, after=rest.next_after, **window))
    assert [v.id for v in last.items] == [ids[0]]
    assert last.next_after is None


async def test_search_filters(reader: SqlHistoryReader, seeded: Any) -> None:
    ids = seeded["ids"]
    window: Any = {"since": T0, "until": T0 + timedelta(days=1), "limit": 20}
    fire = await reader.search(HistoryQuery(branch=Branch.FIRE, **window))
    assert [v.id for v in fire.items] == [ids[1]]
    false_alarms = await reader.search(HistoryQuery(status=AlertStatus.FALSE_ALARM, **window))
    assert [v.id for v in false_alarms.items] == [ids[1]]
    police = await reader.search(HistoryQuery(branch=Branch.POLICE, **window))
    (view,) = police.items
    assert view.sub_type is None
    assert view.handled_by is None
    before = await reader.search(
        HistoryQuery(since=T0 - timedelta(days=1), until=T0, limit=20)  # `until` is exclusive
    )
    assert before.items == []


async def test_the_service_login_cannot_write(emergency_db: Any, seeded: Any) -> None:
    from sqlalchemy.exc import ProgrammingError

    with pytest.raises(ProgrammingError, match="permission denied"):
        emergency_db.run(
            "UPDATE emergency.emergencies SET status = 'CLOSED'", login="emergency_svc"
        )


async def test_reporter_rows_hide_the_actor_id(reader: SqlHistoryReader, emergency_db: Any) -> None:
    """Architect decision on P4-01: rows the reporter caused (RECEIVED, CANCELLED) return
    ``actor_id: null``; a dispatcher's row keeps its id."""
    alert_id, reporter, dispatcher = str(uuid4()), str(uuid4()), str(uuid4())
    start = T0 + timedelta(days=2)  # outside the search tests' window
    rows: list[tuple[str | None, str, str]] = [
        (None, "RECEIVED", reporter),
        ("RECEIVED", "ACKNOWLEDGED", dispatcher),
        ("ACKNOWLEDGED", "CANCELLED", reporter),
    ]
    emergency_db.run(
        alert_row(
            alert_id, 0, reporter=reporter, handler=dispatcher, status="CANCELLED", created_at=start
        ),
        *[
            (
                INSERT_HISTORY,
                {
                    "id": alert_id,
                    "source": f"{uuid4()}-{n}",
                    "from_status": from_status,
                    "to_status": to_status,
                    "actor": actor,
                    "at": start + timedelta(seconds=n),
                },
            )
            for n, (from_status, to_status, actor) in enumerate(rows)
        ],
        commit=True,
    )
    entries = await reader.history(alert_id)
    assert [(e.to_status, e.actor_id) for e in entries] == [
        (AlertStatus.RECEIVED, None),
        (AlertStatus.ACKNOWLEDGED, dispatcher),
        (AlertStatus.CANCELLED, None),
    ]
