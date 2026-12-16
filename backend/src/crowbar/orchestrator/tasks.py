"""Taskiq durable run execution task with heartbeat updates and scrubbed failure handling."""

from __future__ import annotations

import asyncio
import contextlib
import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from taskiq import Context, TaskiqDepends

from crowbar.config import Settings
from crowbar.db.models import GitHubConnection, Repository, Run, RunState
from crowbar.orchestrator.broker import broker
from crowbar.orchestrator.fsm import TERMINAL_RUN_STATES, transition_run_state
from crowbar.orchestrator.graph import build_phase1_graph
from crowbar.security.crypto import TokenVault
from crowbar.security.scrubber import SecretScrubber
from crowbar.services.git_ops import shallow_clone_with_askpass
from crowbar.services.telemetry import emit_run_event
from crowbar.services.workspace import WorkspaceManager


async def _heartbeat_loop(
    session_factory: async_sessionmaker[AsyncSession],
    run_id: uuid.UUID,
    interval_seconds: float = 10.0,
) -> None:
    while True:
        await asyncio.sleep(interval_seconds)
        async with session_factory() as session:
            await session.execute(
                update(Run).where(Run.id == run_id).values(heartbeat_at=datetime.now(UTC))
            )
            await session.commit()


async def run_execution_pipeline(
    run_id: str,
    *,
    session_factory: async_sessionmaker[AsyncSession],
    checkpointer: Any,
    valkey: Any,
    vault: TokenVault,
    scrubber: SecretScrubber,
    workspace_manager: WorkspaceManager,
    clone_fn: Any = shallow_clone_with_askpass,
    allow_local_test_path: bool = False,
    heartbeat_interval_seconds: float = 10.0,
) -> None:
    """Execute or resume a Phase 1 run inside LangGraph with heartbeat & error scrubbing."""
    run_uuid = uuid.UUID(run_id)
    async with session_factory() as session:
        row = (
            await session.execute(
                select(Run, Repository, GitHubConnection)
                .join(Repository, Run.repository_id == Repository.id)
                .outerjoin(
                    GitHubConnection,
                    Repository.github_connection_id == GitHubConnection.id,
                )
                .where(Run.id == run_uuid)
            )
        ).one_or_none()
        if row is None:
            return
        run, repo, conn = row
        if run.status in TERMINAL_RUN_STATES:
            return

        token: str | None = None
        if conn is not None:
            token = vault.decrypt(conn.encrypted_token)
            scrubber.register_secret(token)

        run.heartbeat_at = datetime.now(UTC)
        await session.commit()
        branch = run.branch
        resumed = bool(run.resumed_from_checkpoint)
        repo_url = repo.repo_url

    graph = build_phase1_graph(
        checkpointer=checkpointer,
        session_factory=session_factory,
        valkey=valkey,
        scrubber=scrubber,
        workspace_manager=workspace_manager,
        clone_fn=clone_fn,
    )
    config = {"configurable": {"thread_id": str(run_uuid)}}
    heartbeat_task = asyncio.create_task(
        _heartbeat_loop(
            session_factory,
            run_uuid,
            interval_seconds=heartbeat_interval_seconds,
        )
    )

    try:
        existing_checkpoint = await checkpointer.aget_tuple(config) if checkpointer else None
        if resumed and existing_checkpoint is not None:
            await graph.ainvoke(None, config=config)
        else:
            await graph.ainvoke(
                {
                    "run_id": str(run_uuid),
                    "repo_url": repo_url,
                    "branch": branch,
                    "token": token,
                    "allow_local_test_path": allow_local_test_path,
                },
                config=config,
            )
    except Exception as exc:
        scrubbed_error = scrubber.scrub(str(exc)) or exc.__class__.__name__
        async with session_factory() as session:
            current = (
                await session.execute(select(Run).where(Run.id == run_uuid))
            ).scalar_one_or_none()
            if current is not None and current.status not in TERMINAL_RUN_STATES:
                stage_name = current.status.value
                await transition_run_state(
                    session,
                    run_uuid,
                    RunState.FAILED,
                    error_summary=scrubbed_error,
                )
                await emit_run_event(
                    session,
                    valkey,
                    scrubber,
                    run_uuid,
                    event_type="run_failed",
                    stage=stage_name,
                    level="error",
                    message=f"Run failed during {stage_name}: {scrubbed_error}",
                    payload={"error": scrubbed_error},
                    is_terminal=True,
                )
        raise
    finally:
        heartbeat_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await heartbeat_task


@broker.task(task_name="crowbar.execute_run")
async def execute_run_task(
    run_id: str,
    context: Annotated[Context, TaskiqDepends()],
) -> None:
    """Taskiq entrypoint executing `run_execution_pipeline` with worker state."""
    state = context.state
    settings: Settings = state.settings
    vault = TokenVault(settings.effective_encryption_key)
    await run_execution_pipeline(
        run_id,
        session_factory=state.session_factory,
        checkpointer=state.checkpointer,
        valkey=state.valkey,
        vault=vault,
        scrubber=state.scrubber,
        workspace_manager=state.workspace_manager,
    )
