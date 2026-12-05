"""Alembic environment for schema ``emergency`` of ``citypulse_db`` (online only, asyncpg).

Runs as the admin login (compose job ``migrate-emergency``). The URL comes from
``citypulse_common.settings``: ``DB_*`` env vars + the secret file named by ``DB_PASSWORD_SECRET``.
``BaseServiceSettings`` is used on purpose instead of ``emergency.config.Settings``: it has no
default login, so a missing variable fails instead of running DDL as ``emergency_svc``.

``citypulse_db`` is shared with schema ``civic``, so the version table lives in ``emergency``
(never ``public.alembic_version``) and autogenerate looks at schema ``emergency`` only.
"""

from __future__ import annotations

import asyncio
import logging
from logging.config import fileConfig
from typing import Any

from alembic import context
from alembic.util import CommandError
from sqlalchemy import Connection
from sqlalchemy.dialects.postgresql.base import ischema_names
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from citypulse_common.settings import BaseServiceSettings
from emergency.adapters.models import SCHEMA, Base, Geography

config = context.config
# Keep the handlers of a host process (pytest); configure logging only for the CLI.
if config.config_file_name is not None and not logging.getLogger().handlers:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

# Let reflection understand PostGIS columns, so `alembic check` compares their type.
ischema_names["geography"] = Geography


def include_name(name: str | None, type_: str, parent_names: Any) -> bool:
    """Ignore ``public`` (PostGIS) and ``civic`` (owned by another package)."""
    return name == SCHEMA if type_ == "schema" else True


def do_run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        version_table_schema=SCHEMA,
        include_schemas=True,
        include_name=include_name,
        compare_type=True,
        compare_server_default=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    # The URL goes straight to the engine: a quoted password contains '%', which configparser
    # (config.set_main_option) would try to interpolate.
    engine = create_async_engine(BaseServiceSettings().database_url(), poolclass=NullPool)
    try:
        async with engine.connect() as connection:
            await connection.run_sync(do_run_migrations)
    finally:
        await engine.dispose()


if context.is_offline_mode():
    raise CommandError("offline mode (--sql) is not supported; run against a database")
asyncio.run(run_migrations_online())
