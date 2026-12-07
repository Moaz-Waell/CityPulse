"""Lifespan wiring (task Part A ``main.py``): app state, background tasks, Redis down at start."""

from __future__ import annotations

import asyncio
import time
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from citypulse_common.auth import StaticKeySource
from emergency import main
from emergency.adapters.realtime.alert_store import RedisAlertStore, RedisDispatchBus
from emergency.adapters.realtime.redis_client import RealtimeRedis
from emergency.config import Settings
from emergency.domain.call_service import CallService, VoiceMode
from emergency.domain.ports import RealtimeUnavailable

UNREACHABLE = 1


def down_settings(tmp_path: Path) -> Settings:
    return Settings(redis_host="127.0.0.1", redis_port=UNREACHABLE, secrets_dir=tmp_path)


def test_background_task_list_holds_the_p4_02_tasks_once() -> None:
    # P4-02 appends the dispatch listener and the signal sweep; P4-03 appends its call timer.
    from emergency.api import console_ws

    assert main.dispatch_listener in main.BACKGROUND_TASKS
    assert console_ws.signal_sweep in main.BACKGROUND_TASKS
    assert len(set(main.BACKGROUND_TASKS)) == len(main.BACKGROUND_TASKS)  # each appended once


def test_background_task_list_holds_the_p4_03_call_timer_once() -> None:
    from emergency.api import call

    assert main.BACKGROUND_TASKS.count(call.call_deadlines) == 1


def test_invalid_ice_servers_stop_the_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from pydantic import ValidationError
    from pydantic_settings import SettingsError

    monkeypatch.setenv("WEBRTC_ICE_SERVERS", "not json")
    with pytest.raises((SettingsError, ValidationError, ValueError)):
        down_settings(tmp_path)
    monkeypatch.setenv("WEBRTC_ICE_SERVERS", '[{"url": "stun:x"}]')  # valid JSON, no "urls"
    with pytest.raises(ValueError, match="WEBRTC_ICE_SERVERS"):
        main.create_app(down_settings(tmp_path), keys=StaticKeySource([]))


async def test_starts_with_redis_down_and_wires_state(tmp_path: Path) -> None:
    app = main.create_app(down_settings(tmp_path), keys=StaticKeySource([]))
    started = time.monotonic()
    async with app.router.lifespan_context(app):
        assert time.monotonic() - started < 0.5  # no PING, no connection at startup
        assert isinstance(app.state.alert_store, RedisAlertStore)
        assert isinstance(app.state.dispatch_bus, RedisDispatchBus)
        assert isinstance(app.state.call_signalling, CallService)  # P4-03
        assert app.state.call_service is app.state.call_signalling
        assert app.state.call_service.mode is VoiceMode.FAKE  # VOICE_PROVIDER default
        assert isinstance(app.state.realtime, RealtimeRedis)
        assert app.state.settings.redis_port == UNREACHABLE
        with pytest.raises(RealtimeUnavailable):
            await app.state.alert_store.get_active_for("u-1")
        assert app.state.realtime.is_down


def test_health_is_served_while_redis_is_down(tmp_path: Path) -> None:
    app = main.create_app(down_settings(tmp_path), keys=StaticKeySource([]))
    with TestClient(app) as client:
        assert client.get("/healthz").status_code == 200


async def test_background_tasks_run_and_are_cancelled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    started = asyncio.Event()
    cancelled = asyncio.Event()

    async def ticker(app: FastAPI) -> None:
        assert isinstance(app.state.alert_store, RedisAlertStore)
        started.set()
        try:
            await asyncio.sleep(3600)
        except asyncio.CancelledError:
            cancelled.set()
            raise

    async def crashes(app: FastAPI) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr(main, "BACKGROUND_TASKS", [crashes, ticker])
    app = main.create_app(down_settings(tmp_path), keys=StaticKeySource([]))
    async with app.router.lifespan_context(app):
        await asyncio.wait_for(started.wait(), 1)
    assert cancelled.is_set()
