"""P4-03 R9 (d): FR-13 call through the real Emergency app (call tick running) → archive consumer →
``emergency_calls``, with ``VOICE_PROVIDER=fake`` and ``webrtc`` (signalling via the port)."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine

from citypulse_common.settings import BaseServiceSettings
from emergency.domain.alerts import Alert, AlertStatus, Branch, CallStatus, Priority
from emergency.domain.events import build_event, call_requested, call_status, received
from emergency_harness import (
    EmergencyApi,
    archive_worker,
    emergency_api,
    eventually,
    rows,
    truncate_emergency,
)
from worker.emergency.archive import GROUP, STREAM

pytestmark = pytest.mark.usefixtures("migrations")

PHONE = "+201000000003"


@pytest.fixture
async def archive(engines: dict[str, AsyncEngine]) -> AsyncIterator[AsyncEngine]:
    """The ``emergency_archive`` pool, on empty archive tables (emptied again afterwards)."""
    await truncate_emergency(engines["admin"])
    yield engines["emergency_archive"]
    await truncate_emergency(engines["admin"])


async def drained(redis: Redis) -> bool:
    info: Any = await redis.xpending(STREAM, GROUP)
    return int(info["pending"]) == 0


async def call_row(archive: AsyncEngine, alert_id: str) -> Any:
    found = await rows(
        archive,
        "SELECT id, status, dispatcher_id, requested_at, answered_at, ended_at, duration_sec, "
        "twilio_call_sid, last_event_seq FROM emergency.emergency_calls WHERE emergency_id = :id",
        id=UUID(alert_id),
    )
    return found[0] if found else None


async def start_call(api: EmergencyApi, alert_id: str) -> Any:
    return await api.client.post(f"/api/emergency/{alert_id}/call", headers=api.headers("dina"))


def users(api: EmergencyApi) -> None:
    api.user("sara", "CITIZEN", PHONE)
    api.user("dina", "DISPATCHER", "+201000000021")


async def hash_status(redis: Redis, alert_id: str) -> str:
    value: Any = await redis.hget(f"emergency:alert:{alert_id}", "call_status")
    return str(value or "")


# ---------------------------------------------------------------- fake provider, end to end
async def test_fake_call_is_archived_with_its_duration(
    settings: BaseServiceSettings, redis: Redis, archive: AsyncEngine
) -> None:
    async with archive_worker(archive, redis), emergency_api(settings) as api:
        users(api)
        alert_id = await api.sos("sara")
        response = await start_call(api, alert_id)
        assert response.status_code == 202, response.text
        call_id = response.json()["call_id"]
        busy = await start_call(api, alert_id)
        assert busy.status_code == 409
        assert busy.json()["code"] == "CALL_IN_PROGRESS"

        async def completed() -> bool:
            row = await call_row(archive, alert_id)
            return row is not None and row.status == "COMPLETED" and await drained(redis)

        await eventually(completed, timeout_s=20)

    row = await call_row(archive, alert_id)
    assert row.id == UUID(call_id)
    assert row.dispatcher_id == UUID(api.users["dina"].sub)
    assert row.twilio_call_sid is None
    assert row.answered_at is not None
    assert row.ended_at is not None
    assert 4 <= row.duration_sec <= 6  # IN_PROGRESS +3 s → COMPLETED +8 s, 1 s tick jitter
    audit = await rows(
        archive,
        "SELECT action, details FROM emergency.audit_log WHERE target_id = :id",
        id=alert_id,
    )
    assert [(a.action, a.details["call_id"]) for a in audit] == [("EMERGENCY_CALL", call_id)]
    types: Any = await redis.xrange(STREAM, "-", "+")
    statuses = [
        json.loads(f["data"])["detail"]["call"]["status"]
        for _, f in types
        if f["type"] == "CALL_STATUS" and alert_id in f["data"]
    ]
    assert statuses == ["RINGING", "IN_PROGRESS", "COMPLETED"]


# ---------------------------------------------------------------- webrtc: reject and offline
async def test_webrtc_reject_and_citizen_offline(
    settings: BaseServiceSettings, redis: Redis, archive: AsyncEngine
) -> None:
    pubsub = redis.pubsub()
    await pubsub.subscribe("emergency:dispatch")
    async with (
        archive_worker(archive, redis),
        emergency_api(settings, voice_provider="webrtc") as api,
    ):
        users(api)
        alert_id = await api.sos("sara")
        signalling = api.app.state.call_signalling
        sara, dina = api.users["sara"].sub, api.users["dina"].sub

        first = (await start_call(api, alert_id)).json()
        await signalling.delivered(alert_id, first["call_id"])
        assert await hash_status(redis, alert_id) == "RINGING"
        # a stranger's frame is dropped, the reporter's reject ends the call
        await signalling.citizen_frame(
            alert_id, dina, {"type": "call.reject", "call_id": first["call_id"]}
        )
        assert await hash_status(redis, alert_id) == "RINGING"
        await signalling.citizen_frame(
            alert_id, sara, {"type": "call.reject", "call_id": first["call_id"]}
        )
        assert await hash_status(redis, alert_id) == "NO_ANSWER"

        second = (await start_call(api, alert_id)).json()  # nobody delivers call.incoming
        await asyncio.sleep(4)
        assert await hash_status(redis, alert_id) == "QUEUED"

        async def offline() -> bool:
            return await hash_status(redis, alert_id) == "FAILED"

        await eventually(offline, timeout_s=5)

        async def archived() -> bool:
            found = await rows(
                archive,
                "SELECT status FROM emergency.emergency_calls WHERE emergency_id = :id",
                id=UUID(alert_id),
            )
            return sorted(r.status for r in found) == ["FAILED", "NO_ANSWER"] and await drained(
                redis
            )

        await eventually(archived)

    published: list[dict[str, Any]] = []
    # the subscribe ack also yields None with ignore_subscribe_messages: stop on a quiet period
    quiet = 0
    while quiet < 3:
        message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=0.2)
        if message is None:
            quiet += 1
            continue
        quiet = 0
        published.append(json.loads(message["data"]))
    await pubsub.aclose()
    mine = [m for m in published if m["emergency_id"] == alert_id]
    incoming = [
        m["citizen"] for m in mine if m["citizen"] and m["citizen"]["type"] == "call.incoming"
    ]
    assert [i["call_id"] for i in incoming] == [first["call_id"], second["call_id"]]
    assert incoming[0]["ice_servers"] == [{"urls": "stun:stun.l.google.com:19302"}]
    relayed = [m for m in mine if m["console_to"] == dina]
    assert {"type": "call.reject", "id": alert_id, "call_id": first["call_id"]} in [
        m["console"] for m in relayed
    ]
    assert any(
        m["console"]
        == {
            "type": "call.hangup",
            "id": alert_id,
            "call_id": second["call_id"],
            "reason": "CITIZEN_OFFLINE",
        }
        for m in relayed
    )
    assert PHONE not in json.dumps(published)
    reasons = await rows(
        archive,
        "SELECT status FROM emergency.emergency_calls WHERE emergency_id = :id "
        "ORDER BY requested_at",
        id=UUID(alert_id),
    )
    assert [r.status for r in reasons] == ["NO_ANSWER", "FAILED"]


# ---------------------------------------------------------------- call events out of order
async def test_call_status_before_call_requested_keeps_the_newest(
    redis: Redis, archive: AsyncEngine
) -> None:
    now = datetime.now(UTC)
    base = Alert(
        id=str(uuid4()),
        reporter_id=str(uuid4()),
        reporter_phone=PHONE,
        reporter_kyc_status="VERIFIED",
        branch=Branch.POLICE,
        sub_type="ROBBERY_THEFT",
        priority=Priority.P2,
        status=AlertStatus.RECEIVED,
        lat=30.0,
        lng=31.2,
        accuracy_m=None,
        created_at=now - timedelta(minutes=1),
    )
    call = {
        "call_id": str(uuid4()),
        "call_dispatcher_id": str(uuid4()),
        "call_requested_at": now - timedelta(seconds=20),
    }
    queued = base.with_fields({**call, "call_status": CallStatus.QUEUED})
    done = base.with_fields(
        {
            **call,
            "call_status": CallStatus.COMPLETED,
            "call_answered_at": now - timedelta(seconds=15),
            "call_ended_at": now,
        }
    )
    for event, snapshot, seq in (
        (call_status(done), done, 5),
        (call_requested(queued), queued, 2),
        (received(base), base, 1),
    ):
        envelope = build_event(event.type, snapshot, seq, event.detail)
        await redis.xadd(STREAM, envelope.to_fields())  # type: ignore[arg-type]

    async with archive_worker(archive, redis, concurrency=1):

        async def settled() -> bool:
            return await call_row(archive, base.id) is not None and await drained(redis)

        await eventually(settled)
    row = await call_row(archive, base.id)
    assert (row.status, row.last_event_seq, row.duration_sec) == ("COMPLETED", 5, 15)
