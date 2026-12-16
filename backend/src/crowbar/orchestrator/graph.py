"""Phase 1 LangGraph StateGraph (clone_node -> inventory_audit_node -> END)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from crowbar.db.models import Run, RunState
from crowbar.orchestrator.fsm import transition_run_state
from crowbar.security.scrubber import SecretScrubber
from crowbar.services.git_ops import shallow_clone_with_askpass
from crowbar.services.telemetry import emit_run_event
from crowbar.services.workspace import WorkspaceManager

_MANIFEST_FILENAMES = (
    "requirements.txt",
    "pyproject.toml",
    "poetry.lock",
    "setup.py",
    "setup.cfg",
    ".python-version",
)


class Phase1RunGraphState(TypedDict, total=False):
    """Serializable LangGraph state persisted across AsyncPostgresSaver checkpoints."""

    run_id: str
    repo_url: str
    branch: str
    token: str | None
    allow_local_test_path: bool
    base_commit_sha: str | None
    clone_stats: dict[str, Any]
    inventory_summary: dict[str, Any]


def _scan_workspace_inventory(repo_dir: Path) -> dict[str, Any]:
    """Perform a 100% static, read-only Phase 1 file & manifest presence scan."""
    manifests_found: list[str] = []
    python_files = 0
    total_files = 0

    for item in repo_dir.rglob("*"):
        if ".git" in item.parts or not item.is_file():
            continue
        total_files += 1
        if item.suffix == ".py":
            python_files += 1
        rel = item.relative_to(repo_dir).as_posix()
        if item.name in _MANIFEST_FILENAMES and "/" not in rel:
            manifests_found.append(item.name)

    return {
        "phase_scope": "foundation",
        "manifests_detected": sorted(manifests_found),
        "python_file_count": python_files,
        "total_file_count": total_files,
    }


def build_phase1_graph(
    *,
    checkpointer: Any,
    session_factory: async_sessionmaker[AsyncSession],
    valkey: Any,
    scrubber: SecretScrubber,
    workspace_manager: WorkspaceManager,
    clone_fn: Any = shallow_clone_with_askpass,
) -> Any:
    """Compile the checkpointed Phase 1 StateGraph (clone_node -> inventory_audit_node)."""

    async def clone_node(state: Phase1RunGraphState) -> dict[str, Any]:
        run_uuid = uuid.UUID(state["run_id"])
        token = state.get("token")
        if token:
            scrubber.register_secret(token)

        async with session_factory() as session:
            run = (
                await session.execute(select(Run).where(Run.id == run_uuid))
            ).scalar_one()
            if run.status == RunState.QUEUED:
                await transition_run_state(
                    session,
                    run_uuid,
                    RunState.CLONING,
                    heartbeat_at=datetime.now(UTC),
                )
            else:
                run.heartbeat_at = datetime.now(UTC)
                await session.commit()

            await emit_run_event(
                session,
                valkey,
                scrubber,
                run_uuid,
                event_type="stage_changed",
                stage=RunState.CLONING.value,
                level="info",
                message=f"Starting host-side shallow clone on branch {state['branch']}",
            )

        dest_dir = workspace_manager.prepare_clean_repo_dir(run_uuid)
        clone_result = await clone_fn(
            repo_url=state["repo_url"],
            branch=state["branch"],
            dest_dir=dest_dir,
            token=token,
            scrubber=scrubber,
            allow_local_test_path=bool(state.get("allow_local_test_path", False)),
        )
        clone_stats = {
            "branch": clone_result.branch,
            "file_count": clone_result.file_count,
            "python_file_count": clone_result.python_file_count,
        }

        async with session_factory() as session:
            run = (
                await session.execute(select(Run).where(Run.id == run_uuid))
            ).scalar_one()
            run.base_commit_sha = clone_result.base_commit_sha
            run.clone_stats_json = clone_stats
            run.heartbeat_at = datetime.now(UTC)
            await session.commit()

            await emit_run_event(
                session,
                valkey,
                scrubber,
                run_uuid,
                event_type="clone_completed",
                stage=RunState.CLONING.value,
                level="info",
                message=(
                    f"Shallow clone pinned at commit {clone_result.base_commit_sha[:12]} "
                    f"({clone_result.file_count} files, {clone_result.python_file_count} .py)"
                ),
                payload={
                    "base_commit_sha": clone_result.base_commit_sha,
                    **clone_stats,
                },
            )

        return {
            "base_commit_sha": clone_result.base_commit_sha,
            "clone_stats": clone_stats,
        }

    async def inventory_audit_node(state: Phase1RunGraphState) -> dict[str, Any]:
        """Phase 1 read-only inventory stub.

        Phase 2 replaces this node with full static AST/CVE/docs auditing and
        a LangGraph `interrupt()` gate transitioning to `AWAITING_APPROVAL`.
        """
        run_uuid = uuid.UUID(state["run_id"])
        async with session_factory() as session:
            run = (
                await session.execute(select(Run).where(Run.id == run_uuid))
            ).scalar_one()
            if run.status == RunState.CLONING:
                await transition_run_state(
                    session,
                    run_uuid,
                    RunState.AUDITING,
                    heartbeat_at=datetime.now(UTC),
                )
            else:
                run.heartbeat_at = datetime.now(UTC)
                await session.commit()

            await emit_run_event(
                session,
                valkey,
                scrubber,
                run_uuid,
                event_type="stage_changed",
                stage=RunState.AUDITING.value,
                level="info",
                message="Scanning cloned workspace read-only for Python manifests and files",
            )

        repo_dir = workspace_manager.repo_dir(run_uuid)
        inventory = _scan_workspace_inventory(repo_dir)

        async with session_factory() as session:
            await transition_run_state(
                session,
                run_uuid,
                RunState.COMPLETED,
                inventory_summary_json=inventory,
                heartbeat_at=datetime.now(UTC),
            )
            await emit_run_event(
                session,
                valkey,
                scrubber,
                run_uuid,
                event_type="run_completed",
                stage=RunState.COMPLETED.value,
                level="info",
                message=(
                    "Phase 1 foundation run completed "
                    f"(manifests: {', '.join(inventory['manifests_detected']) or 'none'})"
                ),
                payload=inventory,
                is_terminal=True,
            )

        return {"inventory_summary": inventory}

    builder = StateGraph(Phase1RunGraphState)
    builder.add_node("clone_node", clone_node)
    builder.add_node("inventory_audit_node", inventory_audit_node)
    builder.add_edge(START, "clone_node")
    builder.add_edge("clone_node", "inventory_audit_node")
    builder.add_edge("inventory_audit_node", END)
    return builder.compile(checkpointer=checkpointer)
