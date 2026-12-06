"""Alembic environment for ``identity_db`` (online only, asyncpg).

Runs as the admin login (compose job ``migrate-identity``). The URL comes from
``citypulse_common.settings``: ``DB_*`` env vars + the secret file named by ``DB_PASSWORD_SECRET``.
``BaseServiceSettings`` is used on purpose instead of ``identity.config.Settings``: it has no
default login, so a missing variable fails instead of running DDL as ``identity_svc``.
"""

from __future__ import annotations

import asyncio
import logging
from logging.config import fileConfig

from alembic import context
from alembic.util import CommandError
from sqlalchemy import Connection
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from citypulse_common.settings import BaseServiceSettings
from identity.adapters.models import Base

config = context.config
# Keep the handlers of a host process (pytest); configure logging only for the CLI.
if config.config_file_name is not None and not logging.getLogger().handlers:
    fileConfig(config.config_file_name, disable_existing_loggers=False)


def do_run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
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
