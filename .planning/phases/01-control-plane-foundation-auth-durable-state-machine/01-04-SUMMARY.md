---
phase: 01-control-plane-foundation-auth-durable-state-machine
plan: 04
subsystem: api-and-durable-worker
tags: [fastapi, sse, githubkit, langgraph, taskiq, valkey, recovery]
requires:
  - phase: 01-02
    provides: SQLAlchemy models, 14-state FSM guard, AsyncPostgresSaver pool
  - phase: 01-03
    provides: TokenVault, PyJWT, SecretScrubber, GIT_ASKPASS clone, WorkspaceManager
provides:
  - Typed async GitHubService wrapping githubkit PAT verification, OAuth code exchange, and repo listing
  - Protected FastAPI routers (/api/v1/auth, /api/v1/connections, /api/v1/repos, /api/v1/runs)
  - Scrubbed atomic PG + Valkey Pub/Sub emit_run_event and race-free EventSourceResponse SSE replay endpoint
  - Checkpointed Phase 1 LangGraph graph (clone_node -> inventory_audit_node -> COMPLETED)
  - Taskiq RedisStreamBroker with WORKER_STARTUP orphaned-run reconciliation and 10s heartbeat loop
affects: [01-06, 01-07, phase-02, phase-03]
tech-stack:
  added: [redis]
  patterns: [subscribe-before-query-sse, taskiq-redis-stream-broker, langgraph-checkpoint-resume, scrubbed-global-exception-handler]
key-files:
  created:
    - backend/src/crowbar/services/github_client.py
    - backend/src/crowbar/services/telemetry.py
    - backend/src/crowbar/api/__init__.py
    - backend/src/crowbar/api/deps.py
    - backend/src/crowbar/api/auth.py
    - backend/src/crowbar/api/connections.py
    - backend/src/crowbar/api/repos.py
    - backend/src/crowbar/api/runs.py
    - backend/src/crowbar/orchestrator/graph.py
    - backend/src/crowbar/orchestrator/broker.py
    - backend/src/crowbar/orchestrator/tasks.py
    - backend/tests/test_auth_and_connections.py
    - backend/tests/test_sse_replay.py
  modified:
    - backend/src/crowbar/main.py
    - backend/tests/test_state_machine_and_recovery.py
key-decisions:
  - "Moved taskiq_fastapi.init(broker, 'crowbar.main:app') into orchestrator/broker.py and guarded broker.startup() with `if not broker.is_worker_process:` in main.py."
  - "Subscribed to Valkey Pub/Sub before querying run_events and deduplicated by `seq <= high_water` inside fastapi.sse.EventSourceResponse."
patterns-established:
  - "Telemetry Invariant: emit_run_event scrubs message/payload, increments runs.last_event_seq atomically, commits run_events, then publishes to crowbar:run:{id}:events."
  - "Crash Reconciliation: WORKER_STARTUP re-queues partial clones after workspace cleanup and resumes post-clone runs via AsyncPostgresSaver checkpoint."
requirements-completed: [AUTH-01, AUTH-03, PLAN-01, PLAN-02]
duration: 18min
completed: 2026-12-16
---

# Phase 1 Plan 04: Control Plane APIs, Replayable SSE & Durable Worker Summary

**Implemented FastAPI `/api/v1/{auth,connections,repos,runs}` routers, race-free `EventSourceResponse` SSE replay, `emit_run_event`, LangGraph `clone_node -> inventory_audit_node`, and Taskiq `RedisStreamBroker` startup recovery.**

## Accomplishments
- Implemented `GitHubService` (`githubkit`) and FastAPI routers (`auth`, `connections`, `repos`, `runs`) with Bearer `PyJWT` enforcement, `validate_branch_name` on run triggers, and live `app.state` readiness probes on `/health` + `/api/v1/health`.
- Implemented `emit_run_event` (atomic `last_event_seq`, `SecretScrubber`, PostgreSQL `run_events`, Valkey Pub/Sub) and `GET /api/v1/runs/{id}/events` (`Last-Event-ID`, `?after_seq=`, subscribe-before-query deduplication, 15s keepalive heartbeats, terminal close).
- Implemented `build_phase1_graph`, `RedisStreamBroker` (`taskiq_fastapi.init` in `broker.py`), `reconcile_orphaned_runs` on `WORKER_STARTUP`, and `execute_run_task` with 10s heartbeat loop and scrubbed `FAILED` transitions.

## Verification
- `.\backend\.venv\Scripts\ruff.exe check src tests alembic` -> **All checks passed!**
- `.\backend\.venv\Scripts\python.exe -m pytest tests\test_health_tracer.py tests\test_secret_scrubber.py tests\test_auth_and_connections.py tests\test_sse_replay.py tests\test_state_machine_and_recovery.py -v` -> **41 passed, 1 skipped** (`test_live_postgres_alembic_and_checkpointer_integration` skipped without `CROWBAR_TEST_DATABASE_URL`).
