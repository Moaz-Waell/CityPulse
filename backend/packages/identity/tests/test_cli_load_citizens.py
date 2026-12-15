"""``python -m identity.cli load-citizens``: the QA 5.1 load users, local stacks only (P7-01 R1)."""

from __future__ import annotations

import io
from typing import Any

import pytest
from alembic import command
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from identity import cli
from identity.adapters.password_hasher import Argon2PasswordHasher
from identity.config import Settings

PASSWORD = "Load-test-2026"
FAST = {"argon2_time_cost": 1, "argon2_memory_cost_kib": 1024, "argon2_parallelism": 1}


def settings(**values: Any) -> Settings:
    return Settings(**{**FAST, "seed_user_password": PASSWORD, **values})


@pytest.fixture(scope="module")
def identity_url(postgres: Any) -> str:
    db = postgres.package("identity")
    db.alembic(command.upgrade, "head")
    url: str = db.url("identity_svc")
    return url


async def _rows(url: str) -> list[Any]:
    engine = create_async_engine(url)
    try:
        async with engine.connect() as conn:
            result = await conn.execute(
                text(
                    "SELECT id::text, phone_number, full_name, role::text, kyc_status::text, "
                    "is_active, password_hash FROM users "
                    "WHERE id::text LIKE '7c1a0000-0000-4000-9000-%' ORDER BY id"
                )
            )
            return list(result.all())
    finally:
        await engine.dispose()


async def test_upsert_twice_keeps_the_same_rows(identity_url: str) -> None:
    outputs = []
    for _ in range(2):
        out = io.StringIO()
        assert await cli.load_citizens(3, 1, settings(), database_url=identity_url, out=out) == 3
        outputs.append(out.getvalue())
    rows = await _rows(identity_url)
    assert [tuple(r)[:6] for r in rows] == [
        (
            f"7c1a0000-0000-4000-9000-00000000000{n}",
            f"+20109000000{n}",
            f"Load Citizen 00{n}",
            "CITIZEN",
            "UNVERIFIED",
            True,
        )
        for n in (1, 2, 3)
    ]
    hasher = Argon2PasswordHasher(time_cost=1, memory_cost_kib=1024, parallelism=1)
    assert await hasher.verify(rows[0].password_hash, PASSWORD)
    for printed in outputs:
        assert "3 citizens" in printed
        assert "+20" not in printed
        assert "10900" not in printed
        assert PASSWORD not in printed


async def test_start_adds_the_next_ones(identity_url: str) -> None:
    await cli.load_citizens(3, 1, settings(), database_url=identity_url, out=io.StringIO())
    await cli.load_citizens(2, 4, settings(), database_url=identity_url, out=io.StringIO())
    assert [r.full_name[-3:] for r in await _rows(identity_url)] == [
        "001",
        "002",
        "003",
        "004",
        "005",
    ]


@pytest.mark.parametrize("app_env", ["demo", "production"])
def test_refused_outside_local_and_test(app_env: str, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["load-citizens", "--count", "2"], settings(app_env=app_env)) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.count("\n") == 1
    assert f"APP_ENV={app_env}" in captured.err


@pytest.mark.parametrize(("count", "start"), [(0, 1), (1, 0), (2, 99_999)])
async def test_range_is_checked(count: int, start: int) -> None:
    with pytest.raises(cli.CliError, match="99999"):
        await cli.load_citizens(count, start, settings())
