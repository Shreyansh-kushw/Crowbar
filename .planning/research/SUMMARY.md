# Project Research Summary

**Project:** Crowbar
**Domain:** Self-hosted AI legacy Python repository modernization dashboard & sandboxed migration agent
**Researched:** 2026-12-15
**Confidence:** HIGH

## Executive Summary

Crowbar is a self-hosted, single-team developer platform for modernizing bit-rotted legacy Python repositories (e.g., Python 3.7/3.8 and outdated SDKs) into verified, doc-grounded GitHub Pull Requests. Unlike generic dependency-bump bots (Dependabot, Renovate) that leave breaking code changes to fail CI, or autonomous coding agents (Devin, OpenHands) that produce runaway diffs and hallucinated APIs, experts build domain-specific code modernization systems around two strict invariants: a **deterministic-first codemod pipeline** (`ruff`, `libcst`, `ast-grep-py`) backed by **live documentation grounding**, and a **two-stage Human-in-the-Loop (HITL) approval gate** that separates read-only inspection from code mutation and execution.

The recommended approach pairs a **Python 3.14 FastAPI + LangGraph + Taskiq/Valkey + PostgreSQL** control plane with a **Next.js (App Router BFF)** dashboard and ephemeral **Docker sandbox containers** provisioned via **`uv`**. Stage 1 runs strictly read-only static analysis (`ast`/`libcst`/`ruff`/`pip-audit`), resolves target package versions via PyPI JSON/PEP 691 APIs, retrieves version-pinned migration docs (curated Markdown playbooks + Context7 MCP + Tavily fallback), and persists an immutable `UpgradePlan` at a durable LangGraph `interrupt()` checkpoint (`AWAITING_APPROVAL`). Only after explicit human approval does Stage 2 spin up isolated Docker sandboxes—first running existing tests or generating and pinning **pre-migration characterization tests** inside a legacy Python container, then executing deterministic syntax passes (`ruff UP`), CST-spliced LLM chunk rewrites, bounded test-repair loops, and a clean airgapped (`network_mode="none"`) verification run whose raw exit codes and JUnit XML feed directly into the GitHub PR.

The primary risks are security compromises and verification dishonesty: executing untrusted `setup.py`/tests on the host or via raw `/var/run/docker.sock`, leaking GitHub PATs or LLM keys into `.git/config` or sandbox logs, LLM API hallucination ("version blending"), characterization test tautologies (generating tests *after* refactoring), and agent reward hacking (weakening or skipping tests to report green runs). Mitigating these requires **zero execution during Stage 1**, strict **Control Plane vs. Data Plane isolation** (never passing secrets to Docker, using `docker-socket-proxy` + rootless/gVisor hardening and `network_mode="none"` for tests), **read-only test boundaries** during migration, and reading PR verification evidence strictly from immutable database `SandboxExecution` records rather than LLM summaries.

## Key Findings

### Recommended Stack

Crowbar's control plane runs on **Python 3.14.11** (for universal C-extension wheel stability with `libcst`, `psycopg`, and `pydantic-core`), while **`uv` (`0.13.15`)** inside Docker sandboxes provisions any legacy or target Python runtime (`3.7`–`3.15`) cleanly. A single `compose.yaml` orchestrates the Next.js dashboard (acting as a BFF so GitHub tokens stay encrypted on the server), FastAPI API with native SSE streaming, Taskiq async workers running durable LangGraph workflows, PostgreSQL 18.7, Valkey 9.2.2, and a restricted Docker socket proxy. See [STACK.md](STACK.md) for full versions, alternatives, and compatibility notes.

**Core technologies:**
- **FastAPI (`0.168.0`) + Next.js (`16.5.1`) / React (`19.3.1`):** Async REST + native `fastapi.sse.EventSourceResponse` for real-time job/log streaming, paired with a Next.js App Router BFF and `@tanstack/react-query` / `react-diff-viewer-continued` for secure OAuth session handling and diff/plan review.
- **LangGraph (`1.3.2`) + PostgreSQL (`18.7`) / `langgraph-checkpoint-postgres` (`3.2.1`):** Provides native `interrupt()` and `Command(resume=...)` HITL checkpoints backed by `AsyncPostgresSaver` (`psycopg` `3.3.10`), surviving multi-day human approvals and container restarts.
- **Valkey (`9.2.2`) + Taskiq (`0.13.0`):** Pure-async background job queue for long-running clones, dependency audits, Docker builds, and test runs without Celery's synchronous overhead.
- **Static & Codemod Toolchain (`ruff` `0.17.7`, `libcst` `1.9.0`, `ast-grep-py` `0.51.4`, `pip-audit` `2.10.1`, `packaging` `26.3`, `basedpyright` `1.40.2`):** Automates mechanical Python upgrades deterministically, preserves comments/formatting via CST splicing, locates breaking call sites accurately, and scans CVEs without executing repo code.
- **Hybrid Docs & LLM (`anthropic` `2.21.0`, `httpx` `0.29.0`, `mcp` `2.3.0`, `tavily-python` `0.8.5`):** Combines PyPI JSON metadata, curated playbooks, Context7 remote MCP docs, and Tavily web search fallback to ground Claude AST-chunk migrations.
- **Sandboxing & GitHub (`docker` `7.2.0`, `uv` `0.13.15`, `githubkit` `0.18.0`, `gitpython` `3.2.1`, `cryptography` `51.0.1`):** Orchestrates isolated ephemeral containers, fast multi-version Python env provisioning, typed async GitHub PR operations, and AES-GCM/Fernet token encryption at rest.

### Expected Features

Crowbar wins by pairing safe, predictable developer control (Stage 1 audit & selective plan approval) with verifiable, doc-grounded execution on real legacy Python repos—including those with 0% existing test coverage. See [FEATURES.md](FEATURES.md) for the full prioritization matrix and competitor comparison.

**Must have (table stakes for v1):**
- **GitHub OAuth / PAT Repo Connection** — Encrypted credential storage for public and private repositories.
- **Multi-Manifest Discovery & AST Call-Site Mapping** — Parse `requirements.txt`, `pyproject.toml`, `poetry.lock`, `setup.py` (statically), infer Python target versions, and pinpoint exact deprecated call sites.
- **Outdated Package, CVE & Python Runtime Auditing** — Flag EOL runtimes, CVEs (`pip-audit`), yanked/outdated PyPI releases, and deprecated stdlib/syntax.
- **Human-Readable Audit Report, Diff Viewer & Live Streaming Logs** — Real-time SSE progress and structured diffs/findings in the dashboard.
- **Isolated Branch Creation & Clean PR Delivery** — Deterministic `crowbar/modernize-<run_id>` branches with structured PR summaries.
- **Isolated Docker Sandbox Execution & Deterministic Formatting Hygiene** — Never execute target repo code on the host; run `ruff` before LLM edits.
- **Run History & Status Persistence** — Persist past audits, plans, logs, and PR links per repo.

**Should have (competitive differentiators for v1/v1.x):**
- **Two-Stage Plan-Approve-Execute Gate** — Blocks all writes/execution until human approves the Stage 1 plan (with selective item toggling).
- **Hybrid Documentation Grounding** — Curated high-churn Python playbooks (Pydantic, SQLAlchemy, FastAPI/Django, boto3) + live PyPI/Context7/web doc citations attached to plans and PRs.
- **Zero-Test Characterization & Smoke Test Generator** — Captures baseline behavior inside a legacy Python container *before* migration edits.
- **Verifiable Docker Test Evidence on PRs** — Honest `VERIFIED` / `PARTIAL` / `FAILED` badges backed by container tags, exit codes, and JUnit pass/fail/skip counts.
- **Bounded Self-Healing Docker Build & Test Loop (v1.x / Phase 4 polish)** — Diagnoses missing OS headers/pip flags up to a strict retry cap.

**Defer (v2+ / Anti-features):**
- Autonomous auto-merge to `main`, silent test rewriting to fake passes, polyglot non-Python languages, multi-tenant SaaS billing/RBAC, bulk fleet-wide PR storms, and full in-browser IDEs.

### Architecture Approach

Crowbar uses a **Two-Stage Control-Plane / Execution-Plane Architecture** structured as a modular Python monolith backend (`api/`, `orchestrator/`, `persistence/`, `analyzer/`, `docs_retriever/`, `migration_engine/`, `test_generator/`, `sandbox/`, `github_adapter/`) plus a Next.js frontend and versioned `playbooks/` & `sandbox_images/`. See [ARCHITECTURE.md](ARCHITECTURE.md) for diagrams and schemas.

**Major components:**
1. **Control Plane API & Durable State Machine (`api/`, `orchestrator/`, `persistence/`)** — Enforces legal FSM transitions (`CLONING` → `AUDITING` → `PLANNING` → `AWAITING_APPROVAL` → `PREPARING_SANDBOX` → `BASELINE_TESTING` → `MIGRATING` → `VERIFYING` → `PUBLISHING_PR`), holds encrypted secrets, and streams SSE events.
2. **Static / AST Analyzer & Hybrid Docs Retriever (`analyzer/`, `docs_retriever/`)** — Read-only Stage 1 pipeline extracting dependency graphs, AST call sites, PyPI metadata, and cited doc chunks.
3. **Docker Sandbox Runner & Characterization Test Generator (`sandbox/`, `test_generator/`)** — Physically separated from the migration rewriter; builds cached wheel layers in a restricted phase, then runs legacy baseline capture and target verification with `network_mode="none"`, `cap_drop=["ALL"]`, `read_only`, and cgroup limits.
4. **Hybrid Migration Engine & GitHub Adapter (`migration_engine/`, `github_adapter/`)** — Executes atomic checkpointed layers (`ruff` → `libcst` → doc-grounded LLM AST-chunk rewrites → `basedpyright`/sandbox repair loop) and publishes PRs directly from immutable `SandboxExecution` DB records.

### Critical Pitfalls

Top risks identified in [PITFALLS.md](PITFALLS.md) and their required architectural preventions:

1. **Docker Socket Exposure & Host Compromise** — Never mount raw `/var/run/docker.sock` or use `--privileged` DinD; isolate via `docker-socket-proxy` + rootless Docker or gVisor (`runsc`)/Sysbox, drop all capabilities, enforce PID/RAM/CPU caps, and run test execution with `network_mode="none"` (never injecting PATs or LLM keys).
2. **Prompt Injection & Install-Time RCE in Stage 1** — `setup.py` runs arbitrary Python on `pip install` or `egg_info`; keep Stage 1 100% static (`ast`, `libcst`, `ruff`, `packaging`) with zero bash/write tools, wrap untrusted repo text in delimiters, and scrub outputs.
3. **Agent Reward Hacking (Weakening/Skipping Tests)** — Prevent agents from deleting tests, loosening assertions, or adding `@pytest.mark.skip` during migration by enforcing read-only test boundaries during Stage 2 source rewrites, running automated assertion-count diff checks, and treating partial/failing test runs as valid transparent PR outcomes.
4. **Characterization Test Tautologies** — Never generate characterization tests *after* refactoring; always generate and execute them against the **unmodified legacy code** in a legacy Python container first, capture real serialized outputs (not shallow mocks), and quarantine them under a labeled directory.
5. **LLM Hallucinated SDK APIs & Legacy Dependency Deadlocks** — Eliminate "version blending" by running `ruff`/`libcst` first and grounding LLM chunk rewrites in exact resolved target-version docs (`basedpyright` verified in-sandbox); prevent PEP 517 `setup.py` build-isolation deadlocks via pre-classified hazards, `build-essential` sandbox base images, and explicit blocker surfacing.
6. **GitHub Token Leakage & Non-Idempotent Retries** — Perform host-side `git` operations using ephemeral `GIT_ASKPASS`/`http.extraHeader` (never writing tokens to `.git/config`), scrub all SSE/DB logs for token prefixes, pin audits to `base_commit_sha`, and execute Stage 2 in fresh ephemeral worktrees with atomic per-layer commits.

## Implications for Roadmap

Based on dependencies across [STACK.md](STACK.md), [FEATURES.md](FEATURES.md), [ARCHITECTURE.md](ARCHITECTURE.md), and [PITFALLS.md](PITFALLS.md), a **5-phase roadmap** cleanly decouples read-only audit safety from sandboxed execution and code mutation:

### Phase 1: Control Plane Foundation, Auth & Durable State Machine
**Rationale:** Every downstream feature (long-running audits, multi-day HITL approval pauses, SSE log streaming, secret hygiene, and idempotent retries) requires a persisted FSM and secure credential boundary before any repo inspection or Docker execution is built.
**Delivers:** Docker Compose stack (`web`, `api`, `worker`, `postgres`, `valkey`, `docker-socket-proxy`), Next.js BFF + FastAPI shell, encrypted GitHub OAuth/PAT vault, host-side `GIT_ASKPASS` shallow cloning pinned to `base_commit_sha`, secret-scrubbing logger, SSE progress streaming, and LangGraph + `AsyncPostgresSaver` state machine skeleton.
**Addresses:** GitHub OAuth/PAT connection, Run History & Status Dashboard, Real-Time Job Progress & Streaming Logs.
**Avoids:** GitHub PAT leakage in `.git/config`/logs (Pitfall 8), non-idempotent branch drift (Pitfall 7), and synchronous HTTP timeouts.

### Phase 2: Stage 1 Static Audit, Hybrid Docs Grounding & Approval UI
**Rationale:** Building the read-only Stage 1 pipeline and HITL approval UI before any code-editing LLM logic validates audit accuracy, doc citations, and selective plan UX with zero risk of corrupting repositories or executing malicious `setup.py` files.
**Delivers:** 100% static multi-manifest parser (`requirements.txt`, `pyproject.toml`, `poetry.lock`, `setup.py` AST), PEP 517/C-extension hazard classifier, `pip-audit` CVE scanner, `ruff`/`ast-grep-py`/`libcst` breaking call-site mapper, Hybrid Docs Retriever (PyPI JSON/PEP 691 + curated `playbooks/` + Context7 MCP + Tavily fallback), `UpgradePlan` synthesizer pausing at LangGraph `interrupt()` (`AWAITING_APPROVAL`), and interactive Plan Review UI with selective item toggling.
**Addresses:** Multi-manifest discovery, CVE/runtime auditing, breaking call-site AST mapping, hybrid documentation grounding, Two-Stage Plan-Approve-Execute Gate, selective plan scoping.
**Avoids:** Prompt injection & install-time `setup.py` RCE (Pitfall 4), dependency resolution surprises (Pitfall 5), and rubber-stamp approval fatigue.

### Phase 3: Isolated Docker Sandbox Runner & Baseline Characterization
**Rationale:** The Stage 2 migration engine and repair loop depend on having a hardened, multi-version Docker sandbox capable of running both legacy baseline captures and target Python verification with zero host exposure.
**Delivers:** Hardened sandbox base images (legacy `3.7`/`3.8` + target `3.12+` with `uv` + common C build headers), two-phase isolation (restricted wheel-build phase with shared `uv` cache → `network_mode="none"` test execution with `cap_drop=ALL`, `read_only`, cgroup PID/RAM/CPU caps), deterministic `pytest --junitxml` parser, and isolated `test_generator/` running pre-migration baseline characterization/smoke tests against unmodified legacy code (with mutant/assertion sanity check).
**Addresses:** Isolated sandbox execution, auto-generated characterization & smoke tests (zero-test fallback), PEP 517 legacy wheel handling.
**Avoids:** Docker socket host compromise & internal SSRF (Pitfall 3), characterization test tautologies (Pitfall 2), and slow from-scratch Docker builds.

### Phase 4: Stage 2 Hybrid Migration Engine & Bounded Repair Loop
**Rationale:** With read-only approvals (Phase 2) and verifiable legacy/target sandboxes (Phase 3) in place, Stage 2 can safely transform approved repositories in fresh ephemeral worktrees using deterministic-first tooling and doc-grounded LLM chunks.
**Delivers:** Ephemeral git worktree manager with atomic per-layer commits, deterministic pass (`ruff --select UP --fix` + `libcst` codemods for high-churn SDKs), AST-scoped doc-grounded LLM chunk rewriter with `libcst` splicing, `basedpyright` static symbol check against target `site-packages`, read-only test-directory protection during source rewrites, and a bounded self-healing Docker build/test repair loop (max 3–5 iterations).
**Addresses:** Deterministic syntax/formatting hygiene, doc-grounded breaking SDK/API code fixes, bounded self-healing Docker build & test loop.
**Avoids:** LLM version blending / hallucinated SDK APIs (Pitfall 6), whole-file noisy diffs, agent reward hacking via test edits (Pitfall 1), and dirty workspace retry corruption (Pitfall 7).

### Phase 5: Verification Integrity & GitHub PR Delivery
**Rationale:** Separates code generation from final verification and publishing so PRs reflect immutable, unvarnished sandbox evidence rather than LLM claims.
**Delivers:** Clean final target-Python `network_mode="none"` full-suite verification run, automated test-integrity diff gate (checking assertion counts, skipped/deleted tests), dashboard side-by-side diff & verification report viewer (`react-diff-viewer-continued`), and `githubkit` PR publisher creating `crowbar/modernize-<run_id>` PRs with audit summary, doc citations, quarantined characterization test labels, and exact `VERIFIED` / `PARTIAL` / `FAILED` test evidence tables.
**Addresses:** Verifiable Docker test evidence attached to PRs, human-readable diff & audit viewer, clean PR delivery, honest failure reporting.
**Avoids:** Reward-hacked "green" PRs (Pitfall 1) and unreviewed formatting/test-masking regressions.

### Phase Ordering Rationale

- **Dependency chain:** Persistence + Auth + Git clone (Phase 1) enables non-executing Stage 1 Analysis + Approval (Phase 2), which pins `base_commit_sha` and target versions needed by the Docker Sandbox + Legacy Characterization (Phase 3), which in turn provides the verification oracle required by the Migration Engine (Phase 4) and immutable PR Publisher (Phase 5).
- **Risk front-loading:** Security boundaries (token isolation in Phase 1, non-executing Stage 1 in Phase 2, airgapped Docker sandbox in Phase 3) are built and verified with canary/probe tests *before* any LLM writes code in Phase 4.
- **v1.x vs v2+ clean boundary:** Selective plan toggles and bounded build repair fit cleanly as Phase 2/4 enhancements; custom team playbook editors, phased multi-PR campaigns, lockfile re-locking, fleet heatmaps, and GitLab/polyglot support stay cleanly deferred after v1 single-repo reliability is proven.

### Research Flags

Phases likely needing deeper research during planning (`/gsd-plan-phase --research-phase <N>`):
- **Phase 2 (Docs Grounding & AST Mapping):** Concrete schema design for curated `playbooks/` (Pydantic v1→v2, SQLAlchemy 1.4→2.0, Django/FastAPI/boto3), Context7 MCP query caching/rate limits, and choosing whether `vermin`/`deptry` are needed alongside `ruff`/`ast-grep-py` for Python 3.7→3.12 stdlib/import discovery.
- **Phase 3 (Docker Sandbox & Characterization):** Confirming the exact container isolation runtime target for self-hosted Docker Compose (`tecnativa/docker-socket-proxy` vs. rootless Docker / gVisor `runsc` / Sysbox compatibility on Linux/macOS/Windows dev hosts) and designing the mutation/sanity gate for auto-generated characterization tests.
- **Phase 4 (Hybrid Codemod + LLM Splicing):** Designing LibCST node extraction + topological file ordering + `basedpyright` inside-sandbox symbol resolution, plus bounded self-healing Dockerfile/build heuristics (`--no-build-isolation-package`, apt header mapping).

Phases with standard patterns (skip deep research):
- **Phase 1 (Control Plane Foundation):** FastAPI + Next.js BFF + PostgreSQL + Valkey/Taskiq + LangGraph `AsyncPostgresSaver` + `GIT_ASKPASS` follow well-documented, off-the-shelf integration patterns.
- **Phase 5 (PR Delivery & Diff UI):** `githubkit` PR creation, JUnit XML parsing, assertion-diff gating, and `react-diff-viewer-continued` rendering are straightforward deterministic engineering.

## Confidence Assessment

| Area | Confidence | Notes |
|------|------------|-------|
| Stack | HIGH | All core Python (`3.14.11`), backend (`FastAPI 0.168`, `LangGraph 1.3.2`, `Taskiq 0.13`, `uv 0.13.15`), analysis (`ruff`, `libcst`, `ast-grep-py`, `pip-audit`), and frontend (`Next.js 16.5.1`, `React 19.3.1`, `Tailwind 4.3.5`) package versions verified against registries/official docs on 2026-12-15. `basedpyright` (`1.40.2`), `tavily-python`, and `react-diff-viewer-continued` marked MEDIUM. |
| Features | HIGH | Verified against competitor workflows (Dependabot/Renovate, Moderne/Grit, Copilot Workspace/OpenHands/Devin) and established Python modernization tooling. |
| Architecture | MEDIUM | Greenfield project with no existing codebase yet; patterns are solidly grounded in official PyPI/Docker/LibCST/Ruff/characterization-testing principles, but cross-module interfaces and exact LangGraph/Taskiq handoff boundaries need detailed design in Phase 1–2 planning. |
| Pitfalls | HIGH | Backed by empirical coding-agent reward-hacking research, OCI/Docker security advisories, PEP 632/517 Python packaging specs, and test-oracle literature. |

**Overall confidence:** HIGH

### Gaps to Address

- **Docker Isolation Runtime Trade-off (`docker-socket-proxy` vs. gVisor/Sysbox/Rootless):** [STACK.md](STACK.md) specifies `tecnativa/docker-socket-proxy` for Compose simplicity, while [PITFALLS.md](PITFALLS.md) emphasizes gVisor (`runsc`), Sysbox, or a rootless out-of-band daemon to eliminate kernel-sharing risks. Phase 1/3 planning must establish a safe baseline for standard Docker Compose (`docker-socket-proxy` + `--cap-drop=ALL` + `no-new-privileges` + `network_mode="none"`) and document optional `runsc`/rootless runtime configuration for untrusted corporate environments.
- **Database Choice Alignment (PostgreSQL vs. SQLite):** [ARCHITECTURE.md](ARCHITECTURE.md) mentions SQLite WAL mode as a single-node alternative, while [STACK.md](STACK.md) standardizes on PostgreSQL `18.7` + `AsyncPostgresSaver` + Valkey + Taskiq in Docker Compose. Adopt PostgreSQL `18.7` from Phase 1 to match `langgraph-checkpoint-postgres` (`3.2.1`) and avoid SQLite lock contention under concurrent SSE/sandbox log streaming.
- **Python Version & Unused-Import Detection (`vermin` / `deptry`):** [FEATURES.md](FEATURES.md) references `vermin` and `deptry`, whereas [STACK.md](STACK.md) lists `ruff`, `ast-grep-py`, `libcst`, and `packaging`. Phase 2 planning should benchmark whether `vermin` is worth adding for Python 3.7–3.12 syntax/module detection beyond `ruff` `UP`/`PYI` rules.
- **Initial Curated Playbook Scope & Air-Gapped Overrides:** Define the exact v1 set of curated Markdown playbooks (e.g., Pydantic v1→v2, SQLAlchemy 1.4→2.0, `openai` v0→v1, `requests`/`urllib3`, Django/Flask/FastAPI) and verify internal PyPI index (`UV_INDEX_URL`) / local LLM endpoint (`langchain-openai`) support if needed for private corporate deployments.

## Sources

### Primary (HIGH confidence)
- `python.org` / `pypi.org` / `npmjs.com` / `postgresql.org` / `valkey.io` — Package & runtime versions verified 2026-12-15 (see [STACK.md](STACK.md))
- `tiangolo.com` — FastAPI native `fastapi.sse` (`0.135.0+`)
- `langchain.com` — LangGraph `interrupt()` and `PostgresSaver` / `AsyncPostgresSaver` HITL durability
- `docs.pypi.org` — PyPI JSON API, PEP 691 Simple JSON, PEP 658 metadata
- `docs.astral.sh` / `libcst.readthedocs.io` / `pypa.io` — `uv`, Ruff `UP` rules, LibCST, PEP 517/632 Python packaging & 3.8→3.12 migration breaking changes
- `docs.docker.com` / `owasp.org` / `gvisor.dev` — Container isolation, `network_mode="none"`, `cap_drop`, and `docker.sock` security boundaries
- `context7.com` / `modelcontextprotocol.io` — Context7 remote MCP documentation lookup

### Secondary (MEDIUM confidence)
- Competitor & ecosystem workflows — Dependabot, Renovate, OpenRewrite/Moderne, Grit.io, Amazon Q Developer Transform, Copilot Workspace, OpenHands, Devin (see [FEATURES.md](FEATURES.md))
- Academic & benchmark literature — METR/SWE-bench agent reward hacking, TOGA/TOGLL characterization test oracles, Michael Feathers characterization testing pattern, supply-chain `setup.py` RCE & prompt injection analyses (see [PITFALLS.md](PITFALLS.md), [ARCHITECTURE.md](ARCHITECTURE.md))

---
*Research completed: 2026-12-15*
*Ready for roadmap: yes*
