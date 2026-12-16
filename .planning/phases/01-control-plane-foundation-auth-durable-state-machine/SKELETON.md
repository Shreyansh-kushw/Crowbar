# Walking Skeleton: Crowbar Control Plane (Phase 1)

**Phase:** `01-control-plane-foundation-auth-durable-state-machine`
**Mode:** `mvp` (Greenfield Phase 1 Walking Skeleton + Tracer-First)

## User Story

> **As a** self-hosted developer team, **I want to** connect public and private GitHub repositories securely from a dashboard and trigger durable, restart-safe background runs with live redacted progress streaming, **so that** we have a trustworthy foundation for automated legacy Python modernization.

## Walking Skeleton Slice (End-to-End Spine)

Before expanding full dashboard management views and edge-case polish, Phase 1 proves one complete, production-quality vertical spine across all six Compose services:

```
Browser (User)
  │  HttpOnly crowbar_session cookie + X-Crowbar-CSRF header
  ▼
web (Next.js 16.5.1 standalone BFF, :3000)
  │  /api/auth/* (passphrase / OAuth) | /api/proxy/* | /api/runs/[id]/events (X-Accel-Buffering: no)
  ▼
api (FastAPI 0.168.0, :8000)
  ├─► postgres:18.7-alpine (App tables via Alembic + LangGraph checkpoints via AsyncPostgresSaver)
  └─► valkey:9.2.2-alpine (Taskiq RedisStreamBroker Streams + Pub/Sub crowbar:run:{id}:events)
        │
        ▼
worker (Taskiq + LangGraph 1.3.2)
  ├─► Startup reconciliation (@broker.on_event(WORKER_STARTUP))
  ├─► Node 1: clone_node (ephemeral GIT_ASKPASS -> shallow clone -> base_commit_sha -> .git/config check)
  ├─► Node 2: inventory_audit_node (Phase 1 read-only file/manifest scan -> COMPLETED, phase_scope="foundation")
  └─► sandbox-control network (isolated) ──► tecnativa/docker-socket-proxy (ready for Phase 3; api/web excluded)
```

## Architectural Decisions Established for Later Phases

| Layer | Locked Choice | Invariant / Boundary | Later-Phase Extension Hook |
|-------|---------------|----------------------|----------------------------|
| **Control Plane Package** | `uv`-managed Python `3.14` (`backend/`) shared by `api` and `worker` | Fail-fast startup if `CROWBAR_ENCRYPTION_KEY` is missing outside `CROWBAR_DEV_BYPASS_AUTH=true`. | Phases 2–5 add `analyzer/`, `docs_retriever/`, `sandbox/`, `migration_engine/`, `pr_publisher/` inside `crowbar/`. |
| **PostgreSQL & Checkpointing** | `postgres:18.7-alpine`, SQLAlchemy async (`postgresql+psycopg://`), `psycopg_pool.AsyncConnectionPool` (`postgresql://`, `autocommit=True`, `row_factory=dict_row`, `prepare_threshold=0`), `AsyncPostgresSaver` | `alembic/env.py` `include_object` MUST exclude `checkpoints`, `checkpoint_blobs`, `checkpoint_writes`, `checkpoint_migrations`. Full 14-state `RunState` enum & `ALLOWED_TRANSITIONS` enforced from day one. | Phase 2 adds `audit_findings` & `upgrade_plans` tables and enables LangGraph `interrupt()` -> `AWAITING_APPROVAL`. |
| **Background Queue & Recovery** | `valkey/valkey:9.2.2-alpine` + Taskiq `RedisStreamBroker` (`idle_timeout=600_000`) | FastAPI `lifespan` guards `broker.startup()` with `if not broker.is_worker_process:`. Active tasks update `runs.heartbeat_at` every 10s; `WORKER_STARTUP` reconciles orphaned runs cleanly. | Phases 2–5 plug additional LangGraph nodes into the same `thread_id = str(run.id)` checkpointed graph. |
| **Credential Vault & Git Isolation** | `cryptography.fernet.MultiFernet` (`github_connections` table) + `githubkit` (`0.18.0`) + ephemeral `GIT_ASKPASS` | Raw tokens never leave Python control plane. `git` runs with `-c credential.helper=`, `GIT_TERMINAL_PROMPT=0`, `GIT_CONFIG_NOSYSTEM=1`, `--` separator, HTTPS-only URL + safe branch regexes, post-clone `.git/config` `@`/token assertion, and `base_commit_sha` pinning. | Phase 5 reuses ephemeral `GIT_ASKPASS` / `githubkit` for `crowbar/modernize-<run_id>` branch push & PR creation. |
| **Secret Scrubbing & SSE** | Centralized `SecretScrubber` + atomic PG `runs.last_event_seq` + Valkey Pub/Sub + `fastapi.sse.EventSourceResponse` | Scrubbing runs before DB insert, Valkey publish, or logger output. SSE subscribes to Valkey **before** querying PG `run_events`, deduplicates on `seq <= high_water_seq`, honors `Last-Event-ID` / `?after_seq=`, and emits 15s `: heartbeat`. | Phases 2–5 emit structured stage/sandbox/migration logs through the same `emit_run_event()` pipeline. |
| **Web BFF & Auth** | Next.js `16.5.1` (`output: "standalone"`), React `19.3.1`, Tailwind CSS `v4`, `shadcn/ui`, `@tanstack/react-query` | `PyJWT` `HS256` session stored in `HttpOnly`, `SameSite=Lax` cookie (`CROWBAR_COOKIE_SECURE`), double-submit `X-Crowbar-CSRF` + `Origin`/`Host` check, OAuth `crowbar_oauth_state` nonce, `await context.params`/`cookies()`/`headers()`, SSE proxy with `X-Accel-Buffering: no`. | Phases 2 & 5 add interactive Audit/Plan approval UI and side-by-side Diff Viewer inside the same `AppShell`. |
| **Sandbox Boundary** | `tecnativa/docker-socket-proxy` (`CONTAINERS=1`, `IMAGES=1`, `NETWORKS=1`, `EXEC=1`, `POST=1`) on internal `sandbox-control` network | Mounted **only** to `docker-socket-proxy` and reachable **only** by `worker` (`api` and `web` never access Docker socket). | Phase 3 connects `worker` via `DOCKER_HOST=tcp://docker-socket-proxy:2375` for `network_mode="none"` sandboxes. |

## Verification Gate (Phase 1 Skeleton Complete When)

1. `docker compose config --quiet` succeeds for the 6-service topology (`web`, `api`, `worker`, `postgres`, `valkey`, `docker-socket-proxy`).
2. `uv run --directory backend pytest -v` passes all 6 Phase 1 backend test files (`test_health_tracer.py`, `test_auth_and_connections.py`, `test_git_clone_askpass.py`, `test_secret_scrubber.py`, `test_state_machine_and_recovery.py`, `test_sse_replay.py`).
3. `npm --prefix web test` (`web/tests/bff.test.ts`), `npm --prefix web exec tsc -- --noEmit`, `npm --prefix web run lint`, and `npm --prefix web run build` pass cleanly.
4. A run triggered from the dashboard shallow-clones a repo via `GIT_ASKPASS`, persists `base_commit_sha`, streams redacted SSE logs through Next.js BFF without duplicate or dropped events across reconnect, and transitions `QUEUED -> CLONING -> AUDITING -> COMPLETED`.
