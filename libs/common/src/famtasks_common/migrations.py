"""Alembic environment shared by the services: ``migrations/env.py`` calls ``run_migrations``."""

import asyncio
from typing import Any

from alembic import context
from sqlalchemy import MetaData, pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

from famtasks_common.settings import BaseServiceSettings


def run_migrations(metadata: MetaData, settings: BaseServiceSettings) -> None:
    # The version table lives in the service schema, next to its tables.
    options: dict[str, Any] = {
        "target_metadata": metadata,
        "version_table_schema": settings.db_schema,
    }

    if context.is_offline_mode():
        context.configure(
            url=settings.database_url.render_as_string(hide_password=False),
            literal_binds=True,
            **options,
        )
        with context.begin_transaction():
            context.run_migrations()
        return

    def run(connection: Connection) -> None:
        context.configure(connection=connection, **options)
        with context.begin_transaction():
            context.run_migrations()

    async def run_online() -> None:
        engine = create_async_engine(settings.database_url, poolclass=pool.NullPool)
        async with engine.connect() as connection:
            await connection.run_sync(run)
        await engine.dispose()

    asyncio.run(run_online())
