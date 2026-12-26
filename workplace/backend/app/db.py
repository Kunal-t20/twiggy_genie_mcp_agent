import asyncio
import ssl
from collections.abc import AsyncIterator

import asyncpg
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import (
    AsyncConnection,
    AsyncEngine,
    AsyncSession,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase
from starlette.requests import Request

from app.core.config import Settings

DATABASE_ERRORS = (
    SQLAlchemyError,
    asyncpg.PostgresError,
    asyncpg.InterfaceError,
    OSError,
)


class Base(DeclarativeBase):
    pass


def create_database_engine(settings: Settings) -> AsyncEngine:
    return create_async_engine(
        settings.async_database_url,
        connect_args={
            "ssl": ssl.create_default_context()
            if settings.database_uses_tls
            else False,
            "timeout": settings.database_connect_timeout,
        },
        hide_parameters=True,
        pool_pre_ping=True,
        pool_size=settings.database_pool_size,
        max_overflow=settings.database_max_overflow,
        pool_timeout=settings.database_pool_timeout,
        pool_recycle=settings.database_pool_recycle,
    )


async def create_missing_tables(connection: AsyncConnection) -> None:
    from app import models  # noqa: F401 - Register all models before creating tables.

    # Serialize schema creation across API workers and catalog commands.
    await connection.execute(text("SELECT pg_advisory_xact_lock(462559013, 1)"))
    await connection.run_sync(Base.metadata.create_all)


async def initialize_database(engine: AsyncEngine) -> None:
    async with engine.begin() as connection:
        await create_missing_tables(connection)


async def get_db(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.app.state.session_factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


async def database_is_healthy(engine: AsyncEngine) -> bool:
    try:
        async with asyncio.timeout(3):
            async with engine.connect() as connection:
                return await connection.scalar(text("SELECT 1")) == 1
    except DATABASE_ERRORS:
        return False
