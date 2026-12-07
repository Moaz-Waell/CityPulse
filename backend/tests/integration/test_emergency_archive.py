"""P4-03 R9 (a), (b), (c), (e), (f): Emergency API → ``emergency.archive`` → worker (concurrency 4,
login ``emergency_archive``) → PostgreSQL, on testcontainers PostGIS + Redis.

(g) "``emergency_svc`` cannot INSERT" is covered by
``packages/emergency/tests/test_migrations.py::test_emergency_svc_can_only_read``.
"""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from citypulse_common.settings import BaseServiceSettings
from citypulse_common.streams import Envelope
from emergency.adapters.archive_repository import SqlArchiveRepository
from emergency.adapters.realtime.codec import encode_point
from emergency.domain.alerts import Alert, AlertStatus, Branch, Priority, TrailPoint
from emergency.domain.events import ActorRole, build_event, received, status_changed
from emergency_harness import archive_worker, emergency_api, eventually, rows, truncate_emergency
from pg_harness import Postgres
from worker.emergency.archive import GROUP, STREAM, handle_archive
from worker.runtime import HandlerContext

pytestmark = pytest.mark.usefixtures("migrations")

PHONE = "+201000000003"
DLQ = f"{STREAM}.dlq"


@pytest.fixture
async def archive(engines: dict[str, AsyncEngine]) -> AsyncIterator[AsyncEngine]:
    """The ``emergency_archive`` pool, on empty archive tables (emptied again afterwards)."""
    await truncate_emergency(engines["admin"])
    yield engines["emergency_archive"]
    await truncate_emergency(engines["admin"])


async def pending(redis: Redis) -> int:
    try:
        info: Any = await redis.xpending(STREAM, GROUP)
    except Exception:
        return 0
    return int(info["pending"])


# ---------------------------------------------------------------- (a) a full alert through the API
async def test_a_full_alert_is_archived(
    settings: BaseServiceSettings, redis: Redis, archive: AsyncEngine
) -> None:
    async with emergency_api(settings) as api:
        api.user("sara", "CITIZEN", PHONE)
        api.user("dina", "DISPATCHER", "+201000000021")
        alert_id = await api.sos("sara")
        # tracking (P4-02) appends points; here straight to the trail, as the track store does
        for seq in range(1, 6):
            point = TrailPoint(
                seq,
                30.0444 + seq / 10_000,
                31.2357,
                5.0,
                datetime.now(UTC) + timedelta(seconds=seq),
            )
            await redis.rpush(f"emergency:trail:{alert_id}", encode_point(point))
        ack = await api.act("dina", alert_id, "acknowledge", {"branch": "AMBULANCE"})
        assert ack.status_code == 200, ack.text
        for action in ("dispatch", "on-scene"):
            assert (await api.act("dina", alert_id, action)).status_code == 200
        closed = await api.act("dina", alert_id, "close", {"note": f"Patient phone {PHONE}"})
        assert closed.status_code == 200, closed.text

    async with archive_worker(archive, redis):

        async def done() -> bool:
            found = await rows(
                archive,
                "SELECT 1 FROM emergency.emergency_tracks WHERE emergency_id = :id",
                id=UUID(alert_id),
            )
            return bool(found) and await pending(redis) == 0

        await eventually(done)

    (parent,) = await rows(
        archive,
        "SELECT status, branch, reporter_phone, last_event_seq, created_at, acknowledged_at, "
        "dispatched_at, on_scene_at, closed_at, handled_by, ST_Y(initial_location::geometry) "
        "FROM emergency.emergencies WHERE id = :id",
        id=UUID(alert_id),
    )
    assert parent.status == "CLOSED"
    assert parent.branch == "AMBULANCE"
    assert parent.reporter_phone == PHONE  # kept until the 90-day purge (D4-7)
    assert parent.last_event_seq == 6  # RECEIVED 1, ack 2, dispatch 3, on-scene 4, close 5+6
    assert None not in (
        parent.created_at,
        parent.acknowledged_at,
        parent.dispatched_at,
        parent.on_scene_at,
        parent.closed_at,
    )
    assert parent.handled_by == UUID(api.users["dina"].sub)
    assert parent[-1] == pytest.approx(30.0444)

    history = await rows(
        archive,
        "SELECT from_status, to_status FROM emergency.emergency_status_history "
        "WHERE emergency_id = :id ORDER BY changed_at, id",
        id=UUID(alert_id),
    )
    assert [(h.from_status, h.to_status) for h in history] == [
        (None, "RECEIVED"),
        ("RECEIVED", "ACKNOWLEDGED"),
        ("ACKNOWLEDGED", "DISPATCHED"),
        ("DISPATCHED", "ON_SCENE"),
        ("ON_SCENE", "CLOSED"),
    ]
    audit = await rows(
        archive,
        "SELECT action, actor_id, details FROM emergency.audit_log WHERE target_id = :id "
        "ORDER BY created_at, id",
        id=alert_id,
    )
    assert [a.action for a in audit] == [
        "EMERGENCY_ACKNOWLEDGE",
        "EMERGENCY_DISPATCH",
        "EMERGENCY_ON_SCENE",
        "EMERGENCY_CLOSE",
    ]
    assert {a.actor_id for a in audit} == {UUID(api.users["dina"].sub)}
    assert PHONE not in json.dumps([a.details for a in audit])  # never the note
    (track,) = await rows(
        archive,
        "SELECT point_count, ST_NPoints(trail::geometry) AS n, started_at, ended_at "
        "FROM emergency.emergency_tracks WHERE emergency_id = :id",
        id=UUID(alert_id),
    )
    assert track.point_count == track.n == 6  # intake point (seq 0) + 5
    assert track.started_at < track.ended_at
    assert await redis.exists(f"emergency:trail:{alert_id}") == 0

    # ------------------------------------------------------------ (c) redelivery changes nothing
    counts_before = await table_counts(archive, alert_id)
    entries: Any = await redis.xrange(STREAM, "-", "+")
    mine = [(eid, f) for eid, f in entries if alert_id in f["data"]]
    assert len(mine) == 6
    ctx = HandlerContext(archive, redis, logging.getLogger("test"), "")
    for entry_id, fields in mine:
        await handle_archive(
            Envelope.from_fields(fields),
            HandlerContext(ctx.engine, ctx.redis, ctx.logger, entry_id),
        )
    assert await table_counts(archive, alert_id) == counts_before


async def table_counts(engine: AsyncEngine, alert_id: str) -> dict[str, Any]:
    eid = UUID(alert_id)
    out: dict[str, Any] = {}
    for table, column in (
        ("emergency_status_history", "emergency_id"),
        ("emergency_tracks", "emergency_id"),
        ("emergency_calls", "emergency_id"),
    ):
        ((n,),) = await rows(
            engine,
            f"SELECT count(*) FROM emergency.{table} WHERE {column} = :id",  # noqa: S608 - fixed names
            id=eid,
        )
        out[table] = n
    ((n,),) = await rows(
        engine, "SELECT count(*) FROM emergency.audit_log WHERE target_id = :id", id=alert_id
    )
    out["audit_log"] = n
    (parent,) = await rows(
        engine,
        "SELECT status, last_event_seq, closed_at FROM emergency.emergencies WHERE id = :id",
        id=eid,
    )
    out["parent"] = tuple(parent)
    return out


# ---------------------------------------------------------------- (b) out of order
def alert(**overrides: Any) -> Alert:
    values: dict[str, Any] = {
        "id": str(uuid4()),
        "reporter_id": str(uuid4()),
        "reporter_phone": PHONE,
        "reporter_kyc_status": "UNVERIFIED",
        "branch": Branch.FIRE,
        "sub_type": "GAS_LEAK",
        "priority": Priority.P1,
        "status": AlertStatus.RECEIVED,
        "lat": 30.05,
        "lng": 31.24,
        "accuracy_m": 10.0,
        "created_at": datetime.now(UTC) - timedelta(minutes=2),
    }
    values.update(overrides)
    return Alert(**values)


async def xadd(redis: Redis, event: Any, snapshot: Alert, seq: int) -> str:
    envelope = build_event(event.type, snapshot, seq, event.detail)
    entry_id: str = await redis.xadd(STREAM, envelope.to_fields())  # type: ignore[arg-type]
    return entry_id


async def test_out_of_order_events_keep_the_newest_snapshot(
    redis: Redis, archive: AsyncEngine
) -> None:
    dina = str(uuid4())
    first = alert()
    now = datetime.now(UTC)
    third = first.with_fields(
        {
            "status": AlertStatus.DISPATCHED,
            "branch": Branch.FIRE,
            "handled_by": dina,
            "acknowledged_at": now - timedelta(seconds=30),
            "dispatched_at": now,
            "seq": 3,
        }
    )
    eid = UUID(first.id)
    async with archive_worker(archive, redis):
        await xadd(
            redis,
            status_changed(
                AlertStatus.ACKNOWLEDGED, AlertStatus.DISPATCHED, dina, ActorRole.DISPATCHER
            ),
            third,
            3,
        )

        async def parent_exists() -> bool:
            return bool(
                await rows(archive, "SELECT 1 FROM emergency.emergencies WHERE id = :id", id=eid)
            )

        await eventually(parent_exists)
        await xadd(redis, received(first), first, 1)

        async def two_history_rows() -> bool:
            found = await rows(
                archive,
                "SELECT count(*) FROM emergency.emergency_status_history WHERE emergency_id = :id",
                id=eid,
            )
            return found[0][0] == 2 and await pending(redis) == 0

        await eventually(two_history_rows)

    (parent,) = await rows(
        archive,
        "SELECT status, last_event_seq, dispatched_at, handled_by "
        "FROM emergency.emergencies WHERE id = :id",
        id=eid,
    )
    assert parent.status == "DISPATCHED"
    assert parent.last_event_seq == 3
    assert parent.dispatched_at is not None
    assert parent.handled_by == UUID(dina)


# ---------------------------------------------------------------- (e) 90-day phone purge
async def test_purge_clears_only_old_closed_phones(
    migrations: Postgres, archive: AsyncEngine
) -> None:
    now = datetime.now(UTC)
    cases = {
        "old_closed": now - timedelta(days=91),
        "recent_closed": now - timedelta(days=10),
        "open": None,
    }
    ids = {name: uuid4() for name in cases}
    async with archive.begin() as conn:
        for name, closed_at in cases.items():
            await conn.execute(
                text(
                    "INSERT INTO emergency.emergencies (id, reporter_id, reporter_phone, "
                    "reporter_kyc_status, branch, priority, status, initial_location, "
                    "last_event_seq, created_at, closed_at) VALUES (:id, :rid, :phone, "
                    "'VERIFIED', 'POLICE', 'P2', CAST(:status AS emergency.emergency_status), "
                    "ST_SetSRID(ST_MakePoint(31.2, 30.0), 4326)::geography, 1, :created, :closed)"
                ),
                {
                    "id": ids[name],
                    "rid": uuid4(),
                    "phone": PHONE,
                    "status": "CLOSED" if closed_at else "RECEIVED",
                    "created": (closed_at or now) - timedelta(hours=1),
                    "closed": closed_at,
                },
            )
    purged = await SqlArchiveRepository(archive).purge_phones()
    assert purged >= 1
    phones = {
        name: (
            await rows(
                archive,
                "SELECT reporter_phone FROM emergency.emergencies WHERE id = :id",
                id=ids[name],
            )
        )[0][0]
        for name in cases
    }
    assert phones == {"old_closed": None, "recent_closed": PHONE, "open": PHONE}
    assert await SqlArchiveRepository(archive).purge_phones() == 0  # idempotent


# ---------------------------------------------------------------- (f) dead letters, scrubbed
async def test_malformed_events_are_dead_lettered_without_the_phone(
    redis: Redis, archive: AsyncEngine, caplog: Any
) -> None:
    good = build_event(received(alert()).type, alert(), 1, received(alert()).detail)
    no_seq = {**good.data}
    no_seq.pop("seq")
    malformed = Envelope(type="ALERT_RECEIVED", producer="emergency", data=no_seq).to_fields()
    not_json = {**malformed, "data": '{"snapshot": {"reporter_phone": "' + PHONE + '"'}
    await redis.xadd(STREAM, malformed)  # type: ignore[arg-type]
    await redis.xadd(STREAM, not_json)  # type: ignore[arg-type]
    with caplog.at_level(logging.INFO):
        async with archive_worker(archive, redis):

            async def both_dead() -> bool:
                return int(await redis.xlen(DLQ)) == 2 and await pending(redis) == 0

            await eventually(both_dead)
    dead: Any = await redis.xrange(DLQ, "-", "+")
    for _, fields in dead:
        assert PHONE not in json.dumps(fields)
        assert "+20" not in json.dumps(fields)
    assert PHONE not in caplog.text
    assert "emergency archive dead-lettered" in caplog.text  # the parsable one reached on_dead
