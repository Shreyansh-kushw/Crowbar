# Phase 1: Control Plane Foundation, Auth & Durable State Machine - Context

**Gathered:** 2026-12-16
**Status:** Ready for planning
**Mode:** Autonomous defaults (user delegated Phase 1 gray-area decisions)

<domain>
## Phase Boundary

Deliver the self-hosted Crowbar control plane foundation so an internal engineering team can connect public and private GitHub repositories securely via OAuth or PAT, trigger durable background modernization runs pinned to an immutable `base_commit_sha` via host-side `GIT_ASKPASS` shallow cloning, inspect historical runs per repository, and stream live secret-scrubbed stage progress and logs over SSE across server/worker restarts.

Static AST/manifest auditing, hybrid doc retrieval, and the `AWAITING_APPROVAL` plan-review UI belong to Phase 2. Docker sandbox test execution belongs to Phase 3.

</domain>

<decisions>
## Implementation Decisions

### Dashboard Access, GitHub Auth & Token Vault
- **Single-team self-hosted session model (BFF + `PyJWT`):** Next.js App Router acts as the Backend-for-Frontend (BFF) issuing an `HttpOnly`, `SameSite=Lax`, CSRF-protected session cookie signed with `PyJWT`. Raw GitHub tokens are never exposed to browser JS, `localStorage`, or non-BFF client responses.
- **Dual onboarding (OAuth optional, PAT always available):**
  - When `GITHUB_OAUTH_CLIENT_ID` and `GITHUB_OAUTH_CLIENT_SECRET` are configured, support GitHub OAuth Authorization Code sign-in via the Next.js BFF.
  - When OAuth env vars are absent (common for quick local/internal deployments), authenticate dashboard access with a configurable `CROWBAR_ADMIN_PASSPHRASE` (with an explicit `CROWBAR_DEV_BYPASS_AUTH=true` option strictly for local loopback dev) so PAT-based setups work out of the box.
- **Named GitHub Connections vault:** Store encrypted OAuth tokens and PATs in PostgreSQL (`github_connections` table) using `cryptography` Fernet/AES-GCM keyed by `CROWBAR_ENCRYPTION_KEY` (API/worker startup fails fast if key is missing outside explicit local dev mode). Validate every connection via `githubkit` on save, storing only masked hints (`ghp_...abcd`), GitHub login, and granted scopes.
- **Public & private repo connection:** Public repositories may be connected without credentials (anonymous clone) or with a connection; private repositories require binding to a valid encrypted `github_connection_id`.

### Durable Run State Machine & Phase 1 Execution Scope
- **Full v1 FSM & LangGraph `AsyncPostgresSaver` schema from day one:** Define the complete `RunState` enum (`QUEUED`, `CLONING`, `AUDITING`, `PLANNING`, `AWAITING_APPROVAL`, `PREPARING_SANDBOX`, `BASELINE_TESTING`, `MIGRATING`, `VERIFYING`, `PUBLISHING_PR`, `COMPLETED`, `COMPLETED_WITH_TEST_WARNINGS`, `FAILED`, `CANCELLED`) with an explicit `ALLOWED_TRANSITIONS` guard in Python and PostgreSQL.
- **LangGraph + Taskiq split:** FastAPI persists the `Run` row (`QUEUED`) and enqueues a Taskiq job on Valkey (`taskiq-redis` + `taskiq-fastapi`). The Taskiq worker executes a LangGraph graph (`thread_id = str(run.id)`) backed by `AsyncPostgresSaver` (`psycopg` v3) so graph state survives worker restarts.
- **Phase 1 end-to-end pipeline scope:** Until Phase 2 implements real static auditing and `interrupt()` approval gating, a Phase 1 run executes:
  1. `QUEUED` -> `CLONING`: Host-side shallow clone (`git clone --depth 1 --branch <branch>`) pinned to resolved `base_commit_sha = git rev-parse HEAD` persisted on the `Run` record.
  2. `CLONING` -> `AUDITING`: A Phase 1 control-plane verification/inventory node (checkpointed in LangGraph, scanning basic workspace file/manifest presence read-only and emitting structured stage telemetry) that concludes cleanly in `COMPLETED` (`phase_scope="foundation"`). Phase 2 will replace this stub node with full static AST/CVE/docs auditing and `interrupt()` to `AWAITING_APPROVAL`.
- **Restart recovery:** On worker startup, reconcile any orphaned active runs (`CLONING`, `AUDITING`, etc. whose worker heartbeat expired or whose Taskiq execution was interrupted) by resuming from the last `AsyncPostgresSaver` checkpoint (or re-enqueuing idempotently if interrupted before clone completion, resetting clean workspace dir on retry).

### Host-Side Shallow Clone & Credential Isolation
- **Ephemeral `GIT_ASKPASS` only:** Host-side `git clone` (and `git ls-remote` pre-flight validation) runs in a subprocess using an ephemeral `0700` helper script via `GIT_ASKPASS` + `GIT_TERMINAL_PROMPT=0` cleaned up in a `finally` block. Never embed tokens in remote URLs (`https://token@github.com/...`) and never write credentials into `.git/config`.
- **Post-clone verification invariant:** After every clone, verify `.git/config` remote URLs contain no `@` credential material and record `base_commit_sha` immutably on the `Run`.
- **Workspace storage & cleanup:** Store workspaces at `${CROWBAR_WORKSPACE_DIR}/runs/{run_id}/repo` with deterministic cleanup on run deletion and a configurable TTL pruner helper (`CROWBAR_WORKSPACE_TTL_HOURS`) that prunes old workspace directories without deleting PostgreSQL `runs` or `run_events` history.

### Secret Scrubbing & Real-Time SSE Telemetry
- **Centralized `SecretScrubber` before persistence or streaming:** Scrub all subprocess stdout/stderr, exception tracebacks, and structured log messages before storing in PostgreSQL or publishing to Valkey. Redact GitHub token prefixes (`ghp_`, `github_pat_`, `gho_`, `ghu_`, `ghs_`), LLM key prefixes (`sk-`, `sk-ant-`), HTTP `Authorization: Bearer ...` / `Basic ...` headers, `x-access-token:...`, URL userinfo (`https://user:pass@`), and any active registered secret values in memory using deterministic placeholders (`[REDACTED:github_token]`, `[REDACTED:api_key]`, `[REDACTED:credential]`).
- **Ordered PostgreSQL + Valkey SSE architecture with `Last-Event-ID` replay:**
  - Persist every emitted event/log entry in PostgreSQL (`run_events` table with monotonic per-run `seq` integer) and publish the same serialized event to Valkey Pub/Sub (`crowbar:run:{run_id}:events`).
  - FastAPI's native `fastapi.sse.EventSourceResponse` endpoint (`GET /api/runs/{run_id}/events`) accepts `Last-Event-ID` (or `?after_seq=`), replays persisted PostgreSQL rows where `seq > after_seq`, then streams live Valkey Pub/Sub events deduplicated by `seq` with 15s keepalive heartbeats.
  - Next.js BFF proxies the SSE stream with response buffering disabled (`X-Accel-Buffering: no`, `Cache-Control: no-cache`) so browser `EventSource` reconnects seamlessly across API or worker restarts with zero lost or duplicated lines.

### Self-Hosted Dashboard Shell UX & Compose Topology
- **Compose baseline (`compose.yaml`):** Orchestrate `web` (Next.js standalone), `api` (FastAPI), `worker` (Taskiq + LangGraph), `postgres` (`postgres:18.7-alpine`), `valkey` (`valkey/valkey:9.2.2-alpine`), and `docker-socket-proxy` (`tecnativa/docker-socket-proxy` scoped to container/image/network/exec APIs, ready for Phase 3, with `api`/`web` never mounted to Docker socket).
- **Dashboard navigation & core views:**
  - Persistent left sidebar (`Repositories`, `Runs`, `Connections`, `System Health`).
  - **Connections page:** OAuth status + PAT manager (add, verify via `githubkit`, inspect masked hint & scopes, delete).
  - **Repositories list & Connect Repo drawer:** Search/select from connected GitHub repos or paste any public/private `owner/repo` URL, select default branch, and persist repo record.
  - **Repository detail page:** Repo header, "Trigger Run" button (with optional branch input), and paginated Run History table (`run_id`, status pill, branch, pinned `base_commit_sha`, duration, created time).
  - **Run detail page:** Stage progress stepper (highlighting current/completed stages and cleanly indicating upcoming Phase 2+ capabilities), run metadata bar (`base_commit_sha`, clone stats, restart-resume badge), and a live redacted SSE log terminal (connection state badge `Live` / `Reconnecting` / `Ended`, auto-scroll toggle, level filter, copy logs).

</decisions>

<specifics>
## Specific Ideas

- Pinning `base_commit_sha` during `CLONING` and verifying `.git/config` has zero embedded credentials should have dedicated automated integration/regression tests (including a deliberately failing private-clone credential test asserting redacted error logs).
- Provide a clean local development workflow (`uv` for backend/worker + `npm run dev` for Next.js alongside Dockerized `postgres` + `valkey`) in addition to full `compose.yaml` production startup.
- Keep `CROWBAR_` environment variables documented in a `.env.example` with safe placeholder defaults and explicit key generation helper (`Fernet.generate_key()` / JWT secret).

</specifics>

<deferred>
## Deferred Ideas

- Static dependency manifest parsing (`requirements.txt`, `pyproject.toml`, `setup.py` AST), `pip-audit`, PyPI/Context7 doc grounding, and `AWAITING_APPROVAL` selective plan toggling — Phase 2.
- Docker sandbox container execution (`uv` wheel build -> `network_mode="none"` test runs) and legacy baseline characterization tests — Phase 3.
- Stage 2 worktree migration engine (`ruff`, `libcst`, LLM splicing, `basedpyright`) — Phase 4.
- Final verification integrity gate, side-by-side diff viewer, and GitHub PR publishing — Phase 5.

</deferred>

---

*Phase: 01-control-plane-foundation-auth-durable-state-machine*
*Context gathered: 2026-12-16*
