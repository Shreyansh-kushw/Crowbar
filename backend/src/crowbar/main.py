"""FastAPI control-plane entrypoint, lifespan initialization, and readiness endpoints."""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any
from urllib.parse import urlparse

import psycopg
import redis.asyncio as aioredis
from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from psycopg_pool import PoolTimeout
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from crowbar.api.auth import router as auth_router
from crowbar.api.connections import router as connections_router
from crowbar.api.repos import router as repos_router
from crowbar.api.runs import router as runs_router
from crowbar.config import Settings, get_settings
from crowbar.db.session import create_checkpointer, create_db_engine
from crowbar.orchestrator.broker import broker
from crowbar.security.scrubber import ScrubbingLogFilter, SecretScrubber


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Fail fast on missing secrets and manage DB, Valkey, checkpointer, and broker."""
    settings = get_settings()
    scrubber = SecretScrubber()
    log_filter = ScrubbingLogFilter(scrubber)
    logging.getLogger().addFilter(log_filter)
    logging.getLogger("crowbar").addFilter(log_filter)

    engine, session_factory = create_db_engine(settings.sqlalchemy_database_uri)
    valkey = aioredis.from_url(settings.valkey_url, decode_responses=False)
    pg_pool = None
    checkpointer = None
    try:
        pg_pool, checkpointer = await create_checkpointer(settings.psycopg_conninfo)
    except (psycopg.Error, PoolTimeout, OSError, TimeoutError):
        # Allow API container to boot cleanly even if Postgres is momentarily unavailable
        # during initial health probes; readiness reports degraded until Postgres recovers.
        pg_pool = None
        checkpointer = None

    app.state.settings = settings
    app.state.scrubber = scrubber
    app.state.db_engine = engine
    app.state.session_factory = session_factory
    app.state.valkey = valkey
    app.state.pg_pool = pg_pool
    app.state.checkpointer = checkpointer

    if not broker.is_worker_process:
        await broker.startup()

    try:
        yield
    finally:
        if not broker.is_worker_process:
            await broker.shutdown()
        await valkey.aclose()
        if pg_pool is not None:
            await pg_pool.close()
        await engine.dispose()


app = FastAPI(
    title="Crowbar Control Plane",
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(auth_router)
app.include_router(connections_router)
app.include_router(repos_router)
app.include_router(runs_router)


@app.exception_handler(Exception)
async def scrubbed_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Ensure unhandled 500 tracebacks or messages never leak raw secrets."""
    scrubber = getattr(request.app.state, "scrubber", None) or SecretScrubber()
    detail = scrubber.scrub(str(exc)) or "Internal server error"
    return JSONResponse(
        status_code=500,
        content={"detail": detail},
    )


async def _check_postgres(request: Request, conninfo: str) -> str:
    """Perform a short non-leaking Postgres readiness probe via app.state or fallback."""
    engine = getattr(request.app.state, "db_engine", None)
    if engine is not None:
        try:
            async with engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
            return "ok"
        except (SQLAlchemyError, psycopg.Error, OSError, TimeoutError):
            return "unavailable"

    try:
        async with await psycopg.AsyncConnection.connect(
            conninfo,
            connect_timeout=1,
        ) as conn:
            await conn.execute("SELECT 1")
        return "ok"
    except (psycopg.Error, OSError, TimeoutError):
        return "unavailable"


async def _check_valkey(request: Request, valkey_url: str) -> str:
    """Perform a short non-leaking Valkey readiness probe via app.state or TCP PING."""
    valkey = getattr(request.app.state, "valkey", None)
    if valkey is not None:
        try:
            pong = await asyncio.wait_for(valkey.ping(), timeout=1.0)
            return "ok" if pong else "unavailable"
        except (RedisError, OSError, TimeoutError):
            return "unavailable"

    parsed = urlparse(valkey_url)
    host = parsed.hostname or "localhost"
    port = parsed.port or 6379
    try:
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(host, port),
            timeout=1.0,
        )
        try:
            writer.write(b"*1\r\n$4\r\nPING\r\n")
            await asyncio.wait_for(writer.drain(), timeout=1.0)
            line = await asyncio.wait_for(reader.readline(), timeout=1.0)
            return "ok" if line.startswith(b"+PONG") else "unavailable"
        finally:
            writer.close()
            await writer.wait_closed()
    except (OSError, TimeoutError):
        return "unavailable"


def _check_workspace_writable(workspace_dir: Path) -> bool:
    """Verify the configured workspace directory can be created and written to."""
    try:
        workspace_dir.mkdir(parents=True, exist_ok=True)
        probe = workspace_dir / ".crowbar-health-probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        return False


async def _build_health_payload(request: Request, settings: Settings) -> dict[str, Any]:
    postgres_status, valkey_status = await asyncio.gather(
        _check_postgres(request, settings.psycopg_conninfo),
        _check_valkey(request, settings.valkey_url),
    )
    workspace_writable = _check_workspace_writable(settings.crowbar_workspace_dir)

    all_healthy = (
        postgres_status == "ok" and valkey_status == "ok" and workspace_writable
    )

    return {
        "status": "ok" if all_healthy else "degraded",
        "checks": {
            "postgres": postgres_status,
            "valkey": valkey_status,
            "workspace_writable": workspace_writable,
        },
        "auth_mode": settings.auth_mode,
        "version": settings.crowbar_version,
    }


@app.get("/health", tags=["health"])
async def health(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    """Container healthcheck and readiness tracer endpoint."""
    return await _build_health_payload(request, settings)


@app.get("/api/v1/health", tags=["health"])
async def api_v1_health(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    """Versioned API readiness tracer endpoint."""
    return await _build_health_payload(request, settings)
