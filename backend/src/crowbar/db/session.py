"""Async SQLAlchemy engine/session factory and LangGraph AsyncPostgresSaver pool setup."""

from __future__ import annotations

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)


def create_db_engine(
    sqlalchemy_uri: str,
) -> tuple[AsyncEngine, async_sessionmaker[AsyncSession]]:
    """Create async SQLAlchemy engine and session factory using psycopg v3."""
    engine = create_async_engine(
        sqlalchemy_uri,
        pool_pre_ping=True,
        pool_size=10,
        max_overflow=10,
    )
    session_factory = async_sessionmaker(
        engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    return engine, session_factory


async def create_checkpointer(
    psycopg_conninfo: str,
    *,
    min_size: int = 2,
    max_size: int = 10,
) -> tuple[AsyncConnectionPool, AsyncPostgresSaver]:
    """Initialize AsyncConnectionPool (libpq DSN) and LangGraph AsyncPostgresSaver."""
    if "+psycopg" in psycopg_conninfo:
        raise ValueError(
            "AsyncConnectionPool requires a libpq DSN (postgresql://...) without '+psycopg'"
        )

    pool = AsyncConnectionPool(
        conninfo=psycopg_conninfo,
        min_size=min_size,
        max_size=max_size,
        open=False,
        kwargs={
            "autocommit": True,
            "row_factory": dict_row,
            "prepare_threshold": 0,
        },
    )
    await pool.open()
    checkpointer = AsyncPostgresSaver(pool)
    async with pool.connection() as conn:
        await conn.execute("SELECT pg_advisory_lock(7421983)")
        try:
            await checkpointer.setup()
        finally:
            await conn.execute("SELECT pg_advisory_unlock(7421983)")
    return pool, checkpointer
