"""R5 (a): every owner's migrations reach head on one server built by the real init scripts."""

from __future__ import annotations

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from pg_harness import PACKAGES, Postgres, ini_path, no_docker

#: package -> (schema, one of its tables, logins that can read it)
OWNED = {
    "identity": ("public", "users", ["identity_svc"]),
    "civic": ("civic", "tickets", ["civic_svc"]),
    "emergency": ("emergency", "emergencies", ["emergency_svc", "emergency_archive"]),
}


@pytest.mark.parametrize("package", list(PACKAGES))
def test_migrations_reach_head(migrations: Postgres, package: str) -> None:
    ini = ini_path(package)
    assert ini.exists(), f"{package} has no migrations yet"
    schema, table, _logins = OWNED[package]
    db = migrations.package(package)
    heads = ScriptDirectory.from_config(Config(ini)).get_heads()
    # The version table sits in the owner's schema: citypulse_db holds two histories.
    assert db.run(f"SELECT version_num FROM {schema}.alembic_version") == [(h,) for h in heads]  # noqa: S608
    assert db.run(f"SELECT to_regclass('{schema}.{table}') IS NOT NULL") == [(True,)]


@pytest.mark.parametrize("package", list(PACKAGES))
async def test_runtime_logins_find_their_tables(
    migrations: Postgres, engines: dict[str, AsyncEngine], package: str
) -> None:
    _schema, table, logins = OWNED[package]
    for login in logins:
        async with engines[login].connect() as conn:  # unqualified: the search_path must find it
            assert await conn.scalar(text(f"SELECT count(*) FROM {table}")) == 0  # noqa: S608


async def test_alembic_can_run_inside_an_event_loop(migrations: Postgres) -> None:
    """env.py calls ``asyncio.run``; the harness moves it to a thread."""
    migrations.alembic("identity", command.upgrade, "head")
    assert migrations.run("SELECT 1", database="identity_db") == [(1,)]


@pytest.mark.parametrize(
    ("ci", "outcome"), [("true", pytest.fail.Exception), ("", pytest.skip.Exception)]
)
def test_missing_docker_fails_in_ci_and_skips_locally(
    monkeypatch: pytest.MonkeyPatch, ci: str, outcome: type[BaseException]
) -> None:
    monkeypatch.setenv("CI", ci)
    with pytest.raises(outcome):
        no_docker("test")
