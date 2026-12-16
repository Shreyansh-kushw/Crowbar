# Phase 1: Control Plane Foundation, Auth & Durable State Machine - Research

**Researched:** 2026-12-15
**Domain:** Self-hosted Python/Next.js control plane, encrypted GitHub auth, host-side `GIT_ASKPASS` shallow cloning, secret-scrubbing SSE telemetry, and durable PostgreSQL + LangGraph + Taskiq state orchestration
**Confidence:** HIGH (architecture, library APIs, and security boundaries verified against official docs and project specs; live PyPI/npm CLI registry queries blocked by sandbox network/permission limits and noted explicitly)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
Copied verbatim from `01-CONTEXT.md` (`## Implementation Decisions`):

> ### Dashboard Access, GitHub Auth & Token Vault
> - **Single-team self-hosted session model (BFF + `PyJWT`):** Next.js App Router acts as the Backend-for-Frontend (BFF) issuing an `HttpOnly`, `SameSite=Lax`, CSRF-protected session cookie signed with `PyJWT`. Raw GitHub tokens are never exposed to browser JS, `localStorage`, or non-BFF client responses.
> - **Dual onboarding (OAuth optional, PAT always available):**
>   - When `GITHUB_OAUTH_CLIENT_ID` and `GITHUB_OAUTH_CLIENT_SECRET` are configured, support GitHub OAuth Authorization Code sign-in via the Next.js BFF.
>   - When OAuth env vars are absent (common for quick local/internal deployments), authenticate dashboard access with a configurable `CROWBAR_ADMIN_PASSPHRASE` (with an explicit `CROWBAR_DEV_BYPASS_AUTH=true` option strictly for local loopback dev) so PAT-based setups work out of the box.
> - **Named GitHub Connections vault:** Store encrypted OAuth tokens and PATs in PostgreSQL (`github_connections` table) using `cryptography` Fernet/AES-GCM keyed by `CROWBAR_ENCRYPTION_KEY` (API/worker startup fails fast if key is missing outside explicit local dev mode). Validate every connection via `githubkit` on save, storing only masked hints (`ghp_...abcd`), GitHub login, and granted scopes.
> - **Public & private repo connection:** Public repositories may be connected without credentials (anonymous clone) or with a connection; private repositories require binding to a valid encrypted `github_connection_id`.
>
> ### Durable Run State Machine & Phase 1 Execution Scope
> - **Full v1 FSM & LangGraph `AsyncPostgresSaver` schema from day one:** Define the complete `RunState` enum (`QUEUED`, `CLONING`, `AUDITING`, `PLANNING`, `AWAITING_APPROVAL`, `PREPARING_SANDBOX`, `BASELINE_TESTING`, `MIGRATING`, `VERIFYING`, `PUBLISHING_PR`, `COMPLETED`, `COMPLETED_WITH_TEST_WARNINGS`, `FAILED`, `CANCELLED`) with an explicit `ALLOWED_TRANSITIONS` guard in Python and PostgreSQL.
> - **LangGraph + Taskiq split:** FastAPI persists the `Run` row (`QUEUED`) and enqueues a Taskiq job on Valkey (`taskiq-redis` + `taskiq-fastapi`). The Taskiq worker executes a LangGraph graph (`thread_id = str(run.id)`) backed by `AsyncPostgresSaver` (`psycopg` v3) so graph state survives worker restarts.
> - **Phase 1 end-to-end pipeline scope:** Until Phase 2 implements real static auditing and `interrupt()` approval gating, a Phase 1 run executes:
>   1. `QUEUED` -> `CLONING`: Host-side shallow clone (`git clone --depth 1 --branch <branch>`) pinned to resolved `base_commit_sha = git rev-parse HEAD` persisted on the `Run` record.
>   2. `CLONING` -> `AUDITING`: A Phase 1 control-plane verification/inventory node (checkpointed in LangGraph, scanning basic workspace file/manifest presence read-only and emitting structured stage telemetry) that concludes cleanly in `COMPLETED` (`phase_scope="foundation"`). Phase 2 will replace this stub node with full static AST/CVE/docs auditing and `interrupt()` to `AWAITING_APPROVAL`.
> - **Restart recovery:** On worker startup, reconcile any orphaned active runs (`CLONING`, `AUDITING`, etc. whose worker heartbeat expired or whose Taskiq execution was interrupted) by resuming from the last `AsyncPostgresSaver` checkpoint (or re-enqueuing idempotently if interrupted before clone completion, resetting clean workspace dir on retry).
>
> ### Host-Side Shallow Clone & Credential Isolation
> - **Ephemeral `GIT_ASKPASS` only:** Host-side `git clone` (and `git ls-remote` pre-flight validation) runs in a subprocess using an ephemeral `0700` helper script via `GIT_ASKPASS` + `GIT_TERMINAL_PROMPT=0` cleaned up in a `finally` block. Never embed tokens in remote URLs (`https://token@github.com/...`) and never write credentials into `.git/config`.
> - **Post-clone verification invariant:** After every clone, verify `.git/config` remote URLs contain no `@` credential material and record `base_commit_sha` immutably on the `Run`.
> - **Workspace storage & cleanup:** Store workspaces at `${CROWBAR_WORKSPACE_DIR}/runs/{run_id}/repo` with deterministic cleanup on run deletion and a configurable TTL pruner helper (`CROWBAR_WORKSPACE_TTL_HOURS`) that prunes old workspace directories without deleting PostgreSQL `runs` or `run_events` history.
>
> ### Secret Scrubbing & Real-Time SSE Telemetry
> - **Centralized `SecretScrubber` before persistence or streaming:** Scrub all subprocess stdout/stderr, exception tracebacks, and structured log messages before storing in PostgreSQL or publishing to Valkey. Redact GitHub token prefixes (`ghp_`, `github_pat_`, `gho_`, `ghu_`, `ghs_`), LLM key prefixes (`sk-`, `sk-ant-`), HTTP `Authorization: Bearer ...` / `Basic ...` headers, `x-access-token:...`, URL userinfo (`https://user:pass@`), and any active registered secret values in memory using deterministic placeholders (`[REDACTED:github_token]`, `[REDACTED:api_key]`, `[REDACTED:credential]`).
> - **Ordered PostgreSQL + Valkey SSE architecture with `Last-Event-ID` replay:**
>   - Persist every emitted event/log entry in PostgreSQL (`run_events` table with monotonic per-run `seq` integer) and publish the same serialized event to Valkey Pub/Sub (`crowbar:run:{run_id}:events`).
>   - FastAPI's native `fastapi.sse.EventSourceResponse` endpoint (`GET /api/runs/{run_id}/events`) accepts `Last-Event-ID` (or `?after_seq=`), replays persisted PostgreSQL rows where `seq > after_seq`, then streams live Valkey Pub/Sub events deduplicated by `seq` with 15s keepalive heartbeats.
>   - Next.js BFF proxies the SSE stream with response buffering disabled (`X-Accel-Buffering: no`, `Cache-Control: no-cache`) so browser `EventSource` reconnects seamlessly across API or worker restarts with zero lost or duplicated lines.
>
> ### Self-Hosted Dashboard Shell UX & Compose Topology
> - **Compose baseline (`compose.yaml`):** Orchestrate `web` (Next.js standalone), `api` (FastAPI), `worker` (Taskiq + LangGraph), `postgres` (`postgres:18.7-alpine`), `valkey` (`valkey/valkey:9.2.2-alpine`), and `docker-socket-proxy` (`tecnativa/docker-socket-proxy` scoped to container/image/network/exec APIs, ready for Phase 3, with `api`/`web` never mounted to Docker socket).
> - **Dashboard navigation & core views:**
>   - Persistent left sidebar (`Repositories`, `Runs`, `Connections`, `System Health`).
>   - **Connections page:** OAuth status + PAT manager (add, verify via `githubkit`, inspect masked hint & scopes, delete).
>   - **Repositories list & Connect Repo drawer:** Search/select from connected GitHub repos or paste any public/private `owner/repo` URL, select default branch, and persist repo record.
>   - **Repository detail page:** Repo header, "Trigger Run" button (with optional branch input), and paginated Run History table (`run_id`, status pill, branch, pinned `base_commit_sha`, duration, created time).
>   - **Run detail page:** Stage progress stepper (highlighting current/completed stages and cleanly indicating upcoming Phase 2+ capabilities), run metadata bar (`base_commit_sha`, clone stats, restart-resume badge), and a live redacted SSE log terminal (connection state badge `Live` / `Reconnecting` / `Ended`, auto-scroll toggle, level filter, copy logs).

### the agent's Discretion
`01-CONTEXT.md` delegates internal implementation choices not locked above (e.g., internal Python/Next.js directory layout, exact DB column types/indexes, Taskiq broker variant `RedisStreamBroker` vs `ListQueueBroker`, Fernet vs AESGCM wrapper, and UI component styling within Tailwind v4 + shadcn/ui). Prescriptive recommendations are provided in this document.

### Deferred Ideas (OUT OF SCOPE)
Copied verbatim from `01-CONTEXT.md` (`## Deferred Ideas`):

> - Static dependency manifest parsing (`requirements.txt`, `pyproject.toml`, `setup.py` AST), `pip-audit`, PyPI/Context7 doc grounding, and `AWAITING_APPROVAL` selective plan toggling — Phase 2.
> - Docker sandbox container execution (`uv` wheel build -> `network_mode="none"` test runs) and legacy baseline characterization tests — Phase 3.
> - Stage 2 worktree migration engine (`ruff`, `libcst`, LLM splicing, `basedpyright`) — Phase 4.
> - Final verification integrity gate, side-by-side diff viewer, and GitHub PR publishing — Phase 5.
</user_constraints>

## Project Constraints (from GEMINI.md)

Actionable directives extracted from `GEMINI.md` (`[VERIFIED: GEMINI.md:10-200]`):

- **Safety & Isolation:** `"Untrusted or broken legacy code and tests must execute inside an isolated Docker sandbox, never directly on the host server."` (`GEMINI.md:11`). Never mount raw `/var/run/docker.sock` directly into API or worker containers (`GEMINI.md:142`); route Docker API calls through `tecnativa/docker-socket-proxy` (`GEMINI.md:94,142`).
- **Verification Integrity:** `"Test results reported to the user and attached to PRs must reflect real sandbox execution; failures must be surfaced transparently rather than masked."` (`GEMINI.md:12`).
- **Documentation Grounding:** `"Code and API upgrades must cite live PyPI/official docs or curated migration guides rather than relying solely on stale model memory."` (`GEMINI.md:13`).
- **Self-Hosted Simplicity:** `"Deployable for a single internal team without SaaS multi-tenancy overhead."` (`GEMINI.md:14`).
- **Token & Secret Hygiene:** Never store GitHub OAuth tokens/PATs in browser `localStorage` or plaintext DB columns (`GEMINI.md:147`). Encrypt stored tokens at rest (`cryptography`) and use HttpOnly session cookies via the Next.js BFF (`GEMINI.md:147`).
- **Native SSE:** Use FastAPI native `fastapi.sse.EventSourceResponse` instead of adding `sse-starlette` explicitly (`GEMINI.md:148`).
- **Driver & Compatibility Invariants:**
  - `AsyncPostgresSaver` requires `psycopg` v3 (not `psycopg2`), with `await checkpointer.setup()` during DB setup/startup (`GEMINI.md:169`).
  - SQLAlchemy + Alembic share the `psycopg` v3 driver via `postgresql+psycopg://` (`GEMINI.md:170`).
  - Tailwind CSS v4 uses CSS-first `@import "tailwindcss"` config with React 19 / Next.js 16 peer compatibility (`GEMINI.md:171`).
  - `uv` provisions the Python 3.14 control plane cleanly (`GEMINI.md:172`).

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| **AUTH-01** | `"User can connect public and private GitHub repositories via OAuth or Personal Access Token (PAT) in the self-hosted dashboard"` (`[VERIFIED: .planning/REQUIREMENTS.md:12]`) | Next.js 16 BFF OAuth Authorization Code + `CROWBAR_ADMIN_PASSPHRASE` / `CROWBAR_DEV_BYPASS_AUTH` fallback, `PyJWT` `HttpOnly` `SameSite=Lax` sessions, `githubkit` (`0.18.0`) `OAuthWebAuthStrategy` & `TokenAuthStrategy` verification + repo listing (`async_get_authenticated`, `async_list_for_authenticated_user`). |
| **AUTH-02** | `"System encrypts stored GitHub tokens at rest and performs host-side shallow clones pinned to an immutable base_commit_sha via ephemeral GIT_ASKPASS without writing secrets into .git/config"` (`[VERIFIED: .planning/REQUIREMENTS.md:13]`) | `cryptography.fernet.MultiFernet` encrypted `github_connections` vault keyed by `CROWBAR_ENCRYPTION_KEY`, ephemeral `0o700` `GIT_ASKPASS` script (LF `#!/bin/sh` on POSIX, `.cmd` on Windows) with `-c credential.helper=` + `GIT_TERMINAL_PROMPT=0`, `git clone --depth 1 --branch <branch> --single-branch`, `git rev-parse HEAD` persisted as `base_commit_sha`, and strict `.git/config` `@`/token assertion. |
| **AUTH-03** | `"System scrubs GitHub tokens, LLM API keys, and credential patterns from all persisted logs and live SSE streams"` (`[VERIFIED: .planning/REQUIREMENTS.md:14]`) | Centralized `SecretScrubber` compiling token prefix regexes (`ghp_`, `github_pat_`, `gho_`, `ghu_`, `ghs_`, `sk-`, `sk-ant-`), HTTP `Authorization` headers, URL userinfo, and registered active in-memory secret strings prior to DB insert, Valkey publish, or Python logger output. |
| **PLAN-01** | `"System persists run state, audit findings, upgrade plans, and execution logs in PostgreSQL across long-running background jobs and server restarts"` (`[VERIFIED: .planning/REQUIREMENTS.md:32]`) | PostgreSQL `18.7` domain tables (`github_connections`, `repositories`, `runs`, `run_events`, plus Phase 2-ready `audit_findings`/`upgrade_plans` tables or migrations) + LangGraph `AsyncPostgresSaver` (`langgraph-checkpoint-postgres` `3.2.1`) via `psycopg_pool.AsyncConnectionPool` + Alembic `include_object` isolation + Taskiq `RedisStreamBroker` (`XACK`/`XAUTOCLAIM`) + worker startup reconciliation. |
| **PLAN-02** | `"User can view real-time stage progress and streaming execution logs via Server-Sent Events (SSE) and browse historical runs per repository"` (`[VERIFIED: .planning/REQUIREMENTS.md:33]`) | Atomic per-run `seq` allocation in PG `run_events` + Valkey Pub/Sub `crowbar:run:{run_id}:events`, FastAPI native `fastapi.sse.EventSourceResponse` with subscribe-before-query deduplication and `Last-Event-ID` / `?after_seq=` replay, Next.js BFF streaming proxy (`X-Accel-Buffering: no`), and Dashboard Repository/Run views. |
</phase_requirements>

## Summary

Phase 1 builds the entire trusted control plane, security perimeter, and durable execution substrate for Crowbar without yet introducing AST auditing (`Phase 2`) or Docker sandbox test execution (`Phase 3`). Every design choice in Phase 1 directly prevents the highest-severity Phase 1–5 pitfalls documented in `PITFALLS.md`: credential leakage via `.git/config` or exception tracebacks (`Pitfall 8`), non-idempotent retries and lost run state across container restarts (`Pitfall 7`), and future Docker socket root exposure (`Pitfall 3`).

The cleanest production architecture pairs a **FastAPI `0.168.0` + Python `3.14` control-plane API**, a **Taskiq `0.13.0` (`RedisStreamBroker` on Valkey `9.2.2`) worker running LangGraph `1.3.2` backed by `AsyncPostgresSaver` (`psycopg` `3.3.10`)**, and a **Next.js `16.5.1` (React `19.3.1`, Tailwind CSS `4.3.5`, `shadcn/ui`) BFF web dashboard** in a six-service `compose.yaml`. Three non-obvious integration traps must be handled explicitly in the Phase 1 plan:
1. **DSN & Pool Split for PostgreSQL:** SQLAlchemy async requires `postgresql+psycopg://...`, whereas `psycopg_pool.AsyncConnectionPool` for `AsyncPostgresSaver` requires a libpq DSN (`postgresql://...` without `+psycopg`) configured with `kwargs={"autocommit": True, "row_factory": dict_row, "prepare_threshold": 0}`—and `alembic/env.py` MUST define an `include_object` filter excluding LangGraph's four checkpoint tables (`checkpoints`, `checkpoint_blobs`, `checkpoint_writes`, `checkpoint_migrations`) so Alembic autogenerate never attempts to drop them.
2. **Taskiq Broker Durability & SSE Race-Free Replay:** `taskiq-redis`'s `ListQueueBroker` and `PubSubBroker` do not acknowledge or redeliver tasks if a worker dies mid-run; use `RedisStreamBroker` (`XREADGROUP`/`XACK`/`XAUTOCLAIM`) combined with `runs.heartbeat_at` startup reconciliation. For SSE, always subscribe to Valkey Pub/Sub *before* querying `run_events` in PostgreSQL, buffering incoming Pub/Sub events and deduplicating on `seq <= high_water_seq`.
3. **Cross-Platform `GIT_ASKPASS` Hygiene:** On Linux containers, `GIT_ASKPASS` scripts must use LF (`\n`) line endings (`0o700`); on Windows local dev, Git for Windows can be hijacked by Git Credential Manager or break on spaces in script paths, so every git invocation must pass `-c credential.helper=` and `GIT_TERMINAL_PROMPT=0` with a platform-appropriate helper (`.cmd` via `echo(` on Windows, `#!/bin/sh` on POSIX).

**Primary recommendation:** Build the Python control plane as a single `uv`-managed package (`crowbar-backend`) shared by `api` and `worker` containers, enforce `MultiFernet` + `SecretScrubber` + `GIT_ASKPASS` as mandatory core primitives before any endpoint wiring, and ship the full 14-state `RunState` FSM and LangGraph `AsyncPostgresSaver` schema on day one.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Dashboard auth session (`HttpOnly` `PyJWT` cookie), OAuth callback & CSRF validation | **Frontend Server (BFF — Next.js App Router)** | **API / Backend (FastAPI)** | Keeps session cookies `HttpOnly` on the browser origin, prevents raw GitHub OAuth tokens from ever entering browser JS/`localStorage`, and verifies `state` + CSRF before forwarding to FastAPI. |
| Encrypted GitHub token vault (`github_connections`), `githubkit` validation, `SecretScrubber` | **API / Backend (FastAPI + Worker Core)** | **Database / Storage (PostgreSQL)** | Centralizes `CROWBAR_ENCRYPTION_KEY` in the trusted Python control plane; plaintext tokens exist briefly in memory only during `githubkit` calls and `GIT_ASKPASS` git subprocesses. |
| Run creation (`QUEUED`), state transitions, historical queries | **API / Backend (FastAPI)** | **Database / Storage (PostgreSQL)** | FastAPI persists `Run` in PostgreSQL inside an ACID transaction first, then enqueues the Taskiq message to Valkey so `run_id` is immediately durable. |
| Shallow git clone (`GIT_ASKPASS`), `base_commit_sha` pinning, LangGraph `CLONING` → `AUDITING` execution | **API / Backend (Taskiq Worker + LangGraph)** | **Database / Storage (PostgreSQL + Workspace Volume)** | Long-running network/disk git operations must run off the HTTP request path in a checkpointed worker that updates `runs.heartbeat_at` and persists LangGraph checkpoints. |
| Real-time log persistence & ordered SSE streaming (`Last-Event-ID`) | **API / Backend (FastAPI `EventSourceResponse`)** | **Frontend Server (Next.js SSE Route Proxy)** | FastAPI bridges PostgreSQL `run_events` replay and Valkey Pub/Sub live delivery; Next.js proxies the raw stream with `X-Accel-Buffering: no` so browser `EventSource` never talks directly to internal Docker ports or holds bearer tokens. |
| Docker daemon isolation boundary (prepared for Phase 3) | **Infrastructure (`docker-socket-proxy`)** | **API / Backend (Taskiq Worker)** | Isolates the host Docker socket behind `tecnativa/docker-socket-proxy` on a dedicated `sandbox-control` network reachable *only* by `worker`, never `api` or `web`. |

## Standard Stack

All pinned target versions below are cited from the project stack specification (`[CITED: .planning/research/STACK.md:13-72]`) and official framework docs; see **Package Legitimacy Audit** for sandbox verification notes.

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| Python (Control Plane) | `3.14.11` (local host observed: `3.14.8`) | Backend API, worker runtime, encryption, git orchestration | Stable bugfix release with universal wheel support (`psycopg`, `cryptography`, `pydantic-core`) (`[CITED: .planning/research/STACK.md:15]`). |
| `fastapi` | `>=0.168.0` | Async REST API & native `fastapi.sse.EventSourceResponse` | Native `fastapi.sse` (`EventSourceResponse`, `ServerSentEvent`) introduced in `0.135.0+` avoids extra SSE middleware (`[CITED: .planning/research/STACK.md:16,150]`). |
| `pydantic` / `pydantic-settings` | `>=2.14.4` | Request/response schemas & fail-fast env config | Native FastAPI v2 validation and startup `CROWBAR_ENCRYPTION_KEY` enforcement (`[CITED: .planning/research/STACK.md:172]`). |
| `sqlalchemy` + `alembic` | `>=2.1.10` / `>=1.20.1` | Async ORM & PostgreSQL schema migrations | Shares `psycopg` v3 async dialect (`postgresql+psycopg://`) (`[CITED: .planning/research/STACK.md:52,174]`). |
| `psycopg[binary,pool]` | `>=3.3.10` | PostgreSQL v3 async driver & `AsyncConnectionPool` | Mandatory driver for `AsyncPostgresSaver` and unified SQLAlchemy async pooling (`[CITED: .planning/research/STACK.md:52,173]`). |
| `langgraph` + `langgraph-checkpoint-postgres` | `>=1.3.2` / `>=3.2.1` | Durable state machine & PostgreSQL checkpointing | Checkpoints every graph node boundary in PostgreSQL; enables Phase 1 restart recovery and Phase 2 `interrupt()` (`[CITED: .planning/research/STACK.md:18,20,173]`). |
| `taskiq` + `taskiq-redis` + `taskiq-fastapi` | `>=0.13.0` | Async distributed background worker on Valkey | Pure-async worker queue with `RedisStreamBroker` (`XACK`/`XAUTOCLAIM`) and FastAPI lifespan/DI integration (`[CITED: .planning/research/STACK.md:21]`). |
| `next` + `react` + `react-dom` | `16.5.1` / `19.3.1` | Self-hosted dashboard UI & BFF server | `output: "standalone"` deploys cleanly in Docker; Route Handlers act as secure BFF for cookies and SSE proxy (`[CITED: .planning/research/STACK.md:17]`). |
| `postgresql` / `valkey` | `postgres:18.7-alpine` / `valkey/valkey:9.2.2-alpine` | Primary ACID DB + LangGraph checkpoints; Stream queue + Pub/Sub | Single ACID DB for app + checkpoints; Valkey provides RESP-compatible Streams & Pub/Sub (`[CITED: .planning/research/STACK.md:20-21,120-121]`). |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `cryptography` | `>=51.0.1` | `MultiFernet` (or `AESGCM`) symmetric token encryption | Encrypt/decrypt `github_connections.encrypted_token` at rest keyed by `CROWBAR_ENCRYPTION_KEY` (`[CITED: .planning/research/STACK.md:53]`). |
| `pyjwt` | `>=2.15.1` | Signed session JWTs (`HS256`) | Issue and verify BFF session tokens and internal API auth (`[CITED: .planning/research/STACK.md:53]`). |
| `githubkit` | `>=0.18.0` | Async typed GitHub REST client & OAuth exchange | Validate PATs/OAuth codes, inspect `X-OAuth-Scopes`, list user repos (`[CITED: .planning/research/STACK.md:50]`). |
| `httpx` | `>=0.29.0` | Async HTTP client & ASGI test client | Backend tests (`ASGITransport`) and auxiliary GitHub/health checks (`[CITED: .planning/research/STACK.md:42]`). |
| `tailwindcss` + `shadcn/ui` + `lucide-react` | `4.3.5` / `1.91.0` | CSS-first styling, accessible primitives, icons | Dashboard shell (`Repositories`, `Runs`, `Connections`, `System Health`), drawers, log terminal (`[CITED: .planning/research/STACK.md:59,62]`). |
| `@tanstack/react-query` | `^5.108.7` | Client data fetching, mutations, optimistic cache invalidation | Syncing repos, connections, and paginated run histories (`[CITED: .planning/research/STACK.md:60]`). |
| `pytest` + `pytest-asyncio` | `>=9.2.0` | Automated unit & integration test suite | Nyquist verification of vault encryption, `GIT_ASKPASS`, `SecretScrubber`, SSE replay, and recovery (`[CITED: .planning/research/STACK.md:102]`). |
| `tecnativa/docker-socket-proxy` | `latest` (pin digest/tag in compose) | Least-privilege Docker daemon firewall | Deployed in Phase 1 `compose.yaml` on `sandbox-control` network ready for Phase 3 (`[CITED: .planning/research/STACK.md:69,122]`). |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| `RedisStreamBroker` (`taskiq-redis`) | `ListQueueBroker` (`taskiq-redis`) or `taskiq-valkey` | `ListQueueBroker` uses `LPUSH`/`BRPOP` and loses in-flight tasks if a worker is `SIGKILL`ed before completion; `RedisStreamBroker` uses `XREADGROUP`/`XACK`/`XAUTOCLAIM` with `idle_timeout` while staying within the locked `taskiq-redis` dependency (`[CITED: .planning/phases/01-control-plane-foundation-auth-durable-state-machine/01-CONTEXT.md:29]`). |
| `MultiFernet` (`cryptography.fernet`) | Raw `AESGCM` (`cryptography.hazmat`) | `AESGCM` requires building a custom `(key_id, nonce, ciphertext)` envelope for rotation; `MultiFernet` uses `Fernet.generate_key()` directly (explicitly cited in `01-CONTEXT.md:63`), supports zero-downtime key rotation out of the box, and includes authenticated Encrypt-then-MAC (`AES-128-CBC + HMAC-SHA256`). |
| Direct `asyncio.create_subprocess_exec("git", ...)` | `GitPython` (`git.Repo.clone_from`) for network clone | Use `asyncio.create_subprocess_exec("git", ...)` for `git clone` and `git ls-remote` so stdout/stderr streams line-by-line in real time to `SecretScrubber` + SSE and `GIT_ASKPASS`/`-c credential.helper=` flags are controlled deterministically; `gitpython` (`3.2.1`) can still be used for local repo inspection if desired (`[CITED: .planning/research/STACK.md:51]`). |

### Installation
```bash
# Backend & Worker (uv workspace / package in backend/)
uv init --python 3.14 crowbar-backend
cd crowbar-backend
uv add "fastapi>=0.168.0" "pydantic>=2.14.4" "pydantic-settings>=2.0" "uvicorn[standard]" \
  "langgraph>=1.3.2" "langgraph-checkpoint-postgres>=3.2.1" \
  "sqlalchemy>=2.1.10" "alembic>=1.20.1" "psycopg[binary,pool]>=3.3.10" \
  "taskiq>=0.13.0" "taskiq-redis" "taskiq-fastapi" \
  "httpx>=0.29.0" "cryptography>=51.0.1" "pyjwt>=2.15.1" "githubkit>=0.18.0"
uv add --dev "pytest>=9.2.0" "pytest-asyncio" "ruff>=0.17.7"

# Frontend Dashboard (web/)
npx create-next-app@16.5.1 crowbar-web --typescript --tailwind --eslint --app
cd crowbar-web
npm install "@tanstack/react-query@^5.108.7" "lucide-react@^1.91.0"
npx shadcn@latest init
```

## Package Legitimacy Audit

> **Sandbox Verification Notice:** In this session's sandboxed execution environment, `gsd-tools.cjs` under `~/.gemini/antigravity` returned `PermissionDenied` and live `npm view` / `pypi.org` shell queries timed out due to outbound network restrictions in the command runner. Accordingly, all package names and target versions are grounded in `.planning/research/STACK.md` and official vendor documentation (`tiangolo.com`, `langchain.com`, `nextjs.org`, `cryptography.io`, `astral.sh`), while exact registry download counts and publish ages could not be re-queried live from this shell (`[ASSUMED]` for live registry metrics until `uv lock` and `npm ci` resolve in the developer/CI environment). No unverified or third-party WebSearch-discovered obscure packages are introduced.

| Package | Ecosystem | Source Basis | Postinstall / Risk Notes | Disposition |
|---------|-----------|--------------|--------------------------|-------------|
| `fastapi`, `pydantic`, `uvicorn` | PyPI | `.planning/research/STACK.md` + `tiangolo.com` | Standard wheel-based Python packages | Approved (verify lockfile via `uv lock`) |
| `sqlalchemy`, `alembic`, `psycopg[binary,pool]` | PyPI | `.planning/research/STACK.md` + `alembic`/`psycopg` docs | `psycopg[binary]` bundles libpq C wheels | Approved |
| `langgraph`, `langgraph-checkpoint-postgres` | PyPI | `.planning/research/STACK.md` + `langchain.com` | Official LangChain packages | Approved |
| `taskiq`, `taskiq-redis`, `taskiq-fastapi` | PyPI | `.planning/research/STACK.md` + `taskiq` official docs | Pure Python async queue | Approved |
| `cryptography`, `pyjwt`, `githubkit`, `httpx` | PyPI | `.planning/research/STACK.md` + official docs | Standard security & HTTP libraries | Approved |
| `next`, `react`, `react-dom`, `tailwindcss`, `lucide-react`, `@tanstack/react-query` | npm | `.planning/research/STACK.md` + `nextjs.org` / `shadcn.com` | Standard React/Next.js ecosystem; verify `package-lock.json` integrity on `npm install` | Approved (gate `npm install` with `npm audit` / lockfile check during Wave 0) |

**Packages removed due to `[SLOP]` verdict:** none.  
**Packages flagged as `[SUS]`:** none; however, because live `gsd_run query package-legitimacy check` could not execute in this sandbox, planner Wave 0 should verify `uv lock` and `npm ci` resolution cleanly.

## Architecture Patterns

### System Architecture Diagram

```
Browser (User)
  │  HTTPS / Cookie (crowbar_session, HttpOnly, SameSite=Lax) + X-Crowbar-CSRF
  ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ Next.js 16 BFF (web, standalone)                                        │
│  ├─ Auth routes: /api/auth/login | /api/auth/github/callback | /logout  │
│  ├─ API proxy:   /api/proxy/* (injects Bearer JWT, strips raw tokens)   │
│  └─ SSE proxy:   /api/runs/[id]/events (X-Accel-Buffering: no,          │
│                  forwards Last-Event-ID, ReadableStream abort cleanup)  │
└───────────────────────────────┬─────────────────────────────────────────┘
                                │ Internal Docker network (frontend)
                                ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ FastAPI 0.168 Control Plane (api)                                       │
│  ├─ SecretScrubber (wraps logger, exception handlers, event emitters)    │
│  ├─ Vault API: MultiFernet encrypt/decrypt + githubkit PAT/OAuth verify │
│  ├─ Run API: Persist Run(QUEUED) in PG -> kick Taskiq task on Valkey    │
│  └─ SSE Endpoint: Subscribe Valkey -> Replay PG run_events -> Stream    │
└──────────┬───────────────────────────────────────────┬──────────────────┘
           │ SQLAlchemy async (postgresql+psycopg://)  │ Valkey (RESP)
           ▼                                           ▼
┌──────────────────────────────┐         ┌────────────────────────────────┐
│ PostgreSQL 18.7              │         │ Valkey 9.2.2                   │
│  ├─ App tables (Alembic):    │         │  ├─ Taskiq Streams (XREADGROUP)│
│  │   github_connections,     │         │  └─ Pub/Sub:                   │
│  │   repositories, runs,     │         │     crowbar:run:{id}:events    │
│  │   run_events              │         └─────────────┬──────────────────┘
│  └─ LangGraph tables:        │                       │
│      checkpoints, *_blobs,   │                       │ consumes & publishes
│      *_writes, *_migrations  │                       ▼
└──────────▲───────────────────┘         ┌────────────────────────────────┐
           │ AsyncPostgresSaver          │ Taskiq Worker + LangGraph (worker)
           │ (psycopg_pool, autocommit)  │  ├─ Startup reconciliation     │
           └─────────────────────────────┤  ├─ Node 1: CLONING (GIT_ASKPASS│
                                         │  │   + base_commit_sha pin)    │
                                         │  └─ Node 2: AUDITING (Phase 1  │
                                         │      inventory -> COMPLETED)   │
                                         └─────────────┬──────────────────┘
                                                       │
                                                       ▼
                                         Shared Volume: ${CROWBAR_WORKSPACE_DIR}
                                         (/runs/{run_id}/repo)
                                         (docker-socket-proxy ready on isolated net)
```

### Recommended Project Structure
```
crowbar/
├── compose.yaml                          # 6-service self-hosted orchestration
├── .env.example                          # Documented CROWBAR_* & GITHUB_* vars + keygen hints
├── backend/
│   ├── pyproject.toml                    # uv project (requires-python = ">=3.14,<3.15")
│   ├── uv.lock
│   ├── Dockerfile                        # Multi-stage uv sync --frozen (--no-dev) for api & worker
│   ├── alembic.ini
│   ├── alembic/
│   │   ├── env.py                        # Async Alembic + include_object excluding LangGraph tables
│   │   └── versions/
│   ├── src/crowbar/
│   │   ├── __init__.py
│   │   ├── config.py                     # pydantic-settings; fail-fast CROWBAR_ENCRYPTION_KEY check
│   │   ├── security/
│   │   │   ├── crypto.py                 # MultiFernet vault encrypt/decrypt + masked token hints
│   │   │   ├── jwt_auth.py               # PyJWT HS256 issue/verify + constant-time passphrase check
│   │   │   └── scrubber.py               # SecretScrubber regex + registered secret redaction + log filter
│   │   ├── db/
│   │   │   ├── engine.py                 # SQLAlchemy async_engine + session factory
│   │   │   ├── models.py                 # GitHubConnection, Repository, Run, RunEvent, RunState enum
│   │   │   └── checkpointer.py           # psycopg_pool.AsyncConnectionPool + AsyncPostgresSaver setup
│   │   ├── services/
│   │   │   ├── github_client.py          # githubkit PAT & OAuthWebAuthStrategy validation + repo list
│   │   │   ├── git_ops.py                # Ephemeral GIT_ASKPASS shallow clone, base_commit_sha, .git/config check
│   │   │   ├── workspace.py              # /runs/{run_id}/repo creation, deletion, TTL pruner
│   │   │   └── telemetry.py              # Atomic PG run_events seq + Valkey Pub/Sub publisher
│   │   ├── orchestrator/
│   │   │   ├── fsm.py                    # RunState + ALLOWED_TRANSITIONS + guarded DB transition helper
│   │   │   ├── graph.py                  # Phase 1 StateGraph (clone_node -> inventory_audit_node -> END)
│   │   │   ├── broker.py                 # Taskiq RedisStreamBroker + taskiq_fastapi.init + startup recovery
│   │   │   └── tasks.py                  # execute_run_task + heartbeat loop
│   │   ├── api/
│   │   │   ├── deps.py                   # Auth dependency, DB session, scrubber
│   │   │   ├── auth.py                   # /api/v1/auth/* (passphrase, oauth exchange, session verify)
│   │   │   ├── connections.py            # /api/v1/connections/* (PAT/OAuth vault CRUD)
│   │   │   ├── repos.py                  # /api/v1/repos/* (connect, list GitHub repos, run history)
│   │   │   ├── runs.py                   # /api/v1/runs/* (trigger run, detail, delete, SSE events)
│   │   │   └── health.py                 # /health (PG, Valkey, workspace disk check)
│   │   └── main.py                       # FastAPI app + lifespan (pool, checkpointer, broker)
│   └── tests/                            # pytest + pytest-asyncio unit & integration suites
└── web/
    ├── package.json
    ├── Dockerfile                        # Multi-stage node:22-alpine output: "standalone"
    ├── next.config.ts                    # output: "standalone"
    ├── components.json                   # shadcn/ui Tailwind v4 config ("config": "")
    └── src/
        ├── app/
        │   ├── globals.css               # @import "tailwindcss"; @theme inline { ... }
        │   ├── layout.tsx                # Sidebar shell + React Query provider
        │   ├── login/page.tsx            # Passphrase / GitHub OAuth / Dev-bypass notice
        │   ├── connections/page.tsx      # OAuth status + PAT vault manager
        │   ├── repositories/page.tsx     # Connected repos + Connect Repo drawer
        │   ├── repositories/[id]/page.tsx# Trigger Run + paginated Run History
        │   ├── runs/page.tsx             # Global runs list
        │   ├── runs/[id]/page.tsx        # Stage stepper + metadata bar + live SSE log terminal
        │   ├── health/page.tsx           # System Health view
        │   └── api/                      # Next.js BFF Route Handlers (auth, proxy, SSE)
        ├── components/                   # Sidebar, StageStepper, LogTerminal, ConnectRepoDrawer
        └── lib/                          # BFF fetch wrapper, CSRF helper, SSE hook
```

### Pattern 1: Control Plane Packaging, `AsyncPostgresSaver` & Alembic Isolation
**What:** Separate SQLAlchemy's async connection URL (`postgresql+psycopg://`) from `psycopg_pool.AsyncConnectionPool`'s libpq DSN (`postgresql://`), exclude LangGraph's internal tables from Alembic autogenerate via `include_object`, and initialize `AsyncPostgresSaver` safely in both `api` and `worker` lifecycles.
**When to use:** Always in Phase 1 and all subsequent phases.
**Why it prevents silent failures:**
- `AsyncPostgresSaver(pool)` requires `autocommit=True` (otherwise `await checkpointer.setup()` fails or silently leaves DDL uncommitted inside an implicit transaction) and `row_factory=dict_row` (because LangGraph accesses result rows by column name, not tuple index) (`[CITED: langchain.com]`).
- `alembic revision --autogenerate` introspects every table in `public`. Without `include_object` filtering out `checkpoints`, `checkpoint_blobs`, `checkpoint_writes`, and `checkpoint_migrations`, Alembic will generate `op.drop_table(...)` statements for LangGraph's tables (`[CITED: stackoverflow.com/alembic-include-object]`).
- Do **not** run `checkpointer.setup()` concurrently from 8 worker replicas at the exact same millisecond without locking or running it once during startup/migration; in single-team Compose (`1 api`, `1 worker`), running `alembic upgrade head` as an init/entrypoint step before `api`/`worker` start (plus idempotent `await checkpointer.setup()` under a PostgreSQL advisory lock or startup hook) keeps schemas deterministic.

### Pattern 2: Taskiq `RedisStreamBroker` + FastAPI Lifespan + Startup Recovery
**What:** Use `RedisStreamBroker` from `taskiq-redis` (connecting to Valkey over `redis://valkey:6379/0`), register `taskiq_fastapi.init(broker, "crowbar.main:app")`, guard FastAPI `lifespan` with `if not broker.is_worker_process:`, and execute orphaned-run recovery in `@broker.on_event(TaskiqEvents.WORKER_STARTUP)`.
**When to use:** Whenever enqueueing background jobs from FastAPI that must survive worker crashes.
**Key mechanics:**
- Unlike `ListQueueBroker` (`LPUSH`/`BRPOP`) or `PubSubBroker`, `RedisStreamBroker` uses Redis/Valkey Streams (`XREADGROUP`, `XACK`, `XAUTOCLAIM` with configurable `idle_timeout` in ms) so unacknowledged tasks from a killed worker are automatically reclaimable (`[CITED: github.com/taskiq-python/taskiq-redis]`).
- Set `idle_timeout` comfortably above expected Phase 1/2/3 step durations (e.g., `600_000` ms = 10 min) so slow clones do not double-execute, while relying on `runs.heartbeat_at` (updated every 10s by the active worker task) + `@broker.on_event(TaskiqEvents.WORKER_STARTUP)` to detect crashed runs immediately upon worker restart.
- **Startup reconciliation logic:**
  1. Query `runs` where `status IN ('CLONING', 'AUDITING')` (and later Phase 2–5 active states) AND (`heartbeat_at IS NULL OR heartbeat_at < now() - interval '30 seconds'`).
  2. For each orphaned run, verify whether LangGraph checkpoint state exists for `thread_id = str(run.id)` via `await graph.aget_state({"configurable": {"thread_id": str(run.id)}})`.
  3. If interrupted during `CLONING` (before `base_commit_sha` was committed / clone checkpoint saved): delete any partial `${CROWBAR_WORKSPACE_DIR}/runs/{run_id}/repo` directory cleanly, emit a `run_resumed` event noting clean workspace reset, and re-enqueue `execute_run_task`.
  4. If a valid `AsyncPostgresSaver` checkpoint exists past `CLONING`: resume via `await graph.ainvoke(None, config={"configurable": {"thread_id": str(run.id)}})` (`resumed_from_checkpoint=True`) and emit a `run_resumed` event so the dashboard displays the restart-resume badge.

### Pattern 3: Next.js `16.5.1` BFF Auth, CSRF & Non-Buffered SSE Proxy
**What:** Next.js App Router (`output: "standalone"`) serves the React 19 UI and acts as a strict Backend-for-Frontend (BFF).
**Key mechanics:**
- **Async Next.js 16 APIs:** In Next.js 15/16, dynamic route `params` (`context.params`), `cookies()`, and `headers()` are `Promise`s and MUST be `await`ed (`const { id } = await context.params`, `const cookieStore = await cookies()`) (`[CITED: nextjs.org/docs]`).
- **Session Cookie & `PyJWT`:**
  - Next.js BFF `/api/auth/login` (passphrase mode) or `/api/auth/github/callback` (OAuth mode) exchanges credentials with FastAPI's internal auth endpoint. FastAPI verifies `CROWBAR_ADMIN_PASSPHRASE` using `hmac.compare_digest` (or validates the GitHub OAuth code via `githubkit`, encrypts & persists the user's OAuth connection in `github_connections`, and never returns the raw GitHub token!).
  - FastAPI issues a signed `PyJWT` (`HS256`, short/medium TTL e.g. 12h with `iat`, `exp`, `sub`, `auth_mode`) back to the Next.js BFF.
  - The BFF sets `crowbar_session` as `HttpOnly`, `SameSite=Lax`, `Path=/`, `Secure` (enabled when `NODE_ENV === "production"` and request protocol is HTTPS, or configurable `CROWBAR_COOKIE_SECURE` so `http://localhost:3000` local Docker Compose testing works without HTTPS stripping the cookie! **Critical self-hosted gotcha:** setting `Secure: true` unconditionally breaks `http://localhost:3000` login in non-TLS local Compose!).
- **CSRF Protection:** Alongside `SameSite=Lax` cookies, issue a readable (non-HttpOnly) CSRF token cookie `crowbar_csrf` paired with a required `X-Crowbar-CSRF` header (double-submit cookie pattern) checked on all state-mutating BFF routes (`POST`, `PUT`, `PATCH`, `DELETE`), plus `Origin` == `Host` validation. For GitHub OAuth Authorization Code flow, store an `HttpOnly`, `SameSite=Lax`, 10-minute `crowbar_oauth_state` nonce cookie on `/api/auth/github/start` and verify exact equality in `/api/auth/github/callback` before exchanging the code.
- **SSE Proxy Route (`/api/runs/[id]/events/route.ts`):**
  - Must export `export const dynamic = "force-dynamic";` and `export const runtime = "nodejs";`.
  - Reads `crowbar_session` via `await cookies()`, extracts `Last-Event-ID` from `request.headers.get("Last-Event-ID")` (and `?after_seq=` fallback), calls FastAPI `GET ${INTERNAL_API_URL}/api/v1/runs/${id}/events` with `Authorization: Bearer ${sessionJwt}`, and pipes `upstreamResponse.body` through a `ReadableStream` that cancels the upstream reader on `request.signal` abort.
  - Returns headers `Content-Type: text/event-stream`, `Cache-Control: no-cache, no-transform`, `Connection: keep-alive`, and `X-Accel-Buffering: no`.

### Pattern 4: Encrypted GitHub Vault & Cross-Platform `GIT_ASKPASS` Shallow Cloning
**What:** Encrypt GitHub PATs and OAuth tokens with `MultiFernet` in PostgreSQL, validate via `githubkit`, and run host-side shallow `git clone` / `git ls-remote` with ephemeral `GIT_ASKPASS` and strict post-clone `.git/config` inspection.
**Key mechanics:**
- **Vault (`cryptography.fernet.MultiFernet`):**
  - Read `CROWBAR_ENCRYPTION_KEY` (comma-separated Fernet keys to support future key rotation: `[Fernet(k) for k in keys]`).
  - Fail fast during FastAPI & Taskiq worker startup if `CROWBAR_ENCRYPTION_KEY` is missing and `CROWBAR_DEV_BYPASS_AUTH` is not `true` (`[CITED: .planning/phases/01-control-plane-foundation-auth-durable-state-machine/01-CONTEXT.md:24]`).
  - Store `token_hint` (e.g. `f"{token[:4]}...{token[-4:]}"`), `github_login`, `scopes` (parsed from `response.headers.get("x-oauth-scopes", "")`), and `encrypted_token`. Never store or serialize raw token in API responses or logs.
- **`GIT_ASKPASS` Subprocess & Windows vs Linux Nuances:**
  - Always invoke `git` with `["git", "-c", "credential.helper=", "clone", "--depth", "1", "--branch", branch, "--single-branch", clean_https_url, str(dest_dir)]` (and `git -c credential.helper= ls-remote --heads <clean_https_url> <branch>` for pre-flight validation). Passing `-c credential.helper=` clears any global/system credential manager (such as Git for Windows Credential Manager or macOS Keychain) so it never hijacks or caches the ephemeral token (`[CITED: git-scm.com]`).
  - Pass `GIT_TERMINAL_PROMPT=0`, `GIT_CONFIG_NOSYSTEM=1`, `GIT_ASKPASS=<script_path>`, and `CROWBAR_GIT_TOKEN=<raw_token>` in a minimal sanitized subprocess `env` dict (do **not** pass `os.environ` wholesale!). Never write the raw token into the script file if reading from `CROWBAR_GIT_TOKEN`, and always `unlink()` the temp script and temp dir in a `finally:` block.
  - **Linux (`Dockerfile` / Linux host):** Write `#!/bin/sh\ncase "$1" in\n  Username*) printf 'x-access-token\\n' ;;\n  *) printf '%s\\n' "$CROWBAR_GIT_TOKEN" ;;\nesac\n` with `newline="\n"` (LF only — CRLF causes `/bin/sh^M: bad interpreter`) and `os.chmod(path, 0o700)`.
  - **Windows local dev (`sys.platform == "win32"`):** Git for Windows `#!/bin/sh` execution breaks when paths contain spaces (e.g. `C:\Users\First Last\...`). Write a `.cmd` script in a space-free or properly quoted path (`@echo off\r\nset "P=%~1"\r\nif /I "%P:~0,8%"=="Username" (\r\n  echo x-access-token\r\n) else (\r\n  echo(%CROWBAR_GIT_TOKEN%\r\n)\r\n`), using `echo(` so tokens with special characters or leading slashes print verbatim (`[CITED: stackoverflow/git-for-windows]`).
  - **Post-clone invariant:** Run `git -C <dest> rev-parse HEAD` -> persist `base_commit_sha` on `runs`. Then parse `<dest>/.git/config` and assert: (1) no `@` appears in any `[remote "..."]` `url = ...`, and (2) `raw_token` does not appear anywhere in `.git/config`.

### Pattern 5: `SecretScrubber` & Race-Free Replayable SSE (`PostgreSQL` + `Valkey`)
**What:** Scrub all sensitive values before persistence/broadcast, assign strictly monotonic per-run `seq` numbers in PostgreSQL, and stream via `fastapi.sse.EventSourceResponse` without missing or duplicating events across reconnects.
**Key mechanics:**
- **`SecretScrubber`:**
  - Thread/async-safe scrubber holding compiled regexes for:
    - GitHub tokens: `\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9_]{16,}\b` and `\bgithub_pat_[A-Za-z0-9_]{20,}\b` -> `[REDACTED:github_token]`
    - LLM keys: `\bsk-ant-[A-Za-z0-9_-]{16,}\b` and `\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}\b` -> `[REDACTED:api_key]`
    - HTTP Authorization / x-access-token / URL userinfo: `(?i)(Authorization:\s*(?:Bearer|Basic)\s+)[^\s"']+` -> `\1[REDACTED:credential]`, `x-access-token:[^\s@/]+` -> `x-access-token:[REDACTED:credential]`, `(https?://)[^/\s:@]+:[^/\s@]+@` -> `\1[REDACTED:credential]@`
  - Plus **exact-string replacement** for any secrets registered during a run (`register_secret(raw_token)`), checking longest-first before regexes so partial/custom tokens are always scrubbed even if their prefix format changes.
  - Attach a `logging.Filter` to root/Crowbar loggers AND pass every subprocess line, `traceback.format_exc()`, and `RunEvent` message/payload through `scrubber.scrub(...)` before writing to PostgreSQL or Valkey.
- **Race-Free `Last-Event-ID` Replay + Pub/Sub Deduplication:**
  1. **Emit path (`emit_run_event`):** Scrub `message` and `payload` first. Inside a DB transaction, atomically increment `runs.last_event_seq`:
     `UPDATE runs SET last_event_seq = last_event_seq + 1 WHERE id = :run_id RETURNING last_event_seq`
     Insert `run_events(run_id, seq, event_type, stage, level, message, payload_json)` and `COMMIT`. Immediately after commit, `await valkey.publish(f"crowbar:run:{run_id}:events", serialized_json)`.
  2. **Stream path (`GET /api/runs/{run_id}/events`):**
     - Parse `after_seq = int(request.headers.get("Last-Event-ID") or request.query_params.get("after_seq") or 0)`.
     - **Step A (Subscribe FIRST):** Open Valkey Pub/Sub subscription to `crowbar:run:{run_id}:events` and start draining messages into an in-memory `asyncio.Queue` *before* reading PostgreSQL.
     - **Step B (Replay DB):** Query `SELECT * FROM run_events WHERE run_id = :run_id AND seq > :after_seq ORDER BY seq ASC`. Yield each row as `ServerSentEvent(id=str(row.seq), event=row.event_type, data=row.to_json())` and track `high_water_seq = row.seq`.
     - **Step C (Live Drain + Deduplicate):** Consume from the `asyncio.Queue` with `asyncio.wait_for(..., timeout=15.0)`:
       - Skip any message where `event["seq"] <= high_water_seq` (eliminates duplicates from the subscribe-before-query overlap window).
       - Yield `ServerSentEvent(id=str(seq), event=event_type, data=...)` and update `high_water_seq = seq`.
       - On `asyncio.TimeoutError`, check `await request.is_disconnected()` and yield `ServerSentEvent(comment="heartbeat")` (15s keepalive).
       - Exit cleanly after emitting a terminal status event (`COMPLETED`, `COMPLETED_WITH_TEST_WARNINGS`, `FAILED`, `CANCELLED`) so `EventSource` knows the stream ended.

### Anti-Patterns to Avoid
- **Never embed tokens in git remote URLs (`https://<token>@github.com/...`)**: Git writes the remote URL verbatim into `.git/config`, exposing credentials to Phase 3 containers, `git remote -v`, and exception tracebacks (`[CITED: .planning/research/PITFALLS.md:173-179]`).
- **Never pass `os.environ` into `git` or future sandbox subprocesses**: Build an explicit allowlisted `env` dict (`PATH`, `HOME`, `GIT_TERMINAL_PROMPT`, `GIT_ASKPASS`, `CROWBAR_GIT_TOKEN`) so `ANTHROPIC_API_KEY` or `CROWBAR_ENCRYPTION_KEY` can never leak into subprocesses.
- **Never query PostgreSQL before subscribing to Valkey Pub/Sub on SSE connect**: Events published during the DB query gap are permanently missed by the live stream.
- **Never set `Secure: true` unconditionally on `crowbar_session` cookies**: Self-hosted teams routinely test `compose.yaml` over `http://localhost:3000` or an internal HTTP LAN IP; make `Secure` controlled by `CROWBAR_COOKIE_SECURE` (default `false` for localhost/HTTP, `true` behind HTTPS reverse proxy).

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| SSE HTTP framing & ASGI streaming | Custom `StreamingResponse` string formatter | `fastapi.sse.EventSourceResponse` + `ServerSentEvent` | Handles SSE framing, content-type headers, disconnect handling, and keepalives natively in FastAPI `0.168.0` (`[CITED: tiangolo.com]`). |
| Symmetric token encryption & rotation | Custom AES-CTR / XOR / raw key-ID packer | `cryptography.fernet.MultiFernet` | Handles authenticated encryption (AES-128-CBC + HMAC-SHA256), CSPRNG IVs, and seamless key rotation via `MultiFernet.rotate()` (`[CITED: cryptography.io]`). |
| GitHub REST API client & OAuth exchange | Raw `httpx` GitHub REST wrappers | `githubkit` (`0.18.0`) `OAuthWebAuthStrategy` / `TokenAuthStrategy` | Typed Pydantic models, automatic OAuth code exchange, rate-limit/retry hooks, and raw `X-OAuth-Scopes` header access (`[CITED: pypi.org/project/githubkit]`). |
| Durable LangGraph state persistence | Custom JSON blob table for agent nodes | `langgraph-checkpoint-postgres` (`AsyncPostgresSaver`) | Atomic checkpoint + blob + write storage compatible with Phase 2 `interrupt()` and `Command(resume=...)` (`[CITED: langchain.com]`). |
| Background task queue retry/ACKs | `asyncio.create_task` in FastAPI or `PubSubBroker` | Taskiq `RedisStreamBroker` + PG `heartbeat_at` startup reconciliation | `asyncio.create_task` dies on API restart; `PubSubBroker`/`ListQueueBroker` drop tasks on worker crash (`[CITED: github.com/taskiq-python/taskiq-redis]`). |
| Accessible UI primitives & Tailwind styling | Custom modal/drawer/table focus-trap CSS | `shadcn/ui` + Tailwind CSS v4 + `lucide-react` | Keyboard accessibility, focus management, and React 19 compatibility out of the box (`[CITED: shadcn.com]`). |

**Key insight:** Every custom replacement for `MultiFernet`, `AsyncPostgresSaver`, `RedisStreamBroker`, or `EventSourceResponse` introduces subtle security, race-condition, or crash-recovery edge cases that defeat Phase 1's durability guarantees.

## Common Pitfalls

### Pitfall 1: `AsyncPostgresSaver` + `alembic revision --autogenerate` Table Collision
**What goes wrong:** `AsyncPostgresSaver.setup()` creates `checkpoints`, `checkpoint_blobs`, `checkpoint_writes`, and `checkpoint_migrations`. Running `alembic revision --autogenerate` sees those tables in PostgreSQL without SQLAlchemy models and emits `op.drop_table(...)` in the migration, destroying LangGraph checkpoint state on next `alembic upgrade head` (`[CITED: stackoverflow.com]`).
**How to avoid:** Register `include_object` in `backend/alembic/env.py` returning `False` for `type_ == "table" and name in {"checkpoints", "checkpoint_blobs", "checkpoint_writes", "checkpoint_migrations"}`.
**Warning signs:** Any generated Alembic migration containing `drop_table('checkpoints')`.

### Pitfall 2: Wrong `psycopg` DSN or Missing `autocommit=True` / `dict_row`
**What goes wrong:** Passing `postgresql+psycopg://...` to `psycopg_pool.AsyncConnectionPool` raises a `libpq` URI parse error; omitting `autocommit=True` causes `await checkpointer.setup()` to fail DDL execution; omitting `row_factory=dict_row` causes `TypeError: tuple indices must be integers or slices, not str` at runtime (`[CITED: langchain.com]`).
**How to avoid:** Keep two derived settings properties in `config.py`: `sqlalchemy_database_uri` (`postgresql+psycopg://...`) and `psycopg_conninfo` (`postgresql://...`), and instantiate `AsyncConnectionPool` with `kwargs={"autocommit": True, "row_factory": dict_row, "prepare_threshold": 0}`.
**Warning signs:** Startup crash inside `checkpointer.setup()` or `TypeError` inside `aget_tuple()`.

### Pitfall 3: Windows Git Credential Manager Hijacking `GIT_ASKPASS`
**What goes wrong:** On Windows local dev, Git for Windows has `credential.helper=manager` set in system gitconfig. Even with `GIT_ASKPASS` set, Git invokes `git-credential-manager` first, pops up an interactive OS login dialog or caches credentials locally, breaking automation and polluting local dev state (`[CITED: git-scm.com]`).
**How to avoid:** Always pass `-c credential.helper=` (empty string) and `GIT_TERMINAL_PROMPT=0` on every `git` subprocess call, and use `.cmd` on Windows / LF-only `#!/bin/sh` (`0o700`) on POSIX.
**Warning signs:** `git clone` hanging on Windows or succeeding without executing the `GIT_ASKPASS` script.

### Pitfall 4: SSE Stream Missing or Duplicating Events Across Reconnects
**What goes wrong:** Subscribing to Valkey Pub/Sub *after* running `SELECT * FROM run_events WHERE seq > :after_seq` drops events published during the query window; conversely, replaying without checking `seq <= high_water_seq` prints duplicate log lines (`[CITED: ARCHITECTURE.md / standard PG+PubSub pattern]`).
**How to avoid:** Subscribe to `crowbar:run:{run_id}:events` into an `asyncio.Queue` **first**, query PostgreSQL second, track `high_water_seq`, and drop queued Pub/Sub events with `seq <= high_water_seq`. Also set `X-Accel-Buffering: no` and `Cache-Control: no-cache, no-transform` in the Next.js proxy so reverse proxies flush chunks immediately (`[CITED: nextjs.org]`).
**Warning signs:** Missing initial clone lines on fast runs or log lines appearing twice on SSE reconnect.

### Pitfall 5: Next.js 16 Sync `params` / `cookies()` & Unbounded `Secure` Cookie Flag
**What goes wrong:** Accessing `context.params.id` or `cookies().get(...)` synchronously throws runtime errors in Next.js 16; setting `Secure: true` unconditionally on `crowbar_session` causes browsers to silently discard the session cookie on `http://localhost:3000` (`[CITED: nextjs.org]`).
**How to avoid:** Always `await context.params`, `await cookies()`, `await headers()`; derive cookie `secure` flag from `process.env.CROWBAR_COOKIE_SECURE === "true"` (default `false` for local HTTP Compose, `true` behind TLS).
**Warning signs:** Infinite redirect loop back to `/login` immediately after successful passphrase sign-in on `http://localhost:3000`.

### Pitfall 6: `Taskiq` Infinite Recursion / Missing `is_worker_process` Guard
**What goes wrong:** Using `taskiq-fastapi` without `if not broker.is_worker_process:` around `await broker.startup()` in FastAPI `lifespan` triggers recursive startup loops when `taskiq worker` boots (`[CITED: context7.com/taskiq-fastapi]`).
**How to avoid:** Guard `broker.startup()` / `broker.shutdown()` with `if not broker.is_worker_process:` inside FastAPI `lifespan`, and initialize worker-only startup reconciliation inside `@broker.on_event(TaskiqEvents.WORKER_STARTUP)`.
**Warning signs:** Worker hanging on boot or logging duplicate FastAPI lifespan startup sequences.

## Code Examples

### 1. `AsyncPostgresSaver` + `AsyncConnectionPool` + Alembic `include_object`
```python
# Source: LangGraph AsyncPostgresSaver docs & Alembic include_object pattern
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

async def create_checkpointer(psycopg_conninfo: str) -> tuple[AsyncConnectionPool, AsyncPostgresSaver]:
    pool = AsyncConnectionPool(
        conninfo=psycopg_conninfo,  # MUST be postgresql://..., NOT postgresql+psycopg://...
        min_size=2,
        max_size=10,
        open=False,
        kwargs={
            "autocommit": True,       # Required for checkpointer.setup()
            "row_factory": dict_row,  # Required by AsyncPostgresSaver row mapping
            "prepare_threshold": 0,   # Safe with poolers
        },
    )
    await pool.open()
    checkpointer = AsyncPostgresSaver(pool)
    await checkpointer.setup()
    return pool, checkpointer
```
```python
# alembic/env.py
LANGGRAPH_CHECKPOINT_TABLES = frozenset({
    "checkpoints",
    "checkpoint_blobs",
    "checkpoint_writes",
    "checkpoint_migrations",
})

def include_object(object, name, type_, reflected, compare_to):
    if type_ == "table" and name in LANGGRAPH_CHECKPOINT_TABLES:
        return False
    return True
```

### 2. Taskiq `RedisStreamBroker` + FastAPI Lifespan + Startup Recovery
```python
# Source: taskiq-redis & taskiq-fastapi official integration patterns
from contextlib import asynccontextmanager
from fastapi import FastAPI
from taskiq import TaskiqEvents, TaskiqState
from taskiq_redis import RedisStreamBroker
import taskiq_fastapi

broker = RedisStreamBroker(
    url=settings.valkey_url,               # e.g., redis://valkey:6379/0
    queue_name="crowbar:runs",
    consumer_group_name="crowbar-workers",
    idle_timeout=600_000,                  # 10 min before XAUTOCLAIM reclaims stale PEL entries
)

@broker.on_event(TaskiqEvents.WORKER_STARTUP)
async def on_worker_startup(state: TaskiqState) -> None:
    pool, checkpointer = await create_checkpointer(settings.psycopg_conninfo)
    state.pg_pool = pool
    state.checkpointer = checkpointer
    await reconcile_orphaned_runs(checkpointer)

@broker.on_event(TaskiqEvents.WORKER_SHUTDOWN)
async def on_worker_shutdown(state: TaskiqState) -> None:
    if hasattr(state, "pg_pool"):
        await state.pg_pool.close()

@asynccontextmanager
async def lifespan(app: FastAPI):
    pool, checkpointer = await create_checkpointer(settings.psycopg_conninfo)
    app.state.pg_pool = pool
    app.state.checkpointer = checkpointer
    if not broker.is_worker_process:
        await broker.startup()
    yield
    if not broker.is_worker_process:
        await broker.shutdown()
    await pool.close()

app = FastAPI(title="Crowbar Control Plane", lifespan=lifespan)
taskiq_fastapi.init(broker, "crowbar.main:app")
```

### 3. Cross-Platform Ephemeral `GIT_ASKPASS` Shallow Clone & Post-Clone Audit
```python
import asyncio
import os
import shutil
import stat
import sys
import tempfile
from pathlib import Path

async def shallow_clone_with_askpass(
    repo_url: str,
    branch: str,
    dest_dir: Path,
    token: str | None,
    scrubber: "SecretScrubber",
) -> str:
    if "@" in repo_url.split("://", 1)[-1]:
        raise ValueError("Repository URL must not embed credentials")

    clean_env = {
        "PATH": os.environ.get("PATH", ""),
        "HOME": os.environ.get("HOME", os.environ.get("USERPROFILE", "")),
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_CONFIG_NOSYSTEM": "1",
    }

    tmp_dir = Path(tempfile.mkdtemp(prefix="crowbar_askpass_"))
    script_path: Path | None = None
    try:
        if token:
            scrubber.register_secret(token)
            clean_env["CROWBAR_GIT_TOKEN"] = token
            if sys.platform == "win32":
                script_path = tmp_dir / "askpass.cmd"
                script_path.write_text(
                    '@echo off\r\n'
                    'set "P=%~1"\r\n'
                    'if /I "%P:~0,8%"=="Username" (\r\n'
                    '  echo x-access-token\r\n'
                    ') else (\r\n'
                    '  echo(%CROWBAR_GIT_TOKEN%\r\n'
                    ')\r\n',
                    encoding="utf-8",
                )
            else:
                script_path = tmp_dir / "askpass.sh"
                script_path.write_text(
                    '#!/bin/sh\n'
                    'case "$1" in\n'
                    '  Username*) printf "x-access-token\\n" ;;\n'
                    '  *) printf "%s\\n" "$CROWBAR_GIT_TOKEN" ;;\n'
                    'esac\n',
                    encoding="utf-8",
                    newline="\n",
                )
                os.chmod(script_path, stat.S_IRWXU)  # 0700
            clean_env["GIT_ASKPASS"] = str(script_path)

        proc = await asyncio.create_subprocess_exec(
            "git", "-c", "credential.helper=",
            "clone", "--depth", "1", "--branch", branch, "--single-branch",
            "--", repo_url, str(dest_dir),
            env=clean_env,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await proc.communicate()
        if proc.returncode != 0:
            safe_err = scrubber.scrub((stderr or stdout).decode("utf-8", errors="replace"))
            raise RuntimeError(f"git clone failed (exit {proc.returncode}): {safe_err}")

        # Verify .git/config contains zero credentials
        git_config = (dest_dir / ".git" / "config").read_text(encoding="utf-8")
        for line in git_config.splitlines():
            if "url =" in line and "@" in line:
                raise RuntimeError("Post-clone invariant violation: '@' found in .git/config remote URL")
        if token and token in git_config:
            raise RuntimeError("Post-clone invariant violation: token found in .git/config")

        sha_proc = await asyncio.create_subprocess_exec(
            "git", "-C", str(dest_dir), "rev-parse", "HEAD",
            env=clean_env,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        sha_out, _ = await sha_proc.communicate()
        return sha_out.decode("utf-8").strip()
    finally:
        if script_path and script_path.exists():
            script_path.unlink(missing_ok=True)
        shutil.rmtree(tmp_dir, ignore_errors=True)
```

### 4. FastAPI `fastapi.sse.EventSourceResponse` with Race-Free Replay & 15s Heartbeat
```python
# Source: FastAPI native fastapi.sse docs + PG/Valkey subscribe-before-query pattern
import asyncio
import json
from collections.abc import AsyncIterable
from fastapi import APIRouter, Request
from fastapi.sse import EventSourceResponse, ServerSentEvent

router = APIRouter()

@router.get("/api/v1/runs/{run_id}/events", response_class=EventSourceResponse)
async def stream_run_events(
    run_id: str,
    request: Request,
    after_seq: int = 0,
) -> AsyncIterable[ServerSentEvent]:
    last_id = request.headers.get("Last-Event-ID")
    cursor = int(last_id) if last_id and last_id.isdigit() else after_seq

    queue: asyncio.Queue[dict] = asyncio.Queue()
    channel = f"crowbar:run:{run_id}:events"
    pubsub = request.app.state.valkey.pubsub()
    await pubsub.subscribe(channel)  # 1. Subscribe BEFORE querying PostgreSQL

    async def reader():
        async for msg in pubsub.listen():
            if msg["type"] == "message":
                await queue.put(json.loads(msg["data"]))

    listener_task = asyncio.create_task(reader())
    high_water = cursor
    try:
        # 2. Replay persisted events from PostgreSQL
        persisted = await fetch_run_events_after(request.app.state.db, run_id, cursor)
        for ev in persisted:
            high_water = max(high_water, ev.seq)
            yield ServerSentEvent(
                id=str(ev.seq),
                event=ev.event_type,
                data=ev.model_dump_json(),
            )
            if ev.is_terminal:
                return

        # 3. Drain live Valkey events deduplicated against high_water
        while True:
            if await request.is_disconnected():
                break
            try:
                ev_data = await asyncio.wait_for(queue.get(), timeout=15.0)
            except asyncio.TimeoutError:
                yield ServerSentEvent(comment="heartbeat")
                continue

            seq = int(ev_data["seq"])
            if seq <= high_water:
                continue
            high_water = seq
            yield ServerSentEvent(
                id=str(seq),
                event=ev_data["event_type"],
                data=json.dumps(ev_data),
            )
            if ev_data.get("is_terminal"):
                break
    finally:
        listener_task.cancel()
        await pubsub.unsubscribe(channel)
        await pubsub.aclose()
```

### 5. Next.js 16 SSE Proxy Route Handler (`/api/runs/[id]/events/route.ts`)
```typescript
// Source: Next.js 16 async Route Handler + anti-buffering SSE proxy pattern
import { NextRequest } from "next/server";
import { cookies } from "next/headers";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

export async function GET(
  request: NextRequest,
  context: { params: Promise<{ id: string }> }
) {
  const { id } = await context.params;
  const cookieStore = await cookies();
  const sessionToken = cookieStore.get("crowbar_session")?.value;

  if (!sessionToken && process.env.CROWBAR_DEV_BYPASS_AUTH !== "true") {
    return new Response("Unauthorized", { status: 401 });
  }

  const upstreamUrl = new URL(`${process.env.CROWBAR_API_URL}/api/v1/runs/${id}/events`);
  const afterSeq = request.nextUrl.searchParams.get("after_seq");
  if (afterSeq) upstreamUrl.searchParams.set("after_seq", afterSeq);

  const headers: Record<string, string> = { Accept: "text/event-stream" };
  if (sessionToken) headers["Authorization"] = `Bearer ${sessionToken}`;
  const lastEventId = request.headers.get("Last-Event-ID");
  if (lastEventId) headers["Last-Event-ID"] = lastEventId;

  const upstream = await fetch(upstreamUrl, { headers, cache: "no-store" });
  if (!upstream.ok || !upstream.body) {
    return new Response(upstream.statusText, { status: upstream.status });
  }

  const reader = upstream.body.getReader();
  const stream = new ReadableStream({
    async start(controller) {
      request.signal.addEventListener("abort", () => {
        reader.cancel().catch(() => {});
      });
      try {
        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          controller.enqueue(value);
        }
      } finally {
        controller.close();
      }
    },
    cancel() {
      reader.cancel().catch(() => {});
    },
  });

  return new Response(stream, {
    headers: {
      "Content-Type": "text/event-stream",
      "Cache-Control": "no-cache, no-transform",
      Connection: "keep-alive",
      "X-Accel-Buffering": "no",
    },
  });
}
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `sse-starlette` manual dependency | FastAPI native `fastapi.sse.EventSourceResponse` | FastAPI `0.135.0+` (2025/2026) | Fewer dependencies; native `ServerSentEvent` Pydantic serialization. |
| Sync `psycopg2` + `PostgresSaver` | `psycopg` v3 + `AsyncConnectionPool` + `AsyncPostgresSaver` | LangGraph v1 / checkpoint-postgres v3 | Unified async driver shared with SQLAlchemy `postgresql+psycopg://`. |
| Next.js sync `params.id` / `cookies()` | Async `await context.params` / `await cookies()` | Next.js 15 / 16 | Synchronous access fails at runtime in Next.js 16. |
| Tailwind v3 `tailwind.config.ts` | Tailwind CSS v4 `@import "tailwindcss"` + `@theme inline` | Tailwind v4 / shadcn CLI | `components.json` sets `"tailwind": { "config": "" }`. |

**Deprecated/outdated:**
- `@app.on_event("startup")` in FastAPI: replaced by `@asynccontextmanager async def lifespan(app: FastAPI)`.
- `ListQueueBroker` for crash-resilient Taskiq jobs: lacks ACK/reclaim (`XAUTOCLAIM`); use `RedisStreamBroker`.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Live npm/PyPI registry download metrics, publish age, and `gsd_run query package-legitimacy check` were not executed in this sandbox due to network/permission restrictions (`STACK.md` versions assumed valid). | Package Legitimacy Audit / Standard Stack | Low for mainstream packages (`fastapi`, `sqlalchemy`, `next`, `react`), but `uv lock` / `npm install` during Wave 0 must resolve exact compatible patch versions. |
| A2 | `taskiq-redis` `RedisStreamBroker` handles Valkey `9.2.2` `XREADGROUP`/`XACK`/`XAUTOCLAIM` identically to Redis 7.2+ without protocol errors. | Standard Stack / Pattern 2 | Medium — Valkey preserves Redis 7.2 RESP3/Stream commands, but an integration smoke test against `valkey/valkey:9.2.2-alpine` in Wave 1 should confirm `XAUTOCLAIM` behavior. |
| A3 | `githubkit` `0.18.0` `OAuthWebAuthStrategy` accepts `client_code` and exposes `response.headers.get("x-oauth-scopes", "")` on `async_get_authenticated()`. | Pattern 4 / GitHub Client | Low — verified via web search docs, confirm signature in Python `3.14` env during Wave 1. |

## Open Questions

1. **`tecnativa/docker-socket-proxy` `EXEC` vs `VOLUMES` flags for Phase 3 preparation**
   - What we know: `01-CONTEXT.md:48` specifies `tecnativa/docker-socket-proxy` scoped to container/image/network/exec APIs (`CONTAINERS=1`, `IMAGES=1`, `NETWORKS=1`, `EXEC=1`, `POST=1`), and `api`/`web` never mount the Docker socket.
   - What's unclear: Whether `tecnativa/docker-socket-proxy` needs `privileged: true` on the host OS (required on SELinux hosts like Fedora/RHEL, not required on Docker Desktop Windows/macOS or standard Ubuntu).
   - Recommendation: Omit `privileged: true` by default in `compose.yaml` (following `PITFALLS.md` caution against privileged containers) and document a commented note in `compose.yaml` for SELinux hosts (`security_opt: [label:disable]`). Keep `VOLUMES=0`, `SWARM=0`, `SECRETS=0`, `SYSTEM=0`, `AUTH=0`.

2. **Next.js `web` ↔ `api` Internal Auth Secret**
   - What we know: Next.js BFF validates the `HttpOnly` `crowbar_session` cookie and proxies requests to FastAPI (`http://api:8000`).
   - What's unclear: Whether FastAPI verifies the *same* `PyJWT` (`CROWBAR_JWT_SECRET`) directly from the `Authorization: Bearer` header forwarded by the BFF.
   - Recommendation: **Yes** — share `CROWBAR_JWT_SECRET` between `web` and `api` (with FastAPI minting the JWT on login/OAuth and verifying it on every `/api/v1/*` request via `Depends(get_current_user)`). This gives defense-in-depth if `api` is exposed locally during dev (`localhost:8000`) while still keeping the JWT opaque inside an `HttpOnly` cookie from the browser's perspective.

## Environment Availability

Probed directly on the local Windows workstation during research:

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| `uv` | Backend/worker package & venv management | ✓ | `0.10.2` (`C:\Users\shrey\.local\bin\uv.exe`) |Note: `STACK.md` targets `0.13.15` in Docker images (`ghcr.io/astral-sh/uv`); local `0.10.2` works for local dev or can be updated via `uv self update`. |
| `python` | Control plane Python 3.14 | ✓ | `3.14.8` (`C:\Users\shrey\AppData\Local\Programs\Python\Python314\python.exe`) | Note: Windows Store alias `python3.exe` failed (`ResourceUnavailable`); invoke `uv run python` or `python`, never `python3` on Windows. |
| `node` / `npm` | Next.js `16.5.1` dashboard & BFF | ✓ | Node `v24.12.0` / npm `11.6.2` | — |
| `git` | Host-side shallow clone (`GIT_ASKPASS`) | ✓ | `2.50.1.windows.1` | — |
| `docker` CLI | `compose.yaml` & Phase 3 readiness | ✓ (CLI only) | `29.2.0` | Daemon was **not running** during probe (`docker info` exit 1). Start Docker Desktop before running Compose / PostgreSQL / Valkey integration tests. |

**Missing / Offline Dependencies:**
- Docker daemon (`postgres:18.7-alpine`, `valkey/valkey:9.2.2-alpine`, `tecnativa/docker-socket-proxy`): Docker Desktop must be started prior to running containerized integration tests or `docker compose up`.

## Validation Architecture

> `workflow.nyquist_validation` is `true` (`[VERIFIED: .planning/config.json:27]`).

### Test Framework
| Property | Value |
|----------|-------|
| Backend Framework | `pytest >= 9.2.0` + `pytest-asyncio` + `httpx.AsyncClient` (`ASGITransport`) |
| Frontend Checks | TypeScript (`npx tsc --noEmit`), ESLint (`npm run lint`), Next.js production build (`npm run build`) |
| Config files | `backend/pyproject.toml` (`[tool.pytest.ini_options]`, `asyncio_mode = "auto"`) — Wave 0 |
| Quick run command | `uv run --directory backend pytest -q` |
| Full suite command | `uv run --directory backend pytest -v && npm --prefix web run lint && npm --prefix web exec tsc -- --noEmit` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| **AUTH-01** | Passphrase / dev-bypass login issues `HttpOnly` `PyJWT` cookie; OAuth callback verifies `state`; `githubkit` mock validates PAT & lists repos without returning raw token; private repo requires `github_connection_id` | unit + API integration | `uv run --directory backend pytest tests/test_auth_and_connections.py -v` | ❌ Wave 0 |
| **AUTH-02** | `MultiFernet` round-trip & missing-key fail-fast; `GIT_ASKPASS` shallow clone against bare/local/mock git repo pins `base_commit_sha`; `.git/config` contains zero `@` or token strings; Windows/Linux askpass cleanup in `finally` | integration | `uv run --directory backend pytest tests/test_git_clone_askpass.py -v` | ❌ Wave 0 |
| **AUTH-03** | `SecretScrubber` redacts `ghp_`, `github_pat_`, `gho_`, `sk-`, `sk-ant-`, `Authorization: Bearer/Basic`, `x-access-token:`, URL userinfo, and registered active secrets; deliberately failing private clone with fake PAT asserts zero token leakage in `run_events` & SSE output | unit + regression | `uv run --directory backend pytest tests/test_secret_scrubber.py -v` | ❌ Wave 0 |
| **PLAN-01** | Full 14-state `RunState` enum + `ALLOWED_TRANSITIONS` guard rejects invalid transitions; `AsyncPostgresSaver` persists checkpoints; Alembic `autogenerate` check ignores LangGraph tables; worker startup reconciles orphaned `CLONING`/`AUDITING` runs cleanly across simulated restart | integration (PG + Valkey) | `uv run --directory backend pytest tests/test_state_machine_and_recovery.py -v` | ❌ Wave 0 |
| **PLAN-02** | Atomic `run_events` `seq` allocation; SSE endpoint replays `seq > Last-Event-ID`, deduplicates Valkey overlap, emits 15s keepalive `: heartbeat`; historical runs pagination endpoint; Next.js BFF typecheck/build & SSE proxy headers check | integration + build | `uv run --directory backend pytest tests/test_sse_replay.py -v && npm --prefix web run build` | ❌ Wave 0 |

### Sampling Rate
- **Per task commit:** `uv run --directory backend pytest -q` (unit + mocked ASGI tests, < 15s)
- **Per wave merge:** Full backend suite (including PG/Valkey integration tests when Docker is running) + `npm --prefix web exec tsc -- --noEmit` + `npm --prefix web run lint`
- **Phase gate:** Full suite + `docker compose config` + `npm --prefix web run build` green before `/gsd-verify-work`

### Wave 0 Gaps
- [ ] `backend/pyproject.toml` + `backend/tests/conftest.py` (shared async client, test `MultiFernet` key, scrubber fixture, temp bare git repo fixture, optional PG/Valkey testcontainers or compose test DB)
- [ ] `backend/tests/test_auth_and_connections.py` — covers `AUTH-01`
- [ ] `backend/tests/test_git_clone_askpass.py` — covers `AUTH-02`
- [ ] `backend/tests/test_secret_scrubber.py` — covers `AUTH-03`
- [ ] `backend/tests/test_state_machine_and_recovery.py` — covers `PLAN-01`
- [ ] `backend/tests/test_sse_replay.py` — covers `PLAN-02`
- [ ] `web/` Next.js scaffold + `tsc --noEmit` / `eslint` / `next build` verification

## Security Domain

> `security_enforcement` is `true` (`[VERIFIED: .planning/config.json:52]`).

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|------------------|
| **V2 Authentication** | yes | GitHub OAuth Authorization Code with `state` nonce OR `CROWBAR_ADMIN_PASSPHRASE` (`hmac.compare_digest`), explicit `CROWBAR_DEV_BYPASS_AUTH=true` strictly gated off in production. |
| **V3 Session Management** | yes | `PyJWT` (`HS256`) stored in `HttpOnly`, `SameSite=Lax` cookie via Next.js BFF; logout clears cookie; double-submit CSRF cookie + `X-Crowbar-CSRF` + `Origin`/`Host` check on state-changing routes. |
| **V4 Access Control** | yes | Single-team authenticated boundary (`Depends(get_current_user)` on all `/api/v1/*` routes except `/health` and login/OAuth endpoints); `docker-socket-proxy` isolated exclusively to `worker` network. |
| **V5 Input Validation** | yes | Strict Pydantic v2 schemas for repo URLs (HTTPS-only `https://github.com/...` or `owner/repo` regex; reject `file://`, `ssh://`, `ext::`, and URLs containing `@` userinfo!), branch names (reject `--` leading flags to prevent git option injection!). |
| **V6 Cryptography** | yes | `cryptography.fernet.MultiFernet` with `CROWBAR_ENCRYPTION_KEY` for at-rest token encryption; `PyJWT` `HS256` with 256-bit `CROWBAR_JWT_SECRET`; fail-fast startup validation. |

### Known Threat Patterns for FastAPI + Next.js BFF + Git Clone Stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| **Git argument injection (`--upload-pack=...`) via branch/URL** | Tampering / RCE | Validate `repo_url` strictly against `^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:\.git)?$` and `branch` against `^(?!-)[A-Za-z0-9._/-]+$`; pass `--` before positional `repo_url` and `dest_dir` in `git clone` (`git clone ... -- <url> <dest>`). |
| **GitHub PAT/OAuth leakage in `.git/config`, tracebacks, or SSE** | Information Disclosure | Ephemeral `0700` `GIT_ASKPASS` + `-c credential.helper=`, `.git/config` post-clone `@`/token assertion, `SecretScrubber` wrapping all logs, tracebacks, and `run_events`. |
| **CSRF on `/api/runs` or `/api/connections` via `HttpOnly` cookie** | Elevation of Privilege | `SameSite=Lax` + double-submit `X-Crowbar-CSRF` header + `Origin` verification in Next.js BFF mutating routes. |
| **OAuth Login CSRF on `/api/auth/github/callback`** | Spoofing | Cryptographic `state` parameter stored in `HttpOnly` cookie on `/start` and compared with `timingSafeEqual` on `/callback`. |
| **Docker socket exposure to `web`/`api`** | Elevation of Privilege | Mount `/var/run/docker.sock` **only** into `tecnativa/docker-socket-proxy` (`CONTAINERS=1,IMAGES=1,NETWORKS=1,EXEC=1,POST=1`) on an internal `sandbox-control` network accessible solely by `worker`. |

## Sources

### Primary (HIGH confidence)
- [FastAPI Official Docs (`tiangolo.com`)](https://fastapi.tiangolo.com/tutorial/server-sent-events/) — Native `fastapi.sse.EventSourceResponse`, `ServerSentEvent`, 15s keepalive behavior.
- [LangGraph Persistence Docs (`langchain.com`)](https://langchain-ai.github.io/langgraph/) — `AsyncPostgresSaver` with `psycopg_pool.AsyncConnectionPool`, `autocommit=True`, `row_factory=dict_row`, `.setup()`.
- [Next.js Official Docs (`nextjs.org`)](https://nextjs.org/docs) — Next.js 15/16 async `params`, `cookies()`, `headers()`, `output: "standalone"`, Route Handler streaming.
- [Astral `uv` Docker Guide (`docs.astral.sh`)](https://docs.astral.sh/uv/guides/integration/docker/) — Multi-stage `uv sync --frozen --no-install-project --no-dev` + `UV_COMPILE_BYTECODE=1` + `UV_LINK_MODE=copy`.
- [Python `cryptography` Docs (`cryptography.io`)](https://cryptography.io/en/latest/fernet/) — `Fernet` and `MultiFernet` key rotation.
- [Git Credential Documentation (`git-scm.com`)](https://git-scm.com/docs/gitcredentials) — `GIT_ASKPASS`, `GIT_TERMINAL_PROMPT=0`, `-c credential.helper=`.
- [shadcn/ui Tailwind v4 Docs (`ui.shadcn.com`)](https://ui.shadcn.com/docs/tailwind-v4) — `components.json` with `"config": ""` and `@theme inline`.
- In-repo planning specs: `.planning/PROJECT.md`, `.planning/REQUIREMENTS.md`, `.planning/ROADMAP.md`, `.planning/research/STACK.md`, `.planning/research/ARCHITECTURE.md`, `.planning/research/PITFALLS.md`, `.planning/phases/01-control-plane-foundation-auth-durable-state-machine/01-CONTEXT.md`, `.planning/config.json`, `GEMINI.md`.

### Secondary (MEDIUM confidence)
- `taskiq-redis` (`github.com/taskiq-python/taskiq-redis`) & `taskiq-fastapi` (`context7.com`) — `RedisStreamBroker` (`consumer_group_name`, `idle_timeout`, `XAUTOCLAIM`), `TaskiqEvents.WORKER_STARTUP`, `broker.is_worker_process` guard.
- `githubkit` (`pypi.org/project/githubkit`) — `OAuthWebAuthStrategy`, `TokenAuthStrategy`, `async_get_authenticated`, `X-OAuth-Scopes` header extraction.
- `tecnativa/docker-socket-proxy` (`github.com/Tecnativa/docker-socket-proxy`) — `CONTAINERS`, `IMAGES`, `NETWORKS`, `EXEC`, `POST` allowlist flags.
- Alembic `include_object` filtering (`stackoverflow.com`) — Excluding externally managed LangGraph checkpoint tables.

### Tertiary (LOW confidence)
- Live registry download statistics / publish dates were not directly probed in this session due to sandbox command runner network restrictions; package versions derive from `.planning/research/STACK.md` (researched 2026-12-15).

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH (anchored to `STACK.md` + official framework documentation; Wave 0 `uv lock`/`npm ci` confirms exact registry resolution)
- Architecture & Durable State Machine: HIGH (`AsyncPostgresSaver` pool flags, Alembic `include_object`, `RedisStreamBroker`, subscribe-before-query SSE deduplication verified)
- Security & `GIT_ASKPASS`: HIGH (`-c credential.helper=`, Windows `.cmd` vs POSIX LF `0o700`, `SecretScrubber`, `git clone --` option-injection guard)
- Pitfalls & Validation: HIGH (mapped directly to all 5 Phase 1 requirements `AUTH-01`..`PLAN-02`)

**Research date:** 2026-12-15
**Valid until:** 2027-01-14 (30 days for stable control-plane patterns)
