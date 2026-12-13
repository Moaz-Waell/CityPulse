"""R5 (a): every owner's migrations reach head on one server built by the real init scripts."""

from __future__ import annotations

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.ext.asyncio import AsyncEngine

from pg_harness import PACKAGES, Postgres, ini_path, no_docker

#: package -> (schema, one of its tables, logins that can read it)
OWNED = {
    "identity": ("public", "users", ["identity_svc"]),
    "civic": ("civic", "tickets", ["civic_svc"]),
    "emergency": ("emergency", "emergencies", ["emergency_svc", "emergency_archive"]),
}

#: P6-04 R4, the insert-only tables: (login that writes them, database, table)
INSERT_ONLY = [
    ("identity_svc", "identity_db", "public.audit_log"),
    ("civic_svc", "citypulse_db", "civic.audit_log"),
    ("civic_svc", "citypulse_db", "civic.ticket_status_history"),
    ("emergency_archive", "citypulse_db", "emergency.audit_log"),
    ("emergency_archive", "citypulse_db", "emergency.emergency_status_history"),
]
VERSION_TABLES = [
    ("identity_svc", "identity_db", "public.alembic_version"),
    ("civic_svc", "citypulse_db", "civic.alembic_version"),
    ("emergency_svc", "citypulse_db", "emergency.alembic_version"),
    ("emergency_archive", "citypulse_db", "emergency.alembic_version"),
]
#: package -> its revision before the REVOKEs
BEFORE_REVOKE = {
    "identity": "0001_identity_initial",
    "civic": "0001_civic_initial",
    "emergency": "0001_emergency_initial",
}
#: Every grant on the tables of one schema: {(table, grantee, privilege)}.
ACL = """
    SELECT c.relname, g.grantee::regrole::text, g.privilege_type
    FROM pg_class c CROSS JOIN LATERAL aclexplode(c.relacl) g
    WHERE c.relnamespace = CAST(:schema AS regnamespace) AND c.relkind = 'r' AND g.grantee <> 0
"""


def _denied(server: Postgres, login: str, database: str, table: str, statement: str) -> None:
    """The privilege check runs before any row is read, so ``WHERE false`` is enough."""
    name = table.split(".")[1]
    with pytest.raises(ProgrammingError, match=f"permission denied for table {name}"):
        server.run(statement, login=login, database=database)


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


@pytest.mark.parametrize(("login", "database", "table"), INSERT_ONLY)
def test_history_and_audit_tables_are_insert_only(
    migrations: Postgres, login: str, database: str, table: str
) -> None:
    column = "actor_id"
    for statement in (
        f"UPDATE {table} SET {column} = {column} WHERE false",  # noqa: S608
        f"DELETE FROM {table} WHERE false",  # noqa: S608
        f"TRUNCATE {table}",
    ):
        _denied(migrations, login, database, table, statement)
    kept = migrations.run(
        f"SELECT has_table_privilege('{table}', 'SELECT'),"
        f" has_table_privilege('{table}', 'INSERT')",
        login=login,
        database=database,
    )
    assert kept == [(True, True)]


@pytest.mark.parametrize(("login", "database", "table"), VERSION_TABLES)
def test_runtime_logins_cannot_write_alembic_version(
    migrations: Postgres, login: str, database: str, table: str
) -> None:
    for statement in (
        f"INSERT INTO {table} (version_num) VALUES ('x')",  # noqa: S608
        f"UPDATE {table} SET version_num = version_num WHERE false",  # noqa: S608
        f"DELETE FROM {table} WHERE false",  # noqa: S608
        f"TRUNCATE {table}",
    ):
        _denied(migrations, login, database, table, statement)


@pytest.mark.parametrize("package", list(PACKAGES))
def test_revoke_revision_downgrade_restores_the_same_grants(
    fresh_postgres: Postgres, package: str
) -> None:
    db = fresh_postgres.package(package)
    schema = OWNED[package][0]

    def grants() -> set[tuple[str, str, str]]:
        return {tuple(row) for row in db.run((ACL, {"schema": schema}))}

    db.alembic(command.upgrade, BEFORE_REVOKE[package])
    before = grants()
    db.alembic(command.upgrade, "head")
    after = grants()
    tables = {t.split(".")[1] for _, _, t in INSERT_ONLY + VERSION_TABLES}
    lost = before - after
    assert lost, "head revokes nothing"
    assert after < before  # nothing new is granted
    assert {t for t, _, _ in lost} <= tables  # and no other table is touched
    assert {p for _, _, p in lost} <= {"INSERT", "UPDATE", "DELETE"}
    db.alembic(command.downgrade, BEFORE_REVOKE[package])
    assert grants() == before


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
