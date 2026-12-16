---
phase: 01-control-plane-foundation-auth-durable-state-machine
plan: 02
subsystem: database-and-fsm
tags: [sqlalchemy, alembic, psycopg, langgraph, fsm, postgres]
requires:
  - phase: 01-01
    provides: Control plane settings (sqlalchemy_database_uri, psycopg_conninfo) and uv venv
provides:
  - 14-state RunState enum and ALLOWED_TRANSITIONS row-locked FSM guard
  - SQLAlchemy async ORM models (github_connections, repositories, runs, run_events)
  - AsyncPostgresSaver pool factory with autocommit=True, row_factory=dict_row, prepare_threshold=0
  - Alembic async env.py with include_object excluding LangGraph checkpoint tables and 0001_initial_schema
affects: [01-04, phase-02]
tech-stack:
  added: [greenlet]
  patterns: [select-for-update-fsm, dual-dsn-pool-split, alembic-include-object-exclusion]
key-files:
  created:
    - backend/src/crowbar/db/__init__.py
    - backend/src/crowbar/db/models.py
    - backend/src/crowbar/db/session.py
    - backend/src/crowbar/orchestrator/__init__.py
    - backend/src/crowbar/orchestrator/fsm.py
    - backend/alembic.ini
    - backend/alembic/env.py
    - backend/alembic/script.py.mako
    - backend/alembic/versions/0001_initial_schema.py
    - backend/tests/test_state_machine_and_recovery.py
  modified:
    - backend/pyproject.toml
    - backend/uv.lock
    - backend/Dockerfile
key-decisions:
  - "Added sqlalchemy[asyncio] extra (greenlet 3.5.6) to backend/pyproject.toml so SQLAlchemy async engine works cleanly."
  - "Guarded alembic/env.py against missing alembic.context.config when loaded directly via importlib in unit tests."
patterns-established:
  - "FSM Guard: transition_run_state locks Run via SELECT ... FOR UPDATE before validating ALLOWED_TRANSITIONS."
  - "LangGraph Coexistence: include_object excludes checkpoints, checkpoint_blobs, checkpoint_writes, checkpoint_migrations."
requirements-completed: [PLAN-01]
duration: 10min
completed: 2026-12-16
---

# Phase 1 Plan 02: PostgreSQL Schema, 14-State FSM & AsyncPostgresSaver Summary

**Implemented the 14-state `RunState` FSM with `SELECT ... FOR UPDATE` row locking, async SQLAlchemy domain models, `AsyncPostgresSaver` connection pool setup, and Alembic `include_object` isolation.**

## Accomplishments
- Created `db/models.py` (`GitHubConnection`, `Repository`, `Run`, `RunEvent`, `RunState` 14-state enum) and `0001_initial_schema.py` migration with `(run_id, seq)` uniqueness and private-repo connection check constraint.
- Created `orchestrator/fsm.py` enforcing `ALLOWED_TRANSITIONS`, `ACTIVE_RUN_STATES`, `TERMINAL_RUN_STATES`, and row-locked `transition_run_state`.
- Created `db/session.py` (`create_db_engine`, `create_checkpointer`) enforcing libpq DSN (`postgresql://...`) with `autocommit=True`, `row_factory=dict_row`, `prepare_threshold=0`.
- Configured `alembic/env.py` excluding LangGraph's 4 checkpoint tables and copied `alembic.ini` + `alembic/` into `backend/Dockerfile`.

## Deviations from Plan
- Added `[asyncio]` extra to `sqlalchemy` in `backend/pyproject.toml` (`sqlalchemy[asyncio]>=2.1.10`) so `greenlet==3.5.6` is installed for SQLAlchemy async engine support.
- Added `getattr(context, "config", None)` guard in `backend/alembic/env.py` so `test_alembic_env_include_object_excludes_langgraph_tables` can import `env.py` directly outside the Alembic CLI context.

## Verification
- `.\backend\.venv\Scripts\alembic.exe heads` -> `0001_initial_schema (head)`
- `.\backend\.venv\Scripts\python.exe -m pytest tests\test_state_machine_and_recovery.py -v` -> `8 passed, 1 skipped` (`test_live_postgres_alembic_and_checkpointer_integration` skipped when `CROWBAR_TEST_DATABASE_URL` is unset)
- `.\backend\.venv\Scripts\ruff.exe check src tests alembic` -> `All checks passed!`
