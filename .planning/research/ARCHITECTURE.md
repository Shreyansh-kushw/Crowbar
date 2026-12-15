# Architecture Research

**Domain:** AI-Powered Legacy Python Modernization Agent & Self-Hosted Web Dashboard (Crowbar)
**Researched:** 2026-12-15
**Confidence:** MEDIUM (synthesized from verified industry patterns for HITL coding agents, Python AST/CST tooling, PyPI APIs, and Docker sandboxing; greenfield target with no existing codebase yet)

## Standard Architecture

Crowbar follows a **Two-Stage Control-Plane / Execution-Plane Architecture** backed by a **Database-Backed Durable State Machine**. Because repository-scale code modernization combines untrusted legacy code execution with high-blast-radius LLM edits, the architecture enforces two strict boundaries:

1. **Temporal & Permission Boundary (Stage 1 vs. Stage 2):** Stage 1 operates strictly **read-only** on a cloned workspace (AST inspection, dependency resolution, live docs retrieval, plan synthesis) and halts at a durable `AWAITING_APPROVAL` checkpoint. Write tools, Docker mutation/test execution, and GitHub branch/PR creation unlock only after explicit human approval of an immutable plan snapshot.
2. **Process & Kernel Boundary (Control Plane vs. Sandbox Data Plane):** The orchestrator, LLM calls, GitHub credentials, and database live in the **Control Plane**. All legacy code, `pip`/`uv` installs, characterization test runs, and `pytest` verification execute inside ephemeral, resource-capped **Docker Sandboxes** with zero host credential access.

### System Overview

```
┌──────────────────────────────────────────────────────────────────────────────┐
│                           PRESENTATION LAYER                                 │
│  ┌────────────────────────────────────────────────────────────────────────┐  │
│  │  Frontend Web Dashboard (Repo Onboarding, Audit & Diff Plan Reviewer,  │  │
│  │  Scope Toggles, Live SSE Execution Stream, Test & PR Verification UI)  │  │
│  └───────────────────────────────────┬────────────────────────────────────┘  │
├──────────────────────────────────────┼───────────────────────────────────────┤
│                        CONTROL PLANE (REST + SSE)                            │
│  ┌───────────────────────────────────▼────────────────────────────────────┐  │
│  │              Backend API & Durable Workflow Orchestrator               │  │
│  │  [Auth/Token Vault]   [State Machine Guard]   [SSE Event Publisher]    │  │
│  └──────┬─────────────────┬──────────────────┬──────────────────┬─────────┘  │
│         │                 │                  │                  │            │
│  ┌──────▼───────┐  ┌──────▼────────┐  ┌──────▼─────────┐  ┌─────▼─────────┐  │
│  │ Static / AST │  │  Hybrid Docs  │  │ LLM Migration  │  │    GitHub     │  │
│  │   Analyzer   │  │   Retriever   │  │     Engine     │  │    Adapter    │  │
│  │ (Ruff,LibCST,│  │ (PyPI JSON,   │  │ (Plan Synth,   │  │ (OAuth/PAT,   │  │
│  │  packaging)  │  │  Playbooks,   │  │  Codemod+LLM,  │  │  Clone/Branch,│  │
│  │              │  │  Live Search) │  │  Repair Loop)  │  │  PR Publisher)│  │
│  └──────────────┘  └───────────────┘  └────────────────┘  └───────────────┘  │
├──────────────────────────────────────┼───────────────────────────────────────┤
│                    EXECUTION DATA PLANE (UNTRUSTED)                          │
│  ┌───────────────────────────────────▼────────────────────────────────────┐  │
│  │                      Docker Sandbox Runner                             │  │
│  │  - Ephemeral Python 3.x / 3.12+ containers (cgroups, pids, no-privs)  │  │
│  │  - Phase A: Dependency wheel build (egress-allowlisted / proxy)        │  │
│  │  - Phase B: Test & characterization run (network_mode="none")          │  │
│  └────────────────────────────────────────────────────────────────────────┘  │
├──────────────────────────────────────────────────────────────────────────────┤
│                          PERSISTENCE & WORKSPACES                            │
│  ┌────────────────────┐  ┌──────────────────────┐  ┌──────────────────────┐  │
│  │  Run / Plan State  │  │  Docs & Playbook     │  │  Ephemeral Git       │  │
│  │  DB (SQLite/PG)    │  │  Cache (ETag/TTL)    │  │  Workspaces (/runs)  │  │
│  └────────────────────┘  └──────────────────────┘  └──────────────────────┘  │
└──────────────────────────────────────────────────────────────────────────────┘
```

### Component Responsibilities

| Component | Responsibility | Typical Implementation |
|-----------|----------------|------------------------|
| **Frontend Web Dashboard** | Repo connection (OAuth/PAT), interactive audit report & upgrade plan review (approve/reject/scope items), live run progress/log streaming, test report & PR status view | React / Next.js or Vite SPA consuming REST + `EventSource` (SSE) |
| **Backend API & Orchestrator** | Enforces state machine transitions, dispatches async background jobs, streams SSE events, protects secrets (GitHub tokens, LLM keys never reach Docker) | Python FastAPI + durable worker queue (DB-backed runner / ARQ / Celery / Temporal) |
| **Persistent Run/Plan State** | Source of truth for `Runs`, `AuditFindings`, `UpgradePlans`, `PlanItems`, `Approvals`, `FileDiffs`, `SandboxRuns`, and append-only `RunLogs` | SQLite (WAL mode) for single-node self-hosted v1; PostgreSQL when multi-worker concurrency is needed |
| **Static / AST Analyzer** | Parses manifests (`requirements.txt`, `pyproject.toml`, `poetry.lock`, `setup.py`), builds internal import DAG, runs Ruff `UP`/lint rules and LibCST visitors to detect deprecated stdlib/SDK calls | `packaging`, `tomllib`, `ruff`, `libcst` |
| **Hybrid Docs Retriever** | Resolves package versions/metadata via PyPI APIs, loads curated versioned migration playbooks, falls back to live official docs/web search, returns cited doc chunks | `httpx` + PyPI JSON & PEP 691/658 Simple API + local Markdown playbooks + search adapter + SQLite/disk cache |
| **LLM Migration Engine** | Stage 1: synthesizes human-reviewable Upgrade Plan from AST + docs. Stage 2: orchestrates Ruff/LibCST deterministic passes, scoped AST-chunk LLM rewrites, and compiler/test self-healing; separates characterization test generation | Structured-output LLM client + LibCST splicer + separate test-gen prompt pipeline |
| **Docker Sandbox Runner** | Manages ephemeral container lifecycles, builds legacy & target Python envs, runs baseline tests / characterization capture / post-migration tests, collects real exit codes & JUnit/stdout | Docker SDK (`docker-py`) or subprocess CLI with `mem_limit`, `cpus`, `pids_limit`, `no-new-privileges`, `network_mode="none"` for test execution |
| **GitHub Adapter** | Handles OAuth/PAT verification, repo listing, authenticated shallow/branch cloning, isolated branch creation (`crowbar/modernize-<run_id>`), atomic commits, and PR creation with audit + test evidence | GitHub REST/GraphQL API (`httpx` / `PyGithub`) + `git` CLI with transient credential helper |

## Recommended Project Structure

A modular monolith backend (Python, matching the target domain so AST/LibCST/Ruff/packaging libraries run natively in-process) paired with a clean web frontend and curated playbook assets:

```
crowbar/
├── backend/
│   ├── api/                    # FastAPI routers: repos, runs, plans, sse streams, webhooks/auth
│   ├── orchestrator/           # State machine definitions, durable job runner, stage guards
│   ├── persistence/            # SQLAlchemy models, migrations (Alembic), state & log repositories
│   ├── analyzer/               # Manifest parsers, dependency graph, Ruff runner, LibCST visitors
│   ├── docs_retriever/         # PyPI JSON/PEP-691 client, playbook loader, web search fallback, cache
│   ├── migration_engine/       # Stage 1 planner, deterministic codemods, LLM chunk rewriter, repair loop
│   ├── test_generator/         # Isolated characterization/smoke test generator (AST sigs + Golden Master)
│   ├── sandbox/                # Docker container lifecycle, image builder, cgroup/network policies, log parser
│   ├── github_adapter/         # OAuth/PAT vault, git workspace manager, branch/commit/PR publisher
│   └── core/                   # Config, structured logging, secret masking, domain schemas (Pydantic)
├── playbooks/                  # Curated versioned migration guides (e.g., pydantic-v1-v2.md, sqlalchemy-1.4-2.0.md)
├── sandbox_images/             # Base Dockerfiles for legacy (3.7/3.8) and target (3.12+) test environments
├── frontend/
│   ├── src/
│   │   ├── pages/              # ConnectRepo, RunDetail, AuditPlanReview, VerificationReport
│   │   ├── components/         # DiffViewer, PlanItemChecklist, SandboxLogTerminal, CitationBadge
│   │   └── hooks/              # useRunStream (SSE EventSource), useApi
└── docker-compose.yml          # Self-hosted deployment: backend, worker, frontend, Postgres/volume
```

### Structure Rationale

- **Python Backend Monolith:** Keeping `analyzer/`, `migration_engine/`, `test_generator/`, and `sandbox/` in Python lets Crowbar invoke `libcst`, `packaging`, `ast`, and `ruff` directly in-process without cross-language IPC overhead, while separating modules by strict internal interfaces.
- **`playbooks/` as Versioned Assets:** Curated migration playbooks live outside Python code as structured Markdown with frontmatter (`package`, `from_version`, `to_version`, `breaking_patterns`) so engineers can audit, update, and cite them cleanly without redeploying orchestration logic.
- **`sandbox_images/` Isolated from App Dockerfile:** Test runner images (`python:3.8-slim`, `python:3.12-slim` with `pytest`, `uv`/`pip`) are built/cached separately from the Crowbar control-plane image so untrusted repo dependencies never pollute Crowbar's own runtime.
- **Explicit `test_generator/` vs `migration_engine/` Split:** Physically separating characterization test generation from code refactoring prevents shared prompt context and enforces the rule against validating refactored code with tests written in the same LLM pass.

## Architectural Patterns

### Pattern 1: Two-Stage Durable State Machine (HITL Gate)

**What:** Model every modernization run as an explicit finite state machine persisted in the database after every transition. Stage 1 (`CLONING` → `AUDITING` → `PLANNING`) halts at `AWAITING_APPROVAL`. Stage 2 (`PREPARING_SANDBOX` → `BASELINE_TESTING` → `MIGRATING` → `VERIFYING` → `PUBLISHING_PR`) cannot start unless a persisted `PlanApproval` record exists matching the exact plan revision hash.

**When to use:** Mandatory for Crowbar. LLM migrations often take minutes and pause indefinitely waiting for human review; in-memory `BackgroundTasks` alone lose state on container restart and risk executing unapproved writes.

**Trade-offs:** Adds schema and transition-guard boilerplate upfront, but eliminates half-migrated zombie branches, supports crash recovery, and gives the frontend a deterministic status model.

```
                     ┌─────────────────┐
                     │     QUEUED      │
                     └────────┬────────┘
                              ▼
                     ┌─────────────────┐
                     │     CLONING     │
                     └────────┬────────┘
                              ▼
                     ┌─────────────────┐
                     │    AUDITING     │  (Read-only: AST, manifests, PyPI, docs)
                     └────────┬────────┘
                              ▼
                     ┌─────────────────┐
                     │    PLANNING     │  (Synthesize cited UpgradePlan)
                     └────────┬────────┘
                              ▼
                  ┌───────────────────────┐
       ┌──────────│   AWAITING_APPROVAL   │◄─────────┐
       │          └───────────┬───────────┘          │
       ▼ (Reject)             ▼ (Approve hash)       │ (Modify scope)
┌─────────────┐   ┌───────────────────────┐          │
│  CANCELLED  │   │   PREPARING_SANDBOX   │──────────┘
└─────────────┘   └───────────┬───────────┘
                              ▼
                  ┌───────────────────────┐
                  │   BASELINE_TESTING    │  (Run existing tests OR generate & pin
                  └───────────┬───────────┘   characterization tests on LEGACY code)
                              ▼
                  ┌───────────────────────┐
                  │       MIGRATING       │  (Ruff/LibCST → LLM chunk rewrite →
                  └───────────┬───────────┘   syntax/lint/test repair loop)
                              ▼
                  ┌───────────────────────┐
                  │       VERIFYING       │  (Clean target-Python Docker test run)
                  └───────────┬───────────┘
                              ▼
                  ┌───────────────────────┐
                  │     PUBLISHING_PR     │  (Branch, atomic commits, cited PR body)
                  └───────────┬───────────┘
                              ▼
                  ┌───────────────────────┐
                  │       COMPLETED       │  (Or COMPLETED_WITH_TEST_WARNINGS / FAILED)
                  └───────────────────────┘
```

**Example (State Guard):**
```python
ALLOWED_TRANSITIONS = {
    RunState.QUEUED: {RunState.CLONING, RunState.CANCELLED},
    RunState.CLONING: {RunState.AUDITING, RunState.FAILED},
    RunState.AUDITING: {RunState.PLANNING, RunState.FAILED},
    RunState.PLANNING: {RunState.AWAITING_APPROVAL, RunState.FAILED},
    RunState.AWAITING_APPROVAL: {RunState.PREPARING_SANDBOX, RunState.PLANNING, RunState.CANCELLED},
    RunState.PREPARING_SANDBOX: {RunState.BASELINE_TESTING, RunState.FAILED},
    RunState.BASELINE_TESTING: {RunState.MIGRATING, RunState.FAILED},
    RunState.MIGRATING: {RunState.VERIFYING, RunState.FAILED},
    RunState.VERIFYING: {RunState.PUBLISHING_PR, RunState.FAILED},
    RunState.PUBLISHING_PR: {RunState.COMPLETED, RunState.FAILED},
}
```

### Pattern 2: Hybrid Deterministic-First Migration Pipeline (Ruff + LibCST + Grounded LLM)

**What:** Never send entire files to an LLM for raw text diffs. Layer deterministic tools first, then isolate remaining semantic/SDK migrations into AST/CST-scoped chunks paired with retrieved documentation citations, and splice LLM output back via LibCST so formatting, comments, and unrelated code stay untouched.

**When to use:** Always for Python 3.7/3.8 → 3.12+ and library upgrades.

**Trade-offs:** More engineering work than raw whole-file prompting, but cuts token cost dramatically, eliminates whitespace/comment corruption, and reduces API hallucinations.

**Pipeline order per approved file (in topological dependency order, leaves → entrypoints):**
1. **Deterministic Pass (`ruff check --select UP --target-version py312 --fix`):** Upgrades mechanical Python syntax (`Optional[X]` → `X | None`, `super()`, f-strings, stdlib removals) without LLM involvement.
2. **Structural Scan (`LibCST` Visitor):** Locates remaining deprecated stdlib/SDK imports and call sites, carving out the enclosing function/class node + local type/import context.
3. **Grounded LLM Rewrite:** Prompts the LLM with **only** the extracted node, exact current/target package versions, and retrieved doc snippets (from `playbooks/` or live PyPI/docs lookup).
4. **AST Validation & Splicing:** Parses the returned snippet via `ast.parse()` / `libcst.parse_module()`, replaces only the target CST node, and runs `ruff` + `compile()` before moving to sandbox test verification.

### Pattern 3: Pre-Migration Characterization Baseline (Avoiding the Tautology Trap)

**What:** When a legacy repository has zero tests (or broken local setup), Crowbar generates characterization/smoke tests **against the unmodified legacy code inside the legacy Python sandbox** during `BASELINE_TESTING`, pinning observed outputs (`golden_master` / `pytest` parametrized fixtures) **before** `MIGRATING` modifies a single source file.

**When to use:** Whenever `BASELINE_TESTING` detects zero tests or `< threshold` runnable test coverage on files scheduled for migration.

**Trade-offs:** Requires spinning up a legacy Python container (e.g., `python:3.8-slim`) in addition to the target Python container (`python:3.12-slim`), adding ~30–90s to Stage 2, but prevents the "tautology trap" where an LLM writes tests after refactoring that merely validate its own new bugs.

### Pattern 4: Two-Phase Sandbox Isolation (Networked Build → Airgapped Execution)

**What:** Split Docker execution into two container phases so untrusted repository tests never have network egress or access to host secrets:
1. **Env Build Phase:** Install dependencies (`uv pip install` / `pip install`) inside a container with restricted outbound access (allowlisted PyPI/wheel proxy only, no access to host LAN/metadata IPs `169.254.169.254`, no GitHub PAT or LLM keys mounted) and cache the resulting virtualenv/wheel layer.
2. **Test Execution Phase:** Mount the repo workspace + cached virtualenv into an ephemeral container with **`network_mode="none"`**, `read_only` rootfs (except `/tmp` tmpfs), `cap_drop=["ALL"]`, `security_opt=["no-new-privileges:true"]`, `mem_limit`, `nano_cpus`, and `pids_limit`.

**When to use:** Mandatory for all test and characterization executions on self-hosted servers.

**Trade-offs:** Repos whose tests make live unmocked HTTP calls will fail in `network_mode="none"`; Crowbar must surface those failures honestly (and flag tests requiring network mocks) rather than weakening sandbox isolation.

## Data Flow

### Stage 1 Flow (Audit & Plan Generation — Read-Only)

```
[User connects repo + PAT/OAuth in Dashboard]
    │
    ▼
[Backend API] ──(encrypt & store token)──► [Run State DB]
    │
    ▼ (enqueue Stage 1)
[GitHub Adapter] ──(shallow clone to /runs/{id}/repo)──► [Workspace Volume]
    │
    ▼
[Static / AST Analyzer]
    ├─► Parses requirements.txt / pyproject.toml / poetry.lock / setup.py
    ├─► Inspects Python version classifiers & AST/LibCST deprecated calls
    └─► Produces Structured RepoInventory + DependencyGraph
    │
    ▼
[Hybrid Docs Retriever]
    ├─► Queries PyPI JSON / PEP 691 Simple API (latest versions, requires_python, ETag cached)
    ├─► Loads matching curated playbooks (e.g., pydantic v1→v2)
    └─► Live web/docs search for long-tail packages without playbooks
    │
    ▼
[LLM Migration Engine (Planner Mode)]
    └─► Synthesizes UpgradePlan JSON (grouped items, risk, file targets, doc citations)
    │
    ▼
[Run State DB: status = AWAITING_APPROVAL] ──(SSE event)──► [Frontend Dashboard]
```

### Approval Gate & Stage 2 Flow (Baseline → Migrate → Verify → PR)

```
[Human reviews UpgradePlan in Dashboard: toggles optional items, clicks Approve]
    │
    ▼
[Backend API] ──(validates plan_hash, writes PlanApproval, status = PREPARING_SANDBOX)
    │
    ▼
[Docker Sandbox Runner (Legacy Image, e.g. py3.8)]
    ├─► Installs legacy deps → runs existing pytest/unittest suite
    └─► If zero tests: [Test Generator] inspects legacy AST → generates smoke/characterization
        tests → executes in legacy sandbox → pins baseline outputs (golden snapshots)
    │
    ▼
[LLM Migration Engine (Execution Mode)]
    ├─► Updates manifests (pyproject.toml / requirements.txt)
    ├─► Runs Ruff UP deterministic pass + LibCST/LLM chunk rewrites (topological order)
    └─► Runs syntax/lint checks + target-Python Docker tests (self-healing repair loop, max N retries)
    │
    ▼
[Docker Sandbox Runner (Target Image, e.g. py3.12, network_mode="none")]
    └─► Clean full-suite verification run → captures exact exit_code, JUnit XML, stdout/stderr
    │
    ▼
[GitHub Adapter]
    ├─► Creates branch `crowbar/modernize-{run_id}` on workspace
    ├─► Commits modernized code + characterization tests (with clear commit attribution)
    ├─► Pushes branch & opens GitHub PR with: Audit Summary, Doc Citations, Real Test Results
    └─► [Run State DB: status = COMPLETED] ──(SSE event)──► [Dashboard displays PR link & report]
```

### Key Data Contracts Across Boundaries

1. **Repo Artifacts (`/runs/{run_id}/repo`):** Managed strictly by the orchestrator on disk. Never modified during Stage 1. During Stage 2, edits happen on a dedicated git branch; diffs are generated via `git diff` and stored in `FileDiffs` for dashboard preview.
2. **Audit Findings & Upgrade Plan (`UpgradePlan` schema):** Structured JSON containing `plan_hash`, target Python version, list of `PlanItem`s (`dependency_bump` | `syntax_upgrade` | `api_migration` | `test_generation`), `severity`, `affected_files`, `doc_citations` (URL or playbook ID + version), and `approved` boolean per item.
3. **Test Logs & Verification Evidence (`SandboxExecution` schema):** Immutable record storing `container_image`, `command`, `exit_code`, `duration_ms`, `passed_count`, `failed_count`, `skipped_count`, `junit_xml_path`, and truncated/full log stream. **Invariant:** The PR publisher reads `SandboxExecution` directly from the DB—never from LLM memory—so test results cannot be fabricated.

## Scaling Considerations

Crowbar is a self-hosted internal tool for a single engineering team, so premature distributed complexity (Kubernetes operator, Kafka) is counterproductive. Focus on the bottlenecks that actually break first on a single Docker host:

| Scale | Architecture Adjustments |
|-------|--------------------------|
| **1 team (1–5 concurrent runs)** | Single-host `docker-compose`: FastAPI + in-process/single-worker queue, SQLite (WAL mode) + disk cache, host Docker socket (or DinD) with concurrency semaphore (`max_concurrent_sandboxes = 2`). |
| **Mid-size org (5–25 concurrent runs)** | Swap SQLite for PostgreSQL (`LISTEN/NOTIFY` for SSE instead of polling), split API from separate worker process (ARQ/Celery), add shared `uv`/`pip` wheelhouse cache volume to cut container build times. |
| **Heavy/untrusted multi-team load** | Dedicated sandbox worker VMs with gVisor (`runsc`) or Firecracker microVMs (Kata Containers) to eliminate shared Linux kernel exposure across concurrent untrusted builds. |

### Scaling Priorities

1. **First bottleneck — Dependency installation latency & disk bloat:** Installing `pip` dependencies from scratch per run takes minutes and fills `/var/lib/docker`. **Fix:** Pre-warm base images (`py3.8`, `py3.10`, `py3.12`), mount a shared read/write `uv` wheel cache volume, and schedule TTL cleanup of old `/runs/{id}` workspaces and dangling containers.
2. **Second bottleneck — SQLite write locks during SSE + worker log streaming:** High-frequency container log writes collide with API reads. **Fix:** Enable SQLite WAL mode early and stream raw container logs to append-only files (tailing via SSE) while keeping only state transitions and summaries in DB rows, or use Postgres from day one in `docker-compose.yml`.

## Anti-Patterns

### Anti-Pattern 1: Whole-File LLM Search-and-Replace Without Approval Gate

**What people do:** Clone the repo, prompt an LLM with whole files, let it overwrite code and run `pytest` in a loop immediately, and open a huge PR.
**Why it's wrong:** Produces massive unreviewable diffs, burns tokens on mechanical syntax changes Ruff can fix deterministically, drops comments/formatting, and wastes minutes when the human didn't even want a particular major library upgrade.
**Do this instead:** Enforce the read-only Stage 1 `AWAITING_APPROVAL` gate with item-level scope selection, run deterministic `Ruff` + `LibCST` passes first, and restrict LLM edits to isolated AST/CST chunks backed by retrieved docs.

### Anti-Pattern 2: Mounting the Host Docker Socket Without Hardening / Isolation

**What people do:** Mount `/var/run/docker.sock` into the backend and run `docker run -v $(pwd):/app python bash -c "pip install . && pytest"` with full host networking and environment variables.
**Why it's wrong:** Untrusted `setup.py` or test suites execute arbitrary code during `pip install` or `pytest`, potentially reading host metadata services, exfiltrating GitHub PATs/LLM API keys, or fork-bombing the host.
**Do this instead:** Never pass control-plane env vars (LLM keys, GitHub tokens) into sandbox containers; run dependency builds through a restricted proxy or wheel cache; execute tests with `network_mode="none"`, `--pids-limit`, `--memory`, `--cpus`, and `no-new-privileges:true` (and prefer gVisor/rootless Docker when available).

### Anti-Pattern 3: Generating Characterization Tests *After* Refactoring (The Tautology Trap)

**What people do:** Modernize the legacy code first, notice there are no tests, and ask the same LLM session to write `pytest` tests and report "all tests passing."
**Why it's wrong:** Tests generated from the *new* code simply assert whatever the LLM just wrote—including silent behavioral regressions or hallucinated logic.
**Do this instead:** Run `test_generator/` against the **unmodified legacy code** in a legacy Python container *before* `MIGRATING` runs, pin the observed behavior, and then verify the migrated code passes those pinned assertions.

### Anti-Pattern 4: Relying on Model Training Memory for Breaking SDK Upgrades

**What people do:** Ask the LLM to migrate `pydantic` v1 → v2 or `sqlalchemy` 1.4 → 2.0 purely from parametric weights without inspecting actual PyPI versions or migration guides.
**Why it's wrong:** Models mix deprecated intermediate APIs, invent nonexistent kwargs, and miss breaking patch-version changes.
**Do this instead:** Always resolve exact target versions via PyPI JSON/PEP 691 APIs first, inject matching curated `playbooks/` or live official doc excerpts into the prompt, and attach the doc citations to both the `UpgradePlan` and final PR body.

## Integration Points

### External Services

| Service | Integration Pattern | Notes |
|---------|---------------------|-------|
| **GitHub (REST + Git)** | OAuth App / Fine-grained PAT stored encrypted in DB; short-lived git askpass / credential helper for `clone`/`push`; REST API (`httpx`) for repo listing & PR creation | Never inject GitHub tokens into Docker sandboxes; scope PATs minimally (`repo` / PR write) |
| **PyPI Index** | `GET /pypi/{pkg}/json` and PEP 691 `Accept: application/vnd.pypi.simple.v1+json` + PEP 658 `.metadata` | Avoid deprecated XML-RPC; send descriptive `User-Agent`; cache with `ETag`/`Cache-Control` |
| **Live Docs / Web Search** | Adapter interface supporting official docs fetch + web search fallback when no curated playbook exists | Cache fetched doc digests per `(package, version)` to avoid redundant latency/rate limits |
| **LLM Provider(s)** | Abstracted structured-output client (Anthropic / OpenAI / OpenAI-compatible) with per-stage model routing (stronger model for planning/complex SDK rewrites, fast model for repair/summaries) | Enforce token budgets per AST chunk and deterministic retry limits on the repair loop |
| **Docker Engine** | Local Docker Engine API (`docker-py` or CLI) via dedicated `sandbox/` module | Isolate sandbox networks from control plane; enforce hard timeouts on `container.wait()` |

### Internal Boundaries & Suggested Build Order

```
Phase 1: Control Plane Foundation & Repo Onboarding
  [Persistent Run/Plan State] ◄── [Backend API + SSE] ◄── [Frontend Shell]
           ▲
           │
  [GitHub Adapter (Auth + Read-Only Clone)]

Phase 2: Stage 1 Audit & Grounded Planning (HITL Gate)
  [Static / AST Analyzer] ──► [Hybrid Docs Retriever] ──► [LLM Planner] ──► [Approval UI]
       (Ruff, LibCST,           (PyPI JSON/PEP691,
        packaging)               Playbooks, Search)

Phase 3: Docker Sandbox Runner & Baseline Characterization
  [Docker Sandbox Runner] ◄── [Characterization Test Generator]
       (2-phase isolation,         (AST sigs + legacy Golden Master
        legacy + target imgs)       pinned BEFORE migration)

Phase 4: Stage 2 Hybrid Migration Engine & Repair Loop
  [Ruff UP + LibCST Splicer] ──► [LLM Chunk Rewriter] ──► [Docker Repair Loop]

Phase 5: PR Delivery & Verification Integrity
  [GitHub Adapter (Branch/Push/PR)] ◄── reads immutable [SandboxExecution] + [UpgradePlan]
```

**Build Order Rationale:**
1. **Build State Machine + GitHub Clone + Dashboard Shell first** so every subsequent stage persists real runs and streams real progress instead of operating as ad-hoc CLI scripts.
2. **Build Stage 1 (Analyzer + Hybrid Docs Retriever + Approval UI) before any code-editing LLM logic** — this validates audit accuracy, citation quality, and the human approval UX with zero risk of corrupting repositories.
3. **Build the Docker Sandbox Runner + Baseline Characterization Harness before the Stage 2 Migration Rewriter** — the migration engine's self-healing loop and verification integrity depend directly on having a working, isolated sandbox that can run both legacy baselines and modernized code.
4. **Build the Stage 2 Hybrid Migration Engine (`Ruff`/`LibCST` + LLM chunks + repair loop) on top of the sandbox**, followed by **PR Delivery**, which purely serializes verified diffs, doc citations, and real `SandboxExecution` results to GitHub.

## Sources

- [PyPI JSON API & PEP 691 / PEP 658 Metadata Standards (PyPI / PyPA Docs)](https://docs.pypi.org/api/) — PyPI REST/Simple JSON endpoints, ETag caching, avoiding XML-RPC deprecation
- [LibCST Documentation](https://libcst.readthedocs.io/) — Concrete syntax tree preservation of comments/whitespace for Python codemods
- [Ruff `pyupgrade` (`UP`) Rules](https://docs.astral.sh/ruff/rules/#pyupgrade-up) — Deterministic Python syntax modernization prior to LLM rewrites
- [Docker Security & Container Isolation Best Practices](https://docs.docker.com/engine/security/) — Resource cgroups, `no-new-privileges`, `cap_drop`, network isolation for untrusted code execution
- [Michael Feathers — Characterization Testing Pattern](https://michaelfeathers.silvrback.com/characterization-testing) — Pinning legacy behavior prior to refactoring to prevent silent regressions

---
*Architecture research for: Crowbar (AI-powered legacy Python modernization agent & self-hosted dashboard)*
*Researched: 2026-12-15*
