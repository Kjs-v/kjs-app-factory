"""Alembic setup. Uses MIGRATION_DATABASE_URL (the owner role), never the app's own login."""

import asyncio
import sys

from alembic import context
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import get_settings
from app.core.db import Base
from app.models import ALL_MODELS

assert ALL_MODELS  # importing it registers every table
URL = get_settings().migration_database_url


def include_object(obj, name, type_, reflected, compare_to) -> bool:
    return not (type_ == "table" and name == "alembic_version")


def run(connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata, include_object=include_object)
    with context.begin_transaction():
        context.execute(text("SET LOCAL lock_timeout = '5s'"))
        context.run_migrations()


async def online() -> None:
    url = make_url(URL)
    print(f"database: {url.host}:{url.port}/{url.database} as {url.username}", file=sys.stderr)
    engine = create_async_engine(URL)
    async with engine.connect() as con:
        await con.run_sync(run)
    await engine.dispose()


if context.is_offline_mode():
    context.configure(url=URL, target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    asyncio.run(online())
