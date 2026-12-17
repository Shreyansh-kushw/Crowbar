# Roadmap: Crowbar

## Overview

Crowbar delivers a two-stage, human-in-the-loop Python repository modernization pipeline across five vertical MVP phases. Phase 1 establishes the self-hosted control plane, encrypted GitHub auth, secret-scrubbing SSE telemetry, and durable PostgreSQL/LangGraph state machine. Phase 2 implements 100% static Stage 1 discovery, hybrid documentation grounding, and the selective `AWAITING_APPROVAL` gate. Phase 3 builds airgapped `uv`-provisioned Docker sandboxes and pre-migration legacy characterization testing. Phase 4 executes deterministic-first (`ruff`, `libcst`) and doc-grounded LLM migrations inside ephemeral git worktrees with read-only test boundaries. Phase 5 runs final clean verification, enforces test-integrity assertion checks, provides the dashboard side-by-side diff viewer, and publishes evidence-backed GitHub Pull Requests.

## Phases

**Phase Numbering:**
- Integer phases (1, 2, 3, ...): Planned milestone work
- Decimal phases (2.1, 2.2): Urgent insertions (marked with INSERTED)

Decimal phases appear between their surrounding integers in numeric order.

- [ ] **Phase 1: Control Plane Foundation, Auth & Durable State Machine** - Self-hosted dashboard shell, encrypted GitHub auth, host-side shallow cloning, SSE redaction, and PostgreSQL/LangGraph state persistence
- [ ] **Phase 2: Stage 1 Static Audit, Hybrid Docs Grounding & Approval Gate** - Non-executing AST/manifest/CVE auditing, PyPI/playbook/Context7 doc grounding, durable `AWAITING_APPROVAL` pause, and selective plan approval UI
- [ ] **Phase 3: Isolated Docker Sandbox & Baseline Characterization** - Secret-free `uv` Docker sandboxes (`network_mode="none"`), JUnit XML capture, and pre-migration legacy characterization test generation
- [ ] **Phase 4: Stage 2 Hybrid Migration Engine** - Ephemeral git worktree execution with atomic commits, Ruff/LibCST codemods, doc-grounded AST-chunk LLM splicing (`basedpyright`-checked), and read-only test boundaries
- [ ] **Phase 5: Verification Integrity, Diff Viewer & GitHub PR Delivery** - Clean final airgapped verification, test-integrity assertion diff gate, dashboard diff/audit viewer, and evidence-backed GitHub PR creation

## Phase Details

### Phase 1: Control Plane Foundation, Auth & Durable State Machine
**Goal:** Users can connect public and private GitHub repositories securely from a self-hosted dashboard and trigger durable, restart-safe background runs with live redacted progress streaming.
**Mode:** mvp
**Depends on:** Nothing (first phase)
**Requirements:** AUTH-01, AUTH-02, AUTH-03, PLAN-01, PLAN-02
**Success Criteria** (what must be TRUE):
  1. User can authenticate and connect both public and private GitHub repositories via OAuth or Personal Access Token (PAT) in the self-hosted dashboard.
  2. Triggering a run performs a host-side shallow clone pinned to an immutable `base_commit_sha` using encrypted tokens and ephemeral `GIT_ASKPASS`, with zero credentials written to `.git/config`.
  3. User can monitor real-time stage progress and streaming logs via SSE, browse historical runs per repository, and resume observing active runs cleanly across worker or server restarts.
  4. Persisted database logs and live SSE streams automatically scrub GitHub tokens, LLM API keys, and credential patterns before storage or transmission.
**Plans:** 7 plans

Plans:
- [x] 01-01-PLAN.md — Package legitimacy gate, 6-service Compose topology & FastAPI /health + /api/v1/health tracer
- [x] 01-02-PLAN.md — PostgreSQL schema, 14-state RunState FSM, AsyncPostgresSaver & Alembic isolation
- [x] 01-03-PLAN.md — MultiFernet token vault, SecretScrubber, GIT_ASKPASS clone & workspace TTL
- [x] 01-04-PLAN.md — Auth/Repos/Runs APIs, LangGraph worker, startup recovery & replayable SSE
- [x] 01-05-PLAN.md — Next.js 16 standalone scaffold, PostCSS/ESLint, BFF security unit tests & auth routes
- [x] 01-06-PLAN.md — BFF API/SSE proxy routes, AppShell sidebar, React Query layout, /login & /health
- [x] 01-07-PLAN.md — Connections/Repos/Run History UI, StageStepper, live SSE LogTerminal & Phase 1 gate
**UI hint**: yes

### Phase 2: Stage 1 Static Audit, Hybrid Docs Grounding & Approval Gate
**Goal:** Users can run a read-only, doc-grounded static audit of any connected legacy Python repository and selectively approve or toggle proposed upgrade items at a durable pause gate before any code is modified.
**Mode:** mvp
**Depends on:** Phase 1
**Requirements:** AUDIT-01, AUDIT-02, AUDIT-03, AUDIT-04, DOCS-01, DOCS-02, DOCS-03, PLAN-03, PLAN-04
**Success Criteria** (what must be TRUE):
  1. System statically parses Python dependency manifests (`requirements.txt`, `pyproject.toml`, `poetry.lock`, `setup.py`, `setup.cfg`) and infers current/target Python versions without executing `setup.py` or arbitrary repo code.
  2. Audit report flags deprecated Python syntax and stdlib usages, outdated or yanked PyPI releases, known CVEs, PEP 517/C-extension build hazards, and breaking third-party SDK call sites mapped to exact file paths and line numbers.
  3. Upgrade plan items attach version-pinned documentation citations sourced from PyPI JSON/PEP 691 metadata, curated Markdown migration playbooks, and Context7 MCP or web search fallback.
  4. Run execution pauses durably at `AWAITING_APPROVAL` with zero code edits or target execution until the user inspects the structured audit report, selectively toggles individual items on/off, and submits approval.
**Plans:** 13 plans

Plans:
- [ ] 02-01-PLAN.md — Env-gated docs-grounding config, package-legitimacy gate & static-audit runtime dependencies
- [ ] 02-02-PLAN.md — Static audit contracts, git-tracked scope, manifest parsing/grouping, canary fixtures & runtime inference
- [ ] 02-03-PLAN.md — Curated migration playbook catalog (Pydantic, SQLAlchemy, Django, FastAPI, OpenAI, boto3, Python) & validated loader
- [ ] 02-04-PLAN.md — Audit report / plan revision / approval snapshot / run command queue / doc cache models & Alembic 0002
- [ ] 02-05-PLAN.md — Ruff/vermin/AST deprecated-syntax & stdlib detection plus exact file:line SDK call-site mapping
- [ ] 02-06-PLAN.md — Outdated/yanked PyPI metadata, static pip-audit CVE scan & PEP 517/C-extension build hazards
- [ ] 02-07-PLAN.md — Hybrid docs grounding chain (playbook → PyPI JSON/PEP 691 → Context7 MCP → Tavily) with doc_cache TTL/ETag
- [ ] 02-08-PLAN.md — Deterministic plan builder: UUIDv5 items, canonical hash, tiers, default selection, cascade graph & target recompute
- [ ] 02-09-PLAN.md — Stage 1 audit → plan → durable interrupt graph, worker command resume & parked-run reconciliation exclusion
- [ ] 02-10-PLAN.md — GET audit, hash-pinned approval (409/422/ack/snapshot), re-plan & cancel API routes with enqueue-after-commit
- [ ] 02-11-PLAN.md — Pure TypeScript selection model: defaults, cascade-off/override, filters, preflight/ack gating & target presets
- [ ] 02-12-PLAN.md — Read-only Audit & Plan tab: two-tab shell, attention badge, tiered cards, citations & Phase 2 StageStepper
- [ ] 02-13-PLAN.md — Approval action bar, blocker ack / 409 stale revision / re-plan / cancel dialogs & locked approved snapshots
**UI hint**: yes

### Phase 3: Isolated Docker Sandbox & Baseline Characterization
**Goal:** System safely executes legacy and target Python test suites inside airgapped, secret-free Docker containers and captures pre-migration characterization baselines for zero-test repositories.
**Mode:** mvp
**Depends on:** Phase 2
**Requirements:** AUTH-04, SBOX-01, SBOX-02, SBOX-03, SBOX-04, SBOX-05
**Success Criteria** (what must be TRUE):
  1. System provisions ephemeral legacy (`3.7`/`3.8`) and target (`3.12+`) Python Docker containers with `uv`, dropped capabilities, and CPU/RAM/PID limits without passing host secrets, GitHub PATs, or LLM API keys into any container.
  2. Dependency wheel installation runs separately from test execution so all test suites execute under `network_mode="none"` and capture deterministic raw exit codes and JUnit XML pass/fail/skip counts.
  3. When a repository has no tests or zero runnable coverage, system generates non-invasive characterization/smoke tests and runs them against the *unmodified* legacy code inside a legacy Python container before any migration edits.
  4. Generated characterization tests are quarantined in a dedicated labeled directory, and behavioral divergences between baseline legacy runs and upgraded sandbox runs are flagged transparently.
**Plans:** TBD

### Phase 4: Stage 2 Hybrid Migration Engine
**Goal:** Approved upgrade plans deterministically transform legacy Python code on isolated git worktrees using CST/Ruff passes and doc-grounded LLM edits while keeping existing tests read-only.
**Mode:** mvp
**Depends on:** Phase 3
**Requirements:** MIGR-01, MIGR-02, MIGR-03, MIGR-04
**Success Criteria** (what must be TRUE):
  1. Approved Stage 2 migrations execute inside a clean ephemeral git worktree with atomic per-layer commits for deterministic rollback and retry.
  2. Deterministic syntax and formatting upgrades (`ruff` `UP` rules, `ruff format`) and lossless `libcst` structural codemods run cleanly before any LLM invocation.
  3. Doc-grounded LLM migrations rewrite only affected AST chunks, splice edits losslessly via `libcst`, and validate symbols against target dependencies using `basedpyright`.
  4. Read-only test boundaries are enforced during source migration so the agent cannot weaken, skip, or delete existing test assertions to manufacture passing runs.
**Plans:** TBD

### Phase 5: Verification Integrity, Diff Viewer & GitHub PR Delivery
**Goal:** Users can inspect side-by-side diffs alongside unvarnished target-sandbox verification results in the dashboard and publish a reviewable GitHub Pull Request backed by immutable test evidence.
**Mode:** mvp
**Depends on:** Phase 4
**Requirements:** PLAN-05, PR-01, PR-02, PR-03, PR-04
**Success Criteria** (what must be TRUE):
  1. After all Stage 2 edits complete, system runs a clean final verification suite in a `network_mode="none"` target-Python Docker container and runs an automated test-integrity diff check surfacing assertion counts and any skipped or deleted tests.
  2. User can inspect proposed changes, quarantined characterization tests, and audit findings in a human-readable side-by-side diff and audit viewer inside the dashboard.
  3. System creates a deterministic isolated branch (`crowbar/modernize-<run_id>`) and opens a GitHub Pull Request containing the modernized code, audit summary, and version-pinned doc citations.
  4. PR test verification badges (`VERIFIED`, `PARTIAL`, `FAILED`) and result tables are populated strictly from immutable database `SandboxExecution` records without masking failures.
**Plans:** TBD
**UI hint**: yes

## Progress

**Execution Order:**
Phases execute in numeric order: 1 → 2 → 3 → 4 → 5

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. Control Plane Foundation, Auth & Durable State Machine | 7/7 | Complete | 2026-12-16 |
| 2. Stage 1 Static Audit, Hybrid Docs Grounding & Approval Gate | 0/0 | Not started | - |
| 3. Isolated Docker Sandbox & Baseline Characterization | 0/0 | Not started | - |
| 4. Stage 2 Hybrid Migration Engine | 0/0 | Not started | - |
| 5. Verification Integrity, Diff Viewer & GitHub PR Delivery | 0/0 | Not started | - |
