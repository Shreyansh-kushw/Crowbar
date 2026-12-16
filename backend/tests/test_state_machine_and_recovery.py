"""Tests for 14-state RunState FSM, AsyncPostgresSaver pool setup, and Alembic isolation."""

from __future__ import annotations

import importlib.util
import os
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Self
from unittest.mock import AsyncMock, MagicMock

import pytest
from psycopg.rows import dict_row

from crowbar.config import Settings
from crowbar.db.models import Base, GitHubConnection, Repository, Run, RunState
from crowbar.db.session import create_checkpointer, create_db_engine
from crowbar.orchestrator.fsm import (
    ACTIVE_RUN_STATES,
    ALLOWED_TRANSITIONS,
    TERMINAL_RUN_STATES,
    InvalidTransitionError,
    RunNotFoundError,
    transition_run_state,
    validate_transition,
)

BACKEND_DIR = Path(__file__).resolve().parents[1]
ALEMBIC_ENV_PATH = BACKEND_DIR / "alembic" / "env.py"


class _FakeScalarResult:
    def __init__(self, value: Any) -> None:
        self._value = value

    def scalar_one_or_none(self) -> Any:
        return self._value

    def scalar_one(self) -> Any:
        if self._value is None:
            raise LookupError("Expected scalar result")
        return self._value


def _make_mock_session(run_obj: Run | None) -> tuple[AsyncMock, list[Any]]:
    executed_statements: list[Any] = []

    async def _execute(stmt: Any) -> _FakeScalarResult:
        executed_statements.append(stmt)
        return _FakeScalarResult(run_obj)

    session = AsyncMock()
    session.execute = AsyncMock(side_effect=_execute)
    session.flush = AsyncMock()
    session.commit = AsyncMock()
    return session, executed_statements


def test_run_state_has_all_14_states_and_partition() -> None:
    expected_states = {
        "QUEUED",
        "CLONING",
        "AUDITING",
        "PLANNING",
        "AWAITING_APPROVAL",
        "PREPARING_SANDBOX",
        "BASELINE_TESTING",
        "MIGRATING",
        "VERIFYING",
        "PUBLISHING_PR",
        "COMPLETED",
        "COMPLETED_WITH_TEST_WARNINGS",
        "FAILED",
        "CANCELLED",
    }
    assert len(RunState) == 14
    assert {state.value for state in RunState} == expected_states
    assert set(RunState) == set(ALLOWED_TRANSITIONS.keys())
    assert ACTIVE_RUN_STATES | TERMINAL_RUN_STATES == set(RunState)
    assert ACTIVE_RUN_STATES.isdisjoint(TERMINAL_RUN_STATES)
    for terminal in TERMINAL_RUN_STATES:
        assert ALLOWED_TRANSITIONS[terminal] == frozenset()


def test_validate_transition_exhaustive_matrix() -> None:
    for src in RunState:
        for dst in RunState:
            if dst in ALLOWED_TRANSITIONS[src]:
                validate_transition(src, dst)
            else:
                with pytest.raises(InvalidTransitionError):
                    validate_transition(src, dst)

    # Explicit high-risk transitions required by Phase 1 and Phase 2+
    validate_transition(RunState.QUEUED, RunState.CLONING)
    validate_transition(RunState.CLONING, RunState.AUDITING)
    validate_transition(RunState.AUDITING, RunState.COMPLETED)
    validate_transition(RunState.AUDITING, RunState.PLANNING)

    for bad_src, bad_dst in (
        (RunState.QUEUED, RunState.COMPLETED),
        (RunState.COMPLETED, RunState.CLONING),
        (RunState.AUDITING, RunState.MIGRATING),
        (RunState.FAILED, RunState.QUEUED),
        (RunState.CANCELLED, RunState.CLONING),
    ):
        with pytest.raises(InvalidTransitionError):
            validate_transition(bad_src, bad_dst)


async def test_transition_run_state_locks_row_and_applies_updates() -> None:
    run_id = uuid.uuid4()
    run = Run(
        id=run_id,
        repository_id=uuid.uuid4(),
        branch="main",
        status=RunState.QUEUED,
        phase_scope="foundation",
    )
    session, statements = _make_mock_session(run)

    updated = await transition_run_state(
        session,
        run_id,
        RunState.CLONING,
        base_commit_sha="a" * 40,
    )

    assert updated is run
    assert run.status == RunState.CLONING
    assert run.base_commit_sha == "a" * 40
    assert run.started_at is not None
    assert run.completed_at is None
    assert len(statements) == 1
    assert statements[0]._for_update_arg is not None
    session.flush.assert_awaited_once()
    session.commit.assert_awaited_once()


async def test_transition_run_state_sets_completed_at_and_rejects_invalid() -> None:
    run_id = uuid.uuid4()
    run = Run(
        id=run_id,
        repository_id=uuid.uuid4(),
        branch="main",
        status=RunState.AUDITING,
        phase_scope="foundation",
    )
    session, _ = _make_mock_session(run)

    await transition_run_state(session, run_id, RunState.COMPLETED, commit=False)
    assert run.status == RunState.COMPLETED
    assert run.completed_at is not None
    session.flush.assert_awaited_once()
    session.commit.assert_not_awaited()

    with pytest.raises(InvalidTransitionError):
        await transition_run_state(session, run_id, RunState.CLONING)


async def test_transition_run_state_missing_run_and_bad_kwargs() -> None:
    missing_session, _ = _make_mock_session(None)
    with pytest.raises(RunNotFoundError):
        await transition_run_state(missing_session, uuid.uuid4(), RunState.CLONING)

    run = Run(
        id=uuid.uuid4(),
        repository_id=uuid.uuid4(),
        branch="main",
        status=RunState.QUEUED,
    )
    bad_kw_session, _ = _make_mock_session(run)
    with pytest.raises(ValueError, match="Unsupported"):
        await transition_run_state(
            bad_kw_session,
            run.id,
            RunState.CLONING,
            nonexistent_column="boom",
        )


def test_alembic_env_include_object_excludes_langgraph_tables() -> None:
    spec = importlib.util.spec_from_file_location("crowbar_alembic_env", ALEMBIC_ENV_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    assert module.LANGGRAPH_CHECKPOINT_TABLES == frozenset(
        {
            "checkpoints",
            "checkpoint_blobs",
            "checkpoint_writes",
            "checkpoint_migrations",
        }
    )
    assert module.target_metadata is Base.metadata
    assert {"github_connections", "repositories", "runs", "run_events"}.issubset(
        set(Base.metadata.tables.keys())
    )

    for lg_table in (
        "checkpoints",
        "checkpoint_blobs",
        "checkpoint_writes",
        "checkpoint_migrations",
    ):
        assert module.include_object(None, lg_table, "table", True, None) is False

    for app_table in (
        "github_connections",
        "repositories",
        "runs",
        "run_events",
        "alembic_version",
    ):
        assert module.include_object(None, app_table, "table", True, None) is True

    assert module.include_object(None, "checkpoints", "column", True, None) is True


async def test_create_checkpointer_pool_invariants(
    monkeypatch: pytest.MonkeyPatch,
    test_settings: Settings,
) -> None:
    captured_pool_args: dict[str, Any] = {}
    advisory_sql: list[str] = []
    fake_conn = MagicMock()

    async def _fake_exec(sql: str) -> None:
        advisory_sql.append(sql)

    fake_conn.execute = AsyncMock(side_effect=_fake_exec)

    class _FakeConnCtx:
        async def __aenter__(self) -> MagicMock:
            return fake_conn

        async def __aexit__(self, *args: object) -> None:
            return None

    fake_pool = MagicMock()
    fake_pool.open = AsyncMock()
    fake_pool.connection = MagicMock(return_value=_FakeConnCtx())
    fake_checkpointer = MagicMock()
    fake_checkpointer.setup = AsyncMock()

    def _fake_pool_cls(*args: Any, **kwargs: Any) -> MagicMock:
        captured_pool_args["args"] = args
        captured_pool_args["kwargs"] = kwargs
        return fake_pool

    def _fake_saver_cls(pool: Any) -> MagicMock:
        captured_pool_args["saver_pool"] = pool
        return fake_checkpointer

    monkeypatch.setattr("crowbar.db.session.AsyncConnectionPool", _fake_pool_cls)
    monkeypatch.setattr("crowbar.db.session.AsyncPostgresSaver", _fake_saver_cls)

    with pytest.raises(ValueError, match="libpq"):
        await create_checkpointer(test_settings.sqlalchemy_database_uri)

    pool, checkpointer = await create_checkpointer(test_settings.psycopg_conninfo)
    assert pool is fake_pool
    assert checkpointer is fake_checkpointer
    assert captured_pool_args["kwargs"]["conninfo"] == test_settings.psycopg_conninfo
    assert "+psycopg" not in captured_pool_args["kwargs"]["conninfo"]
    assert captured_pool_args["kwargs"]["open"] is False
    assert captured_pool_args["kwargs"]["kwargs"] == {
        "autocommit": True,
        "row_factory": dict_row,
        "prepare_threshold": 0,
    }
    assert captured_pool_args["saver_pool"] is fake_pool
    fake_pool.open.assert_awaited_once()
    fake_checkpointer.setup.assert_awaited_once()
    assert any("pg_advisory_lock" in s for s in advisory_sql)
    assert any("pg_advisory_unlock" in s for s in advisory_sql)


async def test_create_db_engine_configures_expire_on_commit_false(
    test_settings: Settings,
) -> None:
    engine, session_factory = create_db_engine(test_settings.sqlalchemy_database_uri)
    try:
        assert session_factory.kw["expire_on_commit"] is False
    finally:
        await engine.dispose()


@pytest.mark.skipif(
    not os.getenv("CROWBAR_TEST_DATABASE_URL"),
    reason="CROWBAR_TEST_DATABASE_URL not set",
)
async def test_live_postgres_alembic_and_checkpointer_integration() -> None:
    from alembic import command
    from alembic.autogenerate import compare_metadata
    from alembic.config import Config
    from alembic.migration import MigrationContext
    from sqlalchemy.exc import IntegrityError

    db_url = os.environ["CROWBAR_TEST_DATABASE_URL"]
    settings = Settings(
        _env_file=None,
        database_url=db_url,
        crowbar_dev_bypass_auth=True,
    )

    alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", settings.sqlalchemy_database_uri)
    command.upgrade(alembic_cfg, "head")

    pool, _checkpointer = await create_checkpointer(settings.psycopg_conninfo)
    engine, session_factory = create_db_engine(settings.sqlalchemy_database_uri)
    try:
        spec = importlib.util.spec_from_file_location("crowbar_alembic_env", ALEMBIC_ENV_PATH)
        assert spec is not None and spec.loader is not None
        env_module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(env_module)

        def _check_diff(sync_conn: Any) -> list[Any]:
            mc = MigrationContext.configure(
                sync_conn,
                opts={"include_object": env_module.include_object},
            )
            return compare_metadata(mc, Base.metadata)

        async with engine.connect() as conn:
            diffs = await conn.run_sync(_check_diff)
            assert diffs == []

        async with session_factory() as session:
            bad_repo = Repository(
                owner="acme",
                name="private-repo",
                full_name=f"acme/private-{uuid.uuid4().hex[:8]}",
                repo_url="https://github.com/acme/private-repo.git",
                is_private=True,
                github_connection_id=None,
            )
            session.add(bad_repo)
            with pytest.raises(IntegrityError):
                await session.commit()
            await session.rollback()

            conn_row = GitHubConnection(
                name=f"conn-{uuid.uuid4().hex[:8]}",
                auth_type="pat",
                github_login="octocat",
                scopes=["repo"],
                token_hint="ghp_...abcd",
                encrypted_token="encrypted",
            )
            session.add(conn_row)
            await session.flush()

            repo = Repository(
                owner="acme",
                name="app",
                full_name=f"acme/app-{uuid.uuid4().hex[:8]}",
                repo_url="https://github.com/acme/app.git",
                is_private=True,
                github_connection_id=conn_row.id,
            )
            session.add(repo)
            await session.flush()

            run = Run(repository_id=repo.id, branch="main", status=RunState.QUEUED)
            session.add(run)
            await session.commit()

            await transition_run_state(session, run.id, RunState.CLONING)
            await transition_run_state(session, run.id, RunState.AUDITING)
            await transition_run_state(session, run.id, RunState.COMPLETED)
            assert run.status == RunState.COMPLETED
    finally:
        await engine.dispose()
        await pool.close()


class _RecoveryStore:
    def __init__(self) -> None:
        self.connections: dict[uuid.UUID, GitHubConnection] = {}
        self.repositories: dict[uuid.UUID, Repository] = {}
        self.runs: dict[uuid.UUID, Run] = {}
        self.events: list[Any] = []
        self._next_event_id = 1


class _RecoverySession:
    def __init__(self, store: _RecoveryStore) -> None:
        self._store = store
        self._pending: list[Any] = []

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *args: object) -> None:
        return None

    def add(self, obj: Any) -> None:
        from crowbar.db.models import RunEvent

        if isinstance(obj, RunEvent) and getattr(obj, "id", None) is None:
            obj.id = self._store._next_event_id
            self._store._next_event_id += 1
        if getattr(obj, "created_at", None) is None:
            obj.created_at = datetime.now(UTC)
        self._pending.append(obj)

    async def flush(self) -> None:
        return None

    async def commit(self) -> None:
        from crowbar.db.models import RunEvent

        for obj in self._pending:
            if isinstance(obj, RunEvent):
                self._store.events.append(obj)
        self._pending.clear()

    async def refresh(self, obj: Any) -> None:
        return None

    async def execute(self, stmt: Any) -> Any:
        sql_text = str(stmt)
        params = stmt.compile().params

        if sql_text.startswith("UPDATE runs") and "RETURNING" in sql_text:
            run_id = next(v for k, v in params.items() if "id" in k)
            run = self._store.runs[run_id]
            run.last_event_seq += 1
            return _FakeScalarResult(run.last_event_seq)

        if sql_text.startswith("UPDATE runs"):
            return _FakeScalarResult(None)

        if "JOIN repositories" in sql_text:
            run_id = next(iter(params.values()))
            run = self._store.runs.get(run_id)
            if run is None:
                return _FakeScalarResult(None)
            repo = self._store.repositories[run.repository_id]
            conn = (
                self._store.connections.get(repo.github_connection_id)
                if repo.github_connection_id
                else None
            )

            class _JoinResult:
                def one_or_none(self) -> tuple[Run, Repository, GitHubConnection | None] | None:
                    return (run, repo, conn)

            return _JoinResult()

        if "FROM runs" in sql_text and "runs.heartbeat_at <" in sql_text:
            stale_runs = [
                r
                for r in self._store.runs.values()
                if r.status in {RunState.CLONING, RunState.AUDITING}
                and (r.heartbeat_at is None or r.heartbeat_at < params["heartbeat_at_1"])
            ]

            class _AllResult:
                def scalars(self) -> _AllResult:
                    return self

                def all(self) -> list[Run]:
                    return stale_runs

            return _AllResult()

        if "FROM runs" in sql_text:
            run_id = next(iter(params.values()))
            return _FakeScalarResult(self._store.runs.get(run_id))

        return _FakeScalarResult(None)


async def test_phase1_pipeline_completes_and_scrubs_failures(
    tmp_path: Path,
    test_settings: Settings,
) -> None:
    from langgraph.checkpoint.memory import MemorySaver

    from crowbar.orchestrator.tasks import run_execution_pipeline
    from crowbar.security.crypto import TokenVault
    from crowbar.security.scrubber import SecretScrubber
    from crowbar.services.git_ops import CloneResult
    from crowbar.services.workspace import WorkspaceManager

    store = _RecoveryStore()
    vault = TokenVault(test_settings.effective_encryption_key)
    fake_pat = "ghp_PipelineFailureSecretToken123456"
    conn = GitHubConnection(
        id=uuid.uuid4(),
        name="priv",
        auth_type="pat",
        github_login="octocat",
        scopes=["repo"],
        token_hint="ghp_...3456",
        encrypted_token=vault.encrypt(fake_pat),
    )
    repo = Repository(
        id=uuid.uuid4(),
        owner="acme",
        name="legacy-py",
        full_name="acme/legacy-py",
        repo_url="https://github.com/acme/legacy-py.git",
        default_branch="main",
        is_private=True,
        github_connection_id=conn.id,
    )
    run = Run(
        id=uuid.uuid4(),
        repository_id=repo.id,
        branch="main",
        status=RunState.QUEUED,
        phase_scope="foundation",
        last_event_seq=0,
    )
    store.connections[conn.id] = conn
    store.repositories[repo.id] = repo
    store.runs[run.id] = run

    def _session_factory() -> _RecoverySession:
        return _RecoverySession(store)

    ws = WorkspaceManager(tmp_path / "workspaces")
    scrubber = SecretScrubber()
    checkpointer = MemorySaver()
    expected_sha = "b" * 40

    async def _fake_clone(
        *,
        repo_url: str,
        branch: str,
        dest_dir: Path,
        token: str | None,
        scrubber: SecretScrubber,
        allow_local_test_path: bool = False,
    ) -> CloneResult:
        assert token == fake_pat
        dest_dir.mkdir(parents=True, exist_ok=True)
        (dest_dir / ".git").mkdir(exist_ok=True)
        (dest_dir / "requirements.txt").write_text("requests==2.25.0\n", encoding="utf-8")
        (dest_dir / "app.py").write_text("print('legacy')\n", encoding="utf-8")
        return CloneResult(
            base_commit_sha=expected_sha,
            branch=branch,
            file_count=2,
            python_file_count=1,
        )

    await run_execution_pipeline(
        str(run.id),
        session_factory=_session_factory,  # type: ignore[arg-type]
        checkpointer=checkpointer,
        valkey=None,
        vault=vault,
        scrubber=scrubber,
        workspace_manager=ws,
        clone_fn=_fake_clone,
        heartbeat_interval_seconds=60.0,
    )

    assert run.status == RunState.COMPLETED
    assert run.base_commit_sha == expected_sha
    assert run.inventory_summary_json is not None
    assert run.inventory_summary_json["manifests_detected"] == ["requirements.txt"]
    assert any(ev.event_type == "run_completed" and ev.is_terminal for ev in store.events)

    # Now verify failing clone scrubs PAT from error_summary and run_events.
    fail_run = Run(
        id=uuid.uuid4(),
        repository_id=repo.id,
        branch="main",
        status=RunState.QUEUED,
        phase_scope="foundation",
        last_event_seq=0,
    )
    store.runs[fail_run.id] = fail_run

    async def _failing_clone(**kwargs: Any) -> CloneResult:
        raise RuntimeError(f"fatal: Authentication failed for https://{fake_pat}@github.com/a/b.git")

    with pytest.raises(RuntimeError):
        await run_execution_pipeline(
            str(fail_run.id),
            session_factory=_session_factory,  # type: ignore[arg-type]
            checkpointer=MemorySaver(),
            valkey=None,
            vault=vault,
            scrubber=SecretScrubber(),
            workspace_manager=ws,
            clone_fn=_failing_clone,
            heartbeat_interval_seconds=60.0,
        )

    assert fail_run.status == RunState.FAILED
    assert fail_run.error_summary is not None
    assert fake_pat not in fail_run.error_summary
    assert all(fake_pat not in ev.message for ev in store.events)


async def test_reconcile_orphaned_runs_requeues_partial_and_resumes_checkpoint(
    tmp_path: Path,
    test_settings: Settings,
) -> None:
    from langgraph.checkpoint.memory import MemorySaver

    from crowbar.orchestrator.broker import reconcile_orphaned_runs
    from crowbar.orchestrator.graph import build_phase1_graph
    from crowbar.security.crypto import TokenVault
    from crowbar.security.scrubber import SecretScrubber
    from crowbar.services.git_ops import CloneResult
    from crowbar.services.workspace import WorkspaceManager

    store = _RecoveryStore()
    repo = Repository(
        id=uuid.uuid4(),
        owner="acme",
        name="app",
        full_name="acme/app",
        repo_url="https://github.com/acme/app.git",
        default_branch="main",
        is_private=False,
    )
    store.repositories[repo.id] = repo

    stale_ts = datetime.now(UTC) - timedelta(minutes=5)

    # Orphan 1: crashed during CLONING before base_commit_sha was pinned.
    orphan_clone = Run(
        id=uuid.uuid4(),
        repository_id=repo.id,
        branch="main",
        status=RunState.CLONING,
        base_commit_sha=None,
        heartbeat_at=stale_ts,
        last_event_seq=0,
    )
    # Orphan 2: crashed post-clone with base_commit_sha pinned and .git dir intact.
    orphan_audit = Run(
        id=uuid.uuid4(),
        repository_id=repo.id,
        branch="main",
        status=RunState.AUDITING,
        base_commit_sha="c" * 40,
        heartbeat_at=stale_ts,
        last_event_seq=0,
    )
    store.runs[orphan_clone.id] = orphan_clone
    store.runs[orphan_audit.id] = orphan_audit

    ws = WorkspaceManager(tmp_path / "workspaces")
    partial_repo = ws.repo_dir(orphan_clone.id)
    partial_repo.mkdir(parents=True)
    (partial_repo / "partial.tmp").write_text("junk", encoding="utf-8")

    cloned_repo = ws.repo_dir(orphan_audit.id)
    (cloned_repo / ".git").mkdir(parents=True)
    (cloned_repo / "pyproject.toml").write_text("[project]\nname='x'\n", encoding="utf-8")

    enqueued: list[str] = []

    async def _enqueue(rid: str) -> None:
        enqueued.append(rid)

    def _session_factory() -> _RecoverySession:
        return _RecoverySession(store)

    scrubber = SecretScrubber()
    recovered = await reconcile_orphaned_runs(
        session_factory=_session_factory,  # type: ignore[arg-type]
        valkey=None,
        scrubber=scrubber,
        workspace_manager=ws,
        enqueue_fn=_enqueue,
        stale_after_seconds=30,
    )

    assert set(recovered) == {str(orphan_clone.id), str(orphan_audit.id)}
    assert set(enqueued) == {str(orphan_clone.id), str(orphan_audit.id)}
    assert orphan_clone.status == RunState.QUEUED
    assert not partial_repo.exists()
    assert orphan_audit.resumed_from_checkpoint is True
    assert any(
        ev.run_id == orphan_audit.id and ev.event_type == "run_resumed"
        for ev in store.events
    )

    # Verify LangGraph checkpoint resumes without re-running clone_node when interrupted before inventory_audit_node.
    checkpointer = MemorySaver()
    clone_calls = 0

    async def _counting_clone(**kwargs: Any) -> CloneResult:
        nonlocal clone_calls
        clone_calls += 1
        return CloneResult(
            base_commit_sha="c" * 40,
            branch="main",
            file_count=1,
            python_file_count=0,
        )

    graph = build_phase1_graph(
        checkpointer=checkpointer,
        session_factory=_session_factory,  # type: ignore[arg-type]
        valkey=None,
        scrubber=scrubber,
        workspace_manager=ws,
        clone_fn=_counting_clone,
    )
    cfg = {"configurable": {"thread_id": str(orphan_audit.id)}}
    # Simulate checkpoint saved right after clone_node by interrupting before inventory_audit_node.
    graph_interrupted = build_phase1_graph(
        checkpointer=checkpointer,
        session_factory=_session_factory,  # type: ignore[arg-type]
        valkey=None,
        scrubber=scrubber,
        workspace_manager=ws,
        clone_fn=_counting_clone,
    )
    # Seed initial state through clone_node only via update_state or astream interrupt_before
    _ = TokenVault(test_settings.effective_encryption_key)
    await graph_interrupted.ainvoke(
        {
            "run_id": str(orphan_audit.id),
            "repo_url": repo.repo_url,
            "branch": "main",
            "token": None,
            "allow_local_test_path": False,
        },
        config=cfg,
        interrupt_before=["inventory_audit_node"],
    )
    assert clone_calls == 1
    await graph.ainvoke(None, config=cfg)
    assert clone_calls == 1
    assert orphan_audit.status == RunState.COMPLETED
