"""``seed-users`` and the public default password, through ``main`` (task P7-08 R1).

Every login on the demo stack must need a private password, so ``APP_ENV=demo`` with an empty or
the default ``SEED_USER_PASSWORD`` exits 2 before anything is written.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from identity import cli
from identity.adapters.password_hasher import Argon2PasswordHasher
from identity.config import DEFAULT_SEED_USER_PASSWORD, Settings

MANIFEST = Path(__file__).resolve().parents[4] / "infra" / "seed" / "seed_manifest.json"
MANAGER_ID = "7c1a0000-0000-4000-8000-000000000001"
PRIVATE = "Private-2027x"

Seed = Callable[..., int]


@pytest.fixture(scope="module")
def identity_url(postgres: Any) -> str:
    db = postgres.package("identity")
    db.alembic(command.upgrade, "head")
    url: str = db.url("identity_svc")
    return url


@pytest.fixture
def seed(identity_url: str, monkeypatch: pytest.MonkeyPatch) -> Seed:
    """``python -m identity.cli seed-users`` with the environment the compose job gets."""

    def run(app_env: str, password: str) -> int:
        monkeypatch.setenv("APP_ENV", app_env)
        monkeypatch.setenv("SEED_USER_PASSWORD", password)
        monkeypatch.setattr(Settings, "database_url", lambda _self: identity_url)
        fast = Settings(argon2_time_cost=1, argon2_memory_cost_kib=1024, argon2_parallelism=1)
        return cli.main(["seed-users", "--manifest", str(MANIFEST)], fast)

    return run


async def _manager_hash(url: str) -> str | None:
    engine = create_async_engine(url)
    try:
        async with engine.connect() as conn:
            sql = text("SELECT password_hash FROM users WHERE id = CAST(:i AS uuid)")
            value: str | None = (await conn.execute(sql, {"i": MANAGER_ID})).scalar()
            return value
    finally:
        await engine.dispose()


def _accepts(url: str, password: str) -> bool:
    async def check() -> bool:
        stored = await _manager_hash(url)
        assert stored is not None
        hasher = Argon2PasswordHasher(time_cost=1, memory_cost_kib=1024, parallelism=1)
        return await hasher.verify(stored, password)

    return asyncio.run(check())


@pytest.mark.parametrize("password", ["", DEFAULT_SEED_USER_PASSWORD], ids=["empty", "default"])
def test_demo_refuses_a_public_password(
    seed: Seed, password: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert seed("demo", password) == 2
    captured = capsys.readouterr()
    assert len(captured.err.strip().splitlines()) == 1
    assert "refusing the default SEED_USER_PASSWORD" in captured.err
    assert DEFAULT_SEED_USER_PASSWORD not in captured.err


def test_local_seeds_the_default_and_demo_replaces_it(seed: Seed, identity_url: str) -> None:
    """The same volume first as a local stack, then as the demo stack: the default stops working."""
    assert seed("local", DEFAULT_SEED_USER_PASSWORD) == 0
    assert _accepts(identity_url, DEFAULT_SEED_USER_PASSWORD)

    assert seed("demo", PRIVATE) == 0
    assert _accepts(identity_url, PRIVATE)
    assert not _accepts(identity_url, DEFAULT_SEED_USER_PASSWORD)
