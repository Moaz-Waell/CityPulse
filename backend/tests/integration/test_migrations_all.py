"""R5 (a): every owner's migrations reach head on a database built by the real init scripts."""

from __future__ import annotations

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from .conftest import MIGRATIONS, Stack


@pytest.mark.parametrize("package", list(MIGRATIONS))
def test_migrations_reach_head(migrations: Stack, package: str) -> None:
    assert "(head)" in migrations.alembic(package, "current")


@pytest.mark.parametrize(
    ("database", "schema", "table"),
    [
        ("identity_db", "public", "users"),
        ("citypulse_db", "civic", "tickets"),
        ("citypulse_db", "emergency", "emergencies"),
    ],
)
async def test_tables_are_in_the_owner_schema(
    migrations: Stack, database: str, schema: str, table: str
) -> None:
    engine = create_async_engine(migrations.url("admin", database))
    try:
        async with engine.connect() as conn:
            found = await conn.scalar(
                text("SELECT to_regclass(:name) IS NOT NULL"), {"name": f"{schema}.{table}"}
            )
    finally:
        await engine.dispose()
    assert found


async def test_runtime_logins_can_use_their_tables(
    migrations: Stack, engines: dict[str, AsyncEngine]
) -> None:
    for login, table in (
        ("identity_svc", "users"),
        ("civic_svc", "tickets"),
        ("emergency_archive", "emergencies"),
        ("emergency_svc", "emergencies"),
    ):
        async with engines[login].connect() as conn:  # search_path finds the schema
            assert await conn.scalar(text(f"SELECT count(*) FROM {table}")) == 0  # noqa: S608
