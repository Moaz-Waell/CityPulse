"""Registration: identity registers kyc.verify + notify.outbound, civic registers civic.intake
(P3-02), emergency nothing yet; duplicates are refused."""

from __future__ import annotations

import base64
import os
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest

from citypulse_common.settings import BaseServiceSettings
from citypulse_common.streams import Envelope
from worker.main import MODULES
from worker.runtime import Consumer, HandlerContext, Registry, Timer, WorkerRuntime


async def handle(envelope: Envelope, ctx: HandlerContext) -> None: ...


async def tick() -> None: ...


def registry(module: str = "civic") -> Registry:
    anything: Any = Mock()
    return Registry(module, engine=anything, redis=anything)


def test_emergency_registers_the_archive_consumer_and_purge_timer() -> None:
    reg = registry("emergency")
    MODULES["emergency"](reg, BaseServiceSettings(service_name="worker"))
    assert [(c.stream, c.group, c.concurrency) for c in reg.consumers] == [
        ("emergency.archive", "archive-workers", 4)
    ]
    assert [t.name for t in reg.timers] == ["emergency.purge_phone"]


def test_emergency_refuses_a_bad_archive_concurrency(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EMERGENCY_ARCHIVE_CONCURRENCY", "0")
    with pytest.raises(ValueError, match="EMERGENCY_ARCHIVE_CONCURRENCY"):
        MODULES["emergency"](registry("emergency"), BaseServiceSettings(service_name="worker"))


def worker_secrets(folder: Path) -> Path:
    """The secret files the identity module needs at start (vault keys + storage login)."""
    for name in ("aes_key", "hmac_key"):
        (folder / name).write_text(base64.b64encode(os.urandom(32)).decode())
    (folder / "minio_root_user").write_text("test-user")
    (folder / "minio_root_password").write_text("test-password-123")
    return folder


def test_identity_registers_kyc_and_notify_consumers(tmp_path: Path) -> None:
    reg = registry("identity")
    MODULES["identity"](
        reg, BaseServiceSettings(service_name="worker", secrets_dir=worker_secrets(tmp_path))
    )
    assert [(c.stream, c.group) for c in reg.consumers] == [
        ("kyc.verify", "kyc-workers"),
        ("notify.outbound", "notify-workers"),
    ]
    kyc, notify = reg.consumers
    assert (kyc.concurrency, kyc.batch) == (1, 1)  # native code: one at a time
    assert kyc.on_dead is not None
    assert notify.concurrency == 4
    assert notify.scrub is not None
    assert reg.timers == []


def test_civic_registers_intake_consumer(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CIVIC_INTAKE_CONCURRENCY", "6")
    reg = registry("civic")
    MODULES["civic"](
        reg, BaseServiceSettings(service_name="worker", secrets_dir=worker_secrets(tmp_path))
    )
    assert [(c.stream, c.group) for c in reg.consumers] == [("civic.intake", "civic-workers")]
    (intake,) = reg.consumers
    assert intake.concurrency == 6
    assert intake.on_dead is not None
    assert [(t.name, t.interval_s, t.run_on_start) for t in reg.timers] == [
        ("civic.auto_close", 300.0, True),
        ("civic.refresh_views", 300.0, True),
    ]


def test_civic_refuses_a_bad_concurrency(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CIVIC_INTAKE_CONCURRENCY", "0")
    with pytest.raises(ValueError, match="CIVIC_INTAKE_CONCURRENCY"):
        MODULES["civic"](
            registry("civic"),
            BaseServiceSettings(service_name="worker", secrets_dir=worker_secrets(tmp_path)),
        )


def test_identity_refuses_to_start_without_vault_keys(tmp_path: Path) -> None:
    (tmp_path / "minio_root_user").write_text("test-user")
    (tmp_path / "minio_root_password").write_text("test-password-123")
    with pytest.raises(RuntimeError, match="aes_key"):
        MODULES["identity"](
            registry("identity"), BaseServiceSettings(service_name="worker", secrets_dir=tmp_path)
        )


def test_runtime_collects_consumers_and_timers() -> None:
    reg = registry()
    reg.add_consumer(Consumer("civic.intake", "civic-workers", handle))
    reg.add_timer(Timer("refresh", 300, tick))
    runtime = WorkerRuntime(reg.redis, [reg], timers=[Timer("dlq-trim", 60, tick)])
    assert runtime.consumer_count == 1
    assert runtime.timer_names == ["dlq-trim", "refresh"]


def test_the_same_consumer_twice_is_refused() -> None:
    regs = [registry("civic"), registry("identity")]
    for reg in regs:
        reg.add_consumer(Consumer("civic.intake", "civic-workers", handle))
    with pytest.raises(ValueError, match=r"civic\.intake"):
        WorkerRuntime(regs[0].redis, regs)
