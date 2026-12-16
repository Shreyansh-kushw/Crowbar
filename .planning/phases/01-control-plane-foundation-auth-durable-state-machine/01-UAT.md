---
phase: 01-control-plane-foundation-auth-durable-state-machine
status: passed
started: 2026-12-16T22:55:00+05:30
updated: 2026-12-16T23:10:00+05:30
completed: 2026-12-16T23:10:00+05:30
passed: 5
total: 5
---

# Phase 1 UAT: Control Plane Foundation, Auth & Durable State Machine

## Environment
- Stack: 6-service `compose.yaml` (`web`, `api`, `worker`, `postgres:18.7-alpine`, `valkey/valkey:9.2.2-alpine`, `tecnativa/docker-socket-proxy`)
- Dashboard URL: `http://localhost:3000`
- Auth Mode: `passphrase` (with optional GitHub OAuth if configured)

## Live Compose Issues Caught & Fixed During UAT
1. **`backend/Dockerfile` base image:** Replaced unavailable `ghcr.io/astral-sh/uv:0.10.2-python3.14-bookworm-slim` with `python:3.14-slim-bookworm` + `COPY --from=ghcr.io/astral-sh/uv:0.10.2 /uv /uvx /bin/` (commit `265cf54`).
2. **`compose.yaml` PostgreSQL 18 volume path:** Updated `pg_data:/var/lib/postgresql/data` → `pg_data:/var/lib/postgresql` per PostgreSQL 18 container layout requirements (commit `265cf54`).
3. **Concurrent `AsyncPostgresSaver.setup()` race:** Serialized `checkpointer.setup()` with `pg_advisory_lock(7421983)` in `backend/src/crowbar/db/session.py` and ordered `worker` `depends_on: api: condition: service_healthy` in `compose.yaml` so cold starts succeed on the first boot (commit `17e948f`).

## Tests

### 1. Stack Boot, Redirect & Login Flow
- **Expected:** `http://localhost:3000/` redirects to `/repositories` (or `/login` when unauthenticated), `/login` accepts `CROWBAR_ADMIN_PASSPHRASE`, sets `HttpOnly` `crowbar_session` + `crowbar_csrf` cookies, and lands on `/repositories` with the persistent left sidebar (`Repositories`, `Runs`, `Connections`, `System Health`).
- **Result:** pass

### 2. System Health Readiness View (`/health`)
- **Expected:** Navigating to **System Health** (`/health`) queries `/api/proxy/health` -> FastAPI `/api/v1/health` and displays green status cards for `Control Plane API` (`ok`), `PostgreSQL 18` (`ok`), `Valkey 9` (`ok`), `Workspace Volume` (`writable`), and `Auth Mode` (`passphrase`).
- **Result:** pass

### 3. Encrypted Connections Vault (`/connections`)
- **Expected:** Adding a GitHub PAT (or using OAuth if configured) validates via GitHub, saves encrypted in PostgreSQL, and displays **only** connection name, login, scopes, `verified_at`, and masked `token_hint` (e.g., `ghp_...abcd`) — never the raw token. Re-verify and Delete work cleanly.
- **Result:** pass

### 4. Repository Onboarding & Trigger Run (`/repositories`)
- **Expected:** Opening **Connect Repository** (`ConnectRepoDrawer`) lets you pick from a connected GitHub account or paste a public/private `owner/repo` URL, save it, open `/repositories/<id>`, and click **Trigger Run** to navigate to `/runs/<run_id>` with `Run History` recording the run.
- **Result:** pass

### 5. Live Redacted SSE Logs, `base_commit_sha` & Replay (`/runs/[id]`)
- **Expected:** `/runs/<id>` shows `StageStepper` advancing `QUEUED -> CLONING -> AUDITING -> COMPLETED`, pins an immutable `base_commit_sha` (with zero credentials in workspace `.git/config`), streams redacted logs in `LogTerminal` (`Live` -> `Ended`), and survives page reload or `docker compose restart worker` without duplicate or missing log lines.
- **Result:** pass
- **Observed live evidence:** Run `b8b19433-ebe2-4afe-9968-eacb43050999` cloned `https://github.com/Shreyansh-kushw/Gestrude.git`, pinned `base_commit_sha=89a819c11b2e6450c8402323f75b2b0a491d27ca`, emitted 4 events (`last_event_seq=4`), reached `COMPLETED`, and `.git/config` contained zero embedded credentials.
