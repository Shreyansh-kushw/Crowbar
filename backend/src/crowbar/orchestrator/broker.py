"""Taskiq RedisStreamBroker and WORKER_STARTUP orphaned-run reconciliation."""

from __future__ import annotations

import logging
import os
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import redis.asyncio as aioredis
import taskiq_fastapi
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from taskiq import TaskiqEvents, TaskiqState
from taskiq_redis import RedisStreamBroker

from crowbar.config import get_settings
from crowbar.db.models import Run, RunState
from crowbar.db.session import create_checkpointer, create_db_engine
from crowbar.orchestrator.fsm import ACTIVE_RUN_STATES
from crowbar.security.scrubber import ScrubbingLogFilter, SecretScrubber
from crowbar.services.telemetry import emit_run_event
from crowbar.services.workspace import WorkspaceManager

logger = logging.getLogger(__name__)

_DEFAULT_VALKEY_URL = os.environ.get("VALKEY_URL", "redis://localhost:6379/0")

broker = RedisStreamBroker(
    url=_DEFAULT_VALKEY_URL,
    queue_name="crowbar:runs",
    consumer_group_name="crowbar-workers",
    idle_timeout=600_000,
)
taskiq_fastapi.init(broker, "crowbar.main:app")


async def reconcile_orphaned_runs(
    *,
    session_factory: async_sessionmaker[AsyncSession],
    valkey: Any,
    scrubber: SecretScrubber,
    workspace_manager: WorkspaceManager,
    enqueue_fn: Callable[[str], Awaitable[Any]],
    stale_after_seconds: int = 30,
    now: datetime | None = None,
) -> list[str]:
    """Reclaim orphaned active runs after worker restarts cleanly and idempotently."""
    reference = now or datetime.now(UTC)
    cutoff = reference - timedelta(seconds=stale_after_seconds)
    in_flight_states = tuple(
        state for state in ACTIVE_RUN_STATES if state not in {RunState.QUEUED, RunState.AWAITING_APPROVAL}
    )

    reconciled: list[str] = []
    async with session_factory() as session:
        stmt = (
            select(Run)
            .where(
                Run.status.in_(in_flight_states),
                or_(Run.heartbeat_at.is_(None), Run.heartbeat_at < cutoff),
            )
            .with_for_update(skip_locked=True)
        )
        orphans = (await session.execute(stmt)).scalars().all()
        for run in orphans:
            repo_exists = (workspace_manager.repo_dir(run.id) / ".git").is_dir()
            if run.base_commit_sha and repo_exists:
                run.resumed_from_checkpoint = True
                run.heartbeat_at = reference
                await session.commit()
                await emit_run_event(
                    session,
                    valkey,
                    scrubber,
                    run.id,
                    event_type="run_resumed",
                    stage=run.status.value,
                    level="warn",
                    message=(
                        f"Worker recovered run from checkpoint at stage {run.status.value} "
                        f"(commit {run.base_commit_sha[:12]})"
                    ),
                    payload={"resumed_from_checkpoint": True},
                )
            else:
                workspace_manager.prepare_clean_repo_dir(run.id)
                run.status = RunState.QUEUED
                run.heartbeat_at = reference
                await session.commit()
                await emit_run_event(
                    session,
                    valkey,
                    scrubber,
                    run.id,
                    event_type="run_requeued",
                    stage=RunState.QUEUED.value,
                    level="warn",
                    message="Worker cleaned partial clone workspace and re-queued interrupted run",
                )

            await enqueue_fn(str(run.id))
            reconciled.append(str(run.id))

    return reconciled


@broker.on_event(TaskiqEvents.WORKER_STARTUP)
async def on_worker_startup(state: TaskiqState) -> None:
    """Initialize worker DB/Valkey/checkpointer resources and reconcile orphaned runs."""
    settings = get_settings()
    scrubber = SecretScrubber()
    log_filter = ScrubbingLogFilter(scrubber)
    logging.getLogger().addFilter(log_filter)
    logging.getLogger("crowbar").addFilter(log_filter)

    engine, session_factory = create_db_engine(settings.sqlalchemy_database_uri)
    pg_pool, checkpointer = await create_checkpointer(settings.psycopg_conninfo)
    valkey = aioredis.from_url(settings.valkey_url, decode_responses=False)
    workspace_manager = WorkspaceManager(
        settings.crowbar_workspace_dir,
        ttl_hours=settings.crowbar_workspace_ttl_hours,
    )

    state.settings = settings
    state.scrubber = scrubber
    state.db_engine = engine
    state.session_factory = session_factory
    state.pg_pool = pg_pool
    state.checkpointer = checkpointer
    state.valkey = valkey
    state.workspace_manager = workspace_manager

    from crowbar.orchestrator.tasks import execute_run_task

    recovered = await reconcile_orphaned_runs(
        session_factory=session_factory,
        valkey=valkey,
        scrubber=scrubber,
        workspace_manager=workspace_manager,
        enqueue_fn=execute_run_task.kiq,
    )
    if recovered:
        logger.info("Reconciled %d orphaned run(s) on worker startup", len(recovered))


@broker.on_event(TaskiqEvents.WORKER_SHUTDOWN)
async def on_worker_shutdown(state: TaskiqState) -> None:
    """Cleanly dispose worker DB engines, psycopg pool, and Valkey connections."""
    valkey = getattr(state, "valkey", None)
    if valkey is not None:
        await valkey.aclose()
    pg_pool = getattr(state, "pg_pool", None)
    if pg_pool is not None:
        await pg_pool.close()
    engine = getattr(state, "db_engine", None)
    if engine is not None:
        await engine.dispose()
