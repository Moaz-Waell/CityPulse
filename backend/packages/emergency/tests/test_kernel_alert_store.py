"""``RedisAlertStore`` / ``RedisDispatchBus`` against a real ``redis:8.10`` (task R2, R3, R11)."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
import redis.asyncio.client as client_module
from redis.asyncio import Redis

from citypulse_common.streams import Envelope
from emergency.adapters.realtime import keys
from emergency.adapters.realtime.alert_store import (
    GEO_MAX_LAT,
    MUTATE_RETRIES,
    RedisAlertStore,
    RedisDispatchBus,
)
from emergency.adapters.realtime.redis_client import RealtimeRedis
from emergency.domain import dispatch, events
from emergency.domain.alerts import Alert, AlertStatus, Branch, CallStatus
from emergency.domain.emergency_state_machine import Action, ActionInput, NotHandler, apply
from emergency.domain.events import ActorRole
from emergency.domain.ports import AlertNotFound, Change, CreateOutcome, StoreBusy

NOW = datetime(2026, 12, 7, 10, 0, 0, tzinfo=UTC)  # = conftest.NOW (new_alert default)
PHONE = "+201000000001"  # = conftest.PHONE

Factory = Callable[..., Alert]
DISPATCHER = "5c2e0000-0000-4000-8000-000000000001"


async def archive(redis: Redis) -> list[Envelope]:
    entries: Any = await redis.xrange("emergency.archive", "-", "+")
    return [Envelope.from_fields(fields) for _, fields in entries]


def second_client(redis: Redis) -> Redis:
    """Another connection to the same server (a concurrent writer)."""
    kwargs = redis.connection_pool.connection_kwargs
    return Redis(host=kwargs["host"], port=kwargs["port"], decode_responses=True)


def names(commands: list[tuple[Any, ...]]) -> list[str]:
    return [str(c[0]).upper() for c in commands]


# ------------------------------------------------------------------ create (§19.4)
async def test_create_new_writes_everything_in_one_multi(
    store: RedisAlertStore, redis: Redis, new_alert: Factory, multis: list[Any]
) -> None:
    alert = new_alert(seq=7)  # the store always starts at seq 1
    result = await store.create(alert, "key-1", "hash-1")

    assert result.outcome is CreateOutcome.NEW
    assert result.emergency_id == alert.id
    assert result.alert is not None
    assert result.alert.seq == 1

    # exactly one MULTI, holding every §19.4 step-4 write (D7-1)
    assert len(multis) == 1
    (multi,) = multis
    assert names(multi) == ["SET", "SET", "HSET", "SET", "RPUSH", "GEOADD", "XADD", "PUBLISH"]
    pos_set = multi[3]
    assert pos_set[1] == keys.pos_key(alert.id)
    assert [str(a).upper() for a in pos_set[3:]] == ["EX", "15"]
    trail_point = json.loads(multi[4][2])
    assert multi[4][1] == keys.trail_key(alert.id)
    assert trail_point == {
        "seq": 0,
        "lat": 30.0444,
        "lng": 31.2357,
        "acc": 8.0,
        "ts": "2026-12-07T10:00:00Z",
    }

    # resulting state
    assert 0 < await redis.ttl(keys.pos_key(alert.id)) <= 15
    assert await redis.lrange(keys.trail_key(alert.id), 0, -1) == [multi[4][2]]
    assert await redis.get(keys.active_key(alert.reporter_id)) == alert.id
    idem: Any = await redis.get(keys.idem_key(alert.reporter_id, "key-1"))
    assert json.loads(idem) == {"emergency_id": alert.id, "body_hash": "hash-1"}
    assert 86_000 < await redis.ttl(keys.idem_key(alert.reporter_id, "key-1")) <= 86_400
    assert await redis.zrange(keys.LIVE, 0, -1) == [alert.id]
    hash_: Any = await redis.hgetall(keys.alert_key(alert.id))
    assert list(hash_) == list(Alert.FIELDS)  # every §19.3 field, in order
    assert hash_["seq"] == "1"
    assert hash_["reporter_phone"] == PHONE
    assert hash_["status"] == "RECEIVED"
    assert await redis.ttl(keys.alert_key(alert.id)) == -1  # no TTL while active

    (event,) = await archive(redis)
    assert event.type == "ALERT_RECEIVED"
    assert event.producer == "emergency"
    assert event.data["seq"] == 1
    assert event.data["snapshot"]["reporter_phone"] == PHONE
    assert event.data["detail"] == {
        "to_status": "RECEIVED",
        "actor_id": alert.reporter_id,
        "actor_role": "CITIZEN",
    }


async def test_create_publishes_alert_new(
    store: RedisAlertStore, redis: Redis, new_alert: Factory
) -> None:
    pubsub = redis.pubsub()
    await pubsub.subscribe(keys.DISPATCH_CHANNEL)
    await pubsub.get_message(timeout=1)  # subscribe confirmation
    alert = new_alert()
    await store.create(alert, "k", "h")
    message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=2)
    await pubsub.aclose()
    assert message is not None
    parsed = dispatch.DispatchMessage.from_json(message["data"])
    assert parsed.console is not None
    assert parsed.console["type"] == "alert.new"
    assert PHONE not in message["data"]
    assert alert.reporter_id not in message["data"]


async def test_create_replay_same_key_same_body(
    store: RedisAlertStore, new_alert: Factory, multis: list[Any]
) -> None:
    alert = new_alert()
    await store.create(alert, "key-1", "hash-1")
    again = await store.create(new_alert(reporter_id=alert.reporter_id), "key-1", "hash-1")
    assert again.outcome is CreateOutcome.REPLAY
    assert again.emergency_id == alert.id
    assert again.alert is not None
    assert again.alert.id == alert.id
    assert len(multis) == 1  # nothing written the second time


async def test_create_key_reused_with_other_body(
    store: RedisAlertStore, new_alert: Factory, multis: list[Any]
) -> None:
    alert = new_alert()
    await store.create(alert, "key-1", "hash-1")
    other = await store.create(new_alert(reporter_id=alert.reporter_id), "key-1", "hash-2")
    assert other.outcome is CreateOutcome.KEY_REUSED
    assert other.emergency_id is None
    assert other.alert is None
    assert len(multis) == 1


async def test_create_active_exists_under_another_key(
    store: RedisAlertStore, new_alert: Factory, multis: list[Any]
) -> None:
    alert = new_alert()
    await store.create(alert, "key-1", "hash-1")
    second = await store.create(new_alert(reporter_id=alert.reporter_id), "key-2", "hash-2")
    assert second.outcome is CreateOutcome.ACTIVE_EXISTS
    assert second.emergency_id == alert.id
    assert second.alert is not None
    assert second.alert.id == alert.id
    assert len(multis) == 1


async def test_create_after_final_alert_is_new(store: RedisAlertStore, new_alert: Factory) -> None:
    alert = new_alert()
    await store.create(alert, "key-1", "hash-1")
    await store.mutate(alert.id, cancel_by_reporter)
    fresh = new_alert(reporter_id=alert.reporter_id)
    result = await store.create(fresh, "key-2", "hash-2")
    assert result.outcome is CreateOutcome.NEW
    assert result.emergency_id == fresh.id


async def test_create_retries_once_on_watch_conflict(
    store: RedisAlertStore, redis: Redis, new_alert: Factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    alert = new_alert()
    calls = 0
    original = RedisAlertStore._existing

    async def racing(self: RedisAlertStore, pipe: Any, idem: str, active: str, h: str) -> Any:
        nonlocal calls
        calls += 1
        if calls == 1:  # another request touches a WATCHed key before EXEC
            await redis.set(active, "someone-else-final")
        return await original(self, pipe, idem, active, h)

    monkeypatch.setattr(RedisAlertStore, "_existing", racing)
    result = await store.create(alert, "key-1", "hash-1")
    assert calls == 2
    assert result.outcome is CreateOutcome.NEW


async def test_create_store_busy_after_two_conflicts(
    store: RedisAlertStore, redis: Redis, new_alert: Factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = RedisAlertStore._existing

    async def always_racing(self: RedisAlertStore, pipe: Any, idem: str, a: str, h: str) -> Any:
        await redis.set(a, "x")
        await redis.delete(a)
        return await original(self, pipe, idem, a, h)

    monkeypatch.setattr(RedisAlertStore, "_existing", always_racing)
    with pytest.raises(StoreBusy):
        await store.create(new_alert(), "key-1", "hash-1")


async def test_create_clamps_geo_latitude_only(
    store: RedisAlertStore, redis: Redis, new_alert: Factory
) -> None:
    alert = new_alert(lat=89.5)  # an SOS is never refused (§19.4); GEO only takes ±85.05°
    result = await store.create(alert, "k", "h")
    assert result.outcome is CreateOutcome.NEW
    (pos,) = await redis.geopos(keys.LIVE, alert.id)
    assert pos is not None
    assert abs(pos[1] - GEO_MAX_LAT) < 1e-4
    assert (await redis.hget(keys.alert_key(alert.id), "lat")) == "89.5"


# ------------------------------------------------------------------ mutate (§19.5)
def acknowledge(alert: Alert) -> Change:
    return apply(
        alert,
        Action.ACKNOWLEDGE,
        DISPATCHER,
        ActorRole.DISPATCHER,
        ActionInput(branch=Branch.AMBULANCE, sub_type="HEART_BREATHING"),
        NOW + timedelta(seconds=5),
    )


def cancel_by_reporter(alert: Alert) -> Change:
    return apply(
        alert,
        Action.CANCEL,
        alert.reporter_id,
        ActorRole.CITIZEN,
        ActionInput(),
        NOW + timedelta(seconds=9),
    )


async def test_mutate_missing_hash_raises_alert_not_found(store: RedisAlertStore) -> None:
    called = False

    def fn(alert: Alert) -> Change:
        nonlocal called
        called = True
        return Change()

    with pytest.raises(AlertNotFound) as info:
        await store.mutate("0b6e0000-0000-4000-8000-00000000dead", fn)
    assert info.value.code == "EMERGENCY_NOT_FOUND"
    assert info.value.status == 404
    assert not called


async def test_mutate_consecutive_seqs_and_one_publish_per_message(
    store: RedisAlertStore, redis: Redis, new_alert: Factory, multis: list[Any]
) -> None:
    alert = new_alert()
    await store.create(alert, "k", "h")
    messages = (
        dispatch.signal_back(alert.id),
        dispatch.signal_lost(alert.id, NOW),
        dispatch.signal_back(alert.id),
    )
    three = (
        events.audio_attached("sos/x/audio.m4a"),
        events.status_changed(AlertStatus.RECEIVED, AlertStatus.RECEIVED, None, ActorRole.SYSTEM),
        events.audio_attached("sos/y/audio.m4a"),
    )
    written = await store.mutate(
        alert.id,
        lambda a: Change(fields={"audio_key": "sos/y/audio.m4a"}, events=three, messages=messages),
    )
    assert written.seq == 4
    assert written.audio_key == "sos/y/audio.m4a"

    multi = multis[-1]
    assert names(multi) == ["HSET", "XADD", "XADD", "XADD", "PUBLISH", "PUBLISH", "PUBLISH"]
    published = [json.loads(c[2]) for c in multi if str(c[0]).upper() == "PUBLISH"]
    assert published == [m.to_dict() for m in messages]

    stream = await archive(redis)
    assert [e.data["seq"] for e in stream] == [1, 2, 3, 4]
    assert [e.type for e in stream[1:]] == ["AUDIO_ATTACHED", "STATUS_CHANGED", "AUDIO_ATTACHED"]
    # every event of one change carries the post-change snapshot
    assert {e.data["snapshot"]["audio_key"] for e in stream[1:]} == {"sos/y/audio.m4a"}
    assert await redis.hget(keys.alert_key(alert.id), "seq") == "4"


async def test_mutate_returns_written_alert_and_state_machine_frames_carry_its_seq(
    store: RedisAlertStore, redis: Redis, new_alert: Factory, multis: list[Any]
) -> None:
    alert = new_alert()
    await store.create(alert, "k", "h")
    written = await store.mutate(alert.id, acknowledge)
    assert written.status is AlertStatus.ACKNOWLEDGED
    assert written.handled_by == DISPATCHER
    assert written.seq == 2
    stored = await store.get(alert.id)
    assert stored == written
    (published,) = [json.loads(c[2]) for c in multis[-1] if str(c[0]).upper() == "PUBLISH"]
    assert published["console"]["type"] == "alert.updated"
    assert published["console"]["seq"] == 2
    # the reclassification reaches the consoles (sub_type on alert.updated)
    assert published["console"]["branch"] == "AMBULANCE"
    assert published["console"]["sub_type"] == "HEART_BREATHING"
    assert published["citizen"] == {
        "type": "status",
        "status": "ACKNOWLEDGED",
        "at": "2026-12-07T10:00:05Z",
    }
    assert published["close_citizen"] is None


async def test_mutate_empty_change_writes_nothing(
    store: RedisAlertStore, new_alert: Factory, multis: list[Any]
) -> None:
    alert = new_alert()
    await store.create(alert, "k", "h")
    unchanged = await store.mutate(alert.id, lambda a: Change())
    assert unchanged.seq == 1
    assert len(multis) == 1  # only the create


async def test_mutate_domain_error_propagates_and_writes_nothing(
    store: RedisAlertStore, new_alert: Factory, multis: list[Any]
) -> None:
    alert = new_alert()
    await store.create(alert, "k", "h")
    await store.mutate(alert.id, acknowledge)

    def other_dispatches(a: Alert) -> Change:
        return apply(a, Action.DISPATCH, "someone-else", ActorRole.DISPATCHER, ActionInput(), NOW)

    with pytest.raises(NotHandler):
        await store.mutate(alert.id, other_dispatches)
    assert len(multis) == 2


async def test_mutate_retries_after_concurrent_write(
    store: RedisAlertStore, redis: Redis, new_alert: Factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    alert = new_alert()
    await store.create(alert, "k", "h")
    other = second_client(redis)
    original_execute = client_module.Pipeline.execute
    executes = 0

    async def execute(self: Any, raise_on_error: bool = True) -> Any:
        nonlocal executes
        executes += 1
        if executes == 1:  # another writer changes the WATCHed hash between read and EXEC
            await other.hset(keys.alert_key(alert.id), "audio_key", "theirs")
        return await original_execute(self, raise_on_error)

    monkeypatch.setattr(client_module.Pipeline, "execute", execute)
    seen: list[str | None] = []

    def fn(current: Alert) -> Change:
        seen.append(current.audio_key)
        return Change(fields={"handled_by": DISPATCHER})

    try:
        written = await store.mutate(alert.id, fn)
    finally:
        await other.aclose()

    assert seen == [None, "theirs"]  # fn re-run on the fresh hash after the WatchError
    assert executes == 2
    assert written.audio_key == "theirs"
    assert written.handled_by == DISPATCHER
    assert await redis.hget(keys.alert_key(alert.id), "handled_by") == DISPATCHER


async def test_mutate_store_busy_after_every_retry(
    store: RedisAlertStore, redis: Redis, new_alert: Factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    alert = new_alert()
    await store.create(alert, "k", "h")
    other = second_client(redis)
    original_execute = client_module.Pipeline.execute
    executes = 0

    async def always_conflict(self: Any, raise_on_error: bool = True) -> Any:
        nonlocal executes
        executes += 1
        await other.hincrby(keys.alert_key(alert.id), "noise", 1)
        return await original_execute(self, raise_on_error)

    monkeypatch.setattr(client_module.Pipeline, "execute", always_conflict)
    calls = 0

    def fn(current: Alert) -> Change:
        nonlocal calls
        calls += 1
        return Change(fields={"handled_by": DISPATCHER})

    try:
        with pytest.raises(StoreBusy) as info:
            await store.mutate(alert.id, fn)
    finally:
        await other.aclose()
    # §19.5 "retry up to 5 times": 1 attempt + 5 retries, every one a WatchError
    assert calls == executes == 1 + MUTATE_RETRIES == 6
    assert info.value.code == "SERVICE_UNAVAILABLE"
    assert info.value.status == 503
    assert await redis.hget(keys.alert_key(alert.id), "handled_by") == ""


# ------------------------------------------------------------------ final state housekeeping
async def test_final_state_housekeeping(
    store: RedisAlertStore, redis: Redis, new_alert: Factory, multis: list[Any]
) -> None:
    alert = new_alert()
    await store.create(alert, "k", "h")
    await redis.rpush(keys.trail_key(alert.id), '{"seq":1}')

    written = await store.mutate(alert.id, cancel_by_reporter)
    assert written.status is AlertStatus.CANCELLED
    assert written.is_final

    multi = multis[-1]
    assert names(multi) == [
        "HSET",
        "XADD",
        "XADD",
        "PUBLISH",
        "ZREM",
        "DEL",
        "DEL",
        "EXPIRE",
        "EXPIRE",
    ]
    assert await redis.zrange(keys.LIVE, 0, -1) == []
    assert await redis.zscore(keys.LIVE, alert.id) is None
    assert await redis.exists(keys.pos_key(alert.id)) == 0
    assert await redis.exists(keys.active_key(alert.reporter_id)) == 0
    assert 86_390 <= await redis.ttl(keys.alert_key(alert.id)) <= 86_400
    assert 604_790 <= await redis.ttl(keys.trail_key(alert.id)) <= 604_800
    assert await store.get_active_for(alert.reporter_id) is None
    assert await store.active_ids() == []

    stream = await archive(redis)
    assert [(e.type, e.data["seq"]) for e in stream] == [
        ("ALERT_RECEIVED", 1),
        ("STATUS_CHANGED", 2),
        ("ALERT_CLOSED", 3),
    ]
    assert stream[-1].data["detail"] == {"final_status": "CANCELLED"}


async def test_final_keeps_an_active_key_that_points_elsewhere(
    store: RedisAlertStore, redis: Redis, new_alert: Factory
) -> None:
    alert = new_alert()
    await store.create(alert, "k", "h")
    await redis.set(keys.active_key(alert.reporter_id), "another-alert")
    await store.mutate(alert.id, cancel_by_reporter)
    assert await redis.get(keys.active_key(alert.reporter_id)) == "another-alert"


async def test_final_with_active_call_ends_it_before_closing(
    store: RedisAlertStore, redis: Redis, new_alert: Factory, multis: list[Any]
) -> None:
    alert = new_alert()
    await store.create(alert, "k", "h")
    await store.mutate(alert.id, acknowledge)
    await store.mutate(
        alert.id,
        lambda a: Change(
            fields={
                "call_id": "c-1",
                "call_status": CallStatus.RINGING,
                "call_dispatcher_id": DISPATCHER,
                "call_requested_at": NOW,
            }
        ),
    )

    def false_alarm(a: Alert) -> Change:
        return apply(
            a,
            Action.FALSE_ALARM,
            DISPATCHER,
            ActorRole.DISPATCHER,
            ActionInput(reason="prank"),
            NOW + timedelta(seconds=30),
        )

    written = await store.mutate(alert.id, false_alarm)
    assert written.call_status is CallStatus.NO_ANSWER

    stream = await archive(redis)
    assert [e.type for e in stream[-3:]] == ["STATUS_CHANGED", "CALL_STATUS", "ALERT_CLOSED"]
    assert [e.data["seq"] for e in stream[-3:]] == [3, 4, 5]
    published = [json.loads(c[2]) for c in multis[-1] if str(c[0]).upper() == "PUBLISH"]
    assert [(m["console"]["type"], m["citizen"] and m["citizen"]["type"]) for m in published] == [
        ("call.updated", "call.hangup"),
        ("call.hangup", None),
        ("alert.updated", "status"),
    ]
    assert published[1]["console_to"] == DISPATCHER
    assert [m["close_citizen"] for m in published] == [None, None, 4000]


# ------------------------------------------------------------------ reads + bus
async def test_reads(store: RedisAlertStore, redis: Redis, new_alert: Factory) -> None:
    first, second = new_alert(), new_alert()
    await store.create(first, "a", "h")
    await store.create(second, "b", "h")
    assert sorted(await store.active_ids()) == sorted([first.id, second.id])
    active = await store.get_active_for(first.reporter_id)
    assert active is not None
    assert active.id == first.id
    assert await store.get_active_for("nobody") is None
    assert await store.get("missing") is None
    point = await store.last_point(first.id)
    assert point is not None
    assert point.seq == 0
    assert point.ts == NOW
    await redis.rpush(
        keys.trail_key(first.id),
        json.dumps({"seq": 5, "lat": 30.1, "lng": 31.3, "acc": None, "ts": "2026-12-07T10:00:15Z"}),
    )
    latest = await store.last_point(first.id)
    assert latest is not None
    assert latest.seq == 5
    assert latest.acc is None
    assert await store.last_point("missing") is None


async def test_dispatch_bus_publishes_json(
    realtime: RealtimeRedis, redis: Redis, new_alert: Factory
) -> None:
    pubsub = redis.pubsub()
    await pubsub.subscribe(keys.DISPATCH_CHANNEL)
    await pubsub.get_message(timeout=1)
    message = dispatch.signal_back("a-1")
    await RedisDispatchBus(realtime).publish(message)
    got = await pubsub.get_message(ignore_subscribe_messages=True, timeout=2)
    await pubsub.aclose()
    assert got is not None
    assert dispatch.DispatchMessage.from_json(got["data"]) == message


async def test_replay_after_hash_expired_has_id_but_no_alert(
    store: RedisAlertStore, redis: Redis, new_alert: Factory
) -> None:
    alert = new_alert()
    await store.create(alert, "k", "h")
    await redis.delete(keys.alert_key(alert.id))
    result = await store.create(replace(alert, id="other"), "k", "h")
    assert result.outcome is CreateOutcome.REPLAY
    assert result.emergency_id == alert.id
    assert result.alert is None
