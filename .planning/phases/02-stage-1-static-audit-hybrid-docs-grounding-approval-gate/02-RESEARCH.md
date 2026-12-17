# Phase 2: Stage 1 Static Audit, Hybrid Docs Grounding & Approval Gate - Research

**Researched:** 2026-12-17
**Domain:** Python static analysis, dependency/runtime auditing, hybrid documentation grounding, LangGraph durable HITL approval gate, FastAPI + Next.js dashboard UX
**Confidence:** MEDIUM-HIGH (codebase contracts and core tooling HIGH; optional external doc adapters MEDIUM because Tavily was not live-tested without a key; playbook prose content remains implementation-time work)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Phase Boundary (verbatim from `02-CONTEXT.md:8-14`)

> Deliver the read-only, 100% non-executing Stage 1 static audit of a connected legacy Python repository (recursive manifest parsing, Python runtime inference, deprecated syntax/stdlib detection, outdated/yanked/CVE package findings, PEP 517/C-extension build hazards, and AST/CST SDK call-site mapping to exact file paths and line numbers), hybrid documentation grounding (curated Markdown playbooks + PyPI JSON/PEP 691 metadata + Context7 MCP + web search fallback) with version-pinned citations attached to upgrade plan items, and the durable `AWAITING_APPROVAL` pause with a selective plan-toggle approval UI in the dashboard.
>
> Requirements covered: AUDIT-01, AUDIT-02, AUDIT-03, AUDIT-04, DOCS-01, DOCS-02, DOCS-03, PLAN-03, PLAN-04.
>
> Zero repository edits and zero target-code execution are permitted in this phase (Docker sandbox execution, baseline characterization, and Stage 2 migrations belong to Phases 3–5). After approval, runs are parked in `PREPARING_SANDBOX` awaiting Stage 2; they are not executed in Phase 2.

### Locked Decisions (verbatim from `02-CONTEXT.md:18-53`)

### Target Python Inference & Repo Scope
- **D-01:** Infer the repo's current Python version using a fixed precedence order: `requires-python` (pyproject/PEP 621) → `.python-version` → `Dockerfile` `FROM python` tags → CI config (GitHub Actions, `tox.ini`, `.travis.yml`). Use a broad signal set — also detect `setup.cfg [options] python_requires`, literal `setup.py` `python_requires` via AST, trove `Programming Language :: Python` classifiers, `.tool-versions`, and `runtime.txt`. Record ALL detected signals (with source file) on the audit report, and resolve the effective current version by that precedence order. Missing signals are simply absent.
- **D-02:** Default target Python is **3.12**. In the Stage 1 review UI the user may override the target via presets **3.10, 3.11, 3.12, 3.13, 3.14**. Changing the target recomputes target-dependent findings/plan items (deprecated syntax/stdlib flags, version compatibility) before approval and records the target version on the plan snapshot/revision.
- **D-03:** Discovery is **recursive and path-labeled**: walk the cloned workspace and label every manifest and source file by its relative path; nested manifests are in scope (extends the Phase 1 root-only inventory). Scan only **git-tracked files** (respects repo `.gitignore`) and additionally skip virtualenvs (`.venv`, `venv`, `env`), `node_modules`, `build/`, `dist/`, `.tox`, `.pytest_cache`, and `site-packages`. Test files are included in scanning.
- **D-04:** A package declared in multiple manifests is **grouped by package**: one finding per package listing all manifest sources and specs; conflicting requirements across manifests are flagged explicitly as a conflict.
- **D-05:** Deprecated Python syntax/stdlib detection and minimum-version inference use **Ruff `UP` rules + `vermin`**, plus targeted AST checks for Python 3.12 removals/changes (`distutils`, `collections` ABC imports, `pkg_resources`). Add `vermin` as a backend dependency.
- **D-06:** Manifests that cannot be fully parsed statically (dynamic/computed `setup.py` metadata, VCS/URL/private-index entries in `requirements.txt`, malformed lockfiles) are handled as **explicit unknown findings**: continue auditing the rest of the repo, record a dedicated finding with relative path (and line where possible) and severity (warning/blocker), and never execute the manifest or repository code. Stage 1 remains 100% static/non-executing.

### Plan Item Structure, Toggles & Generation
- **D-07:** Upgrade plan items are grouped into tiered sections — **Blockers**, **Breaking SDK & Dependency Migrations**, **Safe Syntax & Runtime Upgrades** (plus informational audit findings). Each actionable unit — one package upgrade (across all its manifests), one target-Python runtime migration, one SDK/API migration, one build-hazard fix — is **independently toggleable**, showing its attached findings/call sites/citations.
- **D-08:** Toggle linkage follows **cascade off + override**: turning a dependency/package item OFF automatically deselects its linked SDK/API migration items and marks its call-site findings as deferred; the user can still manually re-enable dependent items with a visible linkage warning.
- **D-09:** Plan items, severities, grouping, and citations are generated **deterministically** from audit findings + retrieved docs. An LLM is **optional** and may only add plain-language summaries/rationale — it must never create, remove, or alter items, severities, or citations. Stage 1 must be fully functional with **no LLM API key configured**.
- **D-10:** Default selection at `AWAITING_APPROVAL`: **safe mechanical items ON** (safe syntax/runtime/patch+minor dependency upgrades), **riskier items OFF** (major-version/breaking SDK migrations and build-hazard/blocker items) pending explicit opt-in.
- **D-11:** Severity taxonomy is **Blocker / High / Medium / Low** — four actionable severities. Purely informational notes are attached inside item/finding details rather than as a standalone severity.

### Approval Gate, Durable Pause & Re-planning
- **D-12:** Submitting approval persists an immutable plan snapshot + approval record (approver, timestamp, approved item IDs, acknowledged blockers, plan revision/hash), then transitions the run **`AWAITING_APPROVAL → PREPARING_SANDBOX`** and logs a "parked awaiting Stage 2" event. Phase 3 will resume parked runs from `PREPARING_SANDBOX`. Update Phase 1 orphan reconciliation (`reconcile_orphaned_runs`) to exclude/handle parked `PREPARING_SANDBOX` runs so worker restarts do not re-enqueue or mutate them.
- **D-13:** Approval is **hash-pinned**: every plan computation/recompute (including target-Python changes) creates an immutable plan revision with a content hash. The approval request must include the revision ID/hash; on mismatch return **409 Conflict** and require the user to reload/review. The approved revision snapshot is stored permanently.
- **D-14:** Approval requires **at least one selected item**. If any **blocker-severity** finding/item is toggled OFF or unselectable (including ungrounded breaking SDK migrations), require an explicit acknowledgement confirmation before approval; record the acknowledgement with the approval snapshot.
- **D-15:** Toggles and target-version edits are **editable drafts** until approval. Provide an explicit **"Request re-plan"** action that transitions `AWAITING_APPROVAL → PLANNING` (allowed by FSM), recomputes with the currently selected target Python, discards toggle drafts, and generates a new plan revision with default selection. Provide a separate **"Reject / Cancel run"** action that marks the run `CANCELLED`. No plan changes are allowed after approval.

### Hybrid Documentation Grounding & Offline Fallback
- **D-16:** Grounding source priority is: **curated Markdown playbook** (when package + version range matches) → **PyPI JSON/PEP 691 metadata & release notes** for exact resolved target versions → **Context7 MCP** official docs → **web search fallback (Tavily)**. If a playbook and live docs conflict, prefer the playbook guidance but surface the discrepancy/date. All citations are version-pinned.
- **D-17:** v1 bundled curated playbook set: **Pydantic v1→v2, SQLAlchemy 1.4→2.0, Django (2/3→4/5), FastAPI, OpenAI SDK v0→v1, boto3/botocore**, plus a **Python 3.7/3.8→3.12 runtime/stdlib** playbook. Store as structured Markdown with frontmatter (package, version range, breaking patterns, citations) in an expandable loader that supports adding files without code changes.
- **D-18:** When no documentation source can ground an item, **ungrounded breaking SDK/API migration items are classified as blocker severity** and require the explicit blocker acknowledgement before approval. Ungrounded deterministic mechanical syntax/runtime items carry a warning badge and remain approvable. Ungrounded items record the reason/timestamp (e.g., playbook miss, Context7 disabled, web search failed).
- **D-19:** External doc lookup adapters are **env-gated + PostgreSQL-cached**: Context7 MCP URL/API key and web-search (Tavily) keys are optional env config; adapters are cleanly skipped when unconfigured. Cache PyPI/doc responses in PostgreSQL keyed by `(package, version, source)` with TTL/ETag; enforce per-call timeouts and retry; failures degrade to the ungrounded path rather than failing the run.

### Dashboard Audit & Plan Review UX
- **D-20:** Extend the existing run detail page `/runs/[id]` into **two tabs**: **"Overview & Logs"** and **"Audit & Plan"**. Show an attention badge on "Audit & Plan" when approval is pending. No new route.
- **D-21:** The Audit & Plan view uses **collapsible tiered sections** (Blockers, Breaking SDK & Dependency Migrations, Safe Syntax & Runtime Upgrades, informational audit findings) with **severity/category filter chips and search**. Each expanded plan item shows its linked findings (exact `file:line`), current→target versions, severity, version-pinned doc citations, and its independent toggle. After approval, show the locked approved snapshot read-only.
- **D-22:** "Request re-plan" keeps the currently selected target Python version but resets toggles to default selection and creates a new plan revision.

### the agent's Discretion

No separate "the agent's Discretion" section was recorded in `02-CONTEXT.md`; all discussed areas were resolved into Locked Decisions D-01..D-22 (`02-CONTEXT.md:18-53`). No discretion areas are open beyond implementation details inside those decisions.

### Deferred Ideas (OUT OF SCOPE)

- Execution of approved runs from `PREPARING_SANDBOX` onward (airgapped Docker sandboxes, baseline characterization, migration engine, final verification, PR publishing) — Phases 3–5, not Phase 2.
- Custom team playbook editor, multi-step incremental upgrade campaigns, scheduled re-audits — v2 requirements (DOCS-V2-01, PLAN-V2-01, AUDIT-V2-01).
- Full lockfile regeneration inside sandbox and bounded self-healing Docker loop — v2 (MIGR-V2-01/02).
- LLM-synthesized plan generation beyond optional plain-language summaries — not in Phase 2.

None of the discussion expanded Phase 2 scope beyond the roadmap boundary.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description (verbatim from `.planning/REQUIREMENTS.md`) | Research Support |
|----|----------------------------------------------------------|-------------------|
| AUDIT-01 | System parses Python dependency manifests (`requirements.txt`, `pyproject.toml`, `poetry.lock`, `setup.py`, `setup.cfg`) using 100% static analysis without executing `setup.py` or arbitrary repository code | Static manifest parsing design with `tomllib` + `packaging` + `configparser` + `ast.literal_eval` only; non-execution tests; `setup.py` AST extraction pattern; `git ls-files` scope (see Architecture Patterns, Code Examples, Validation Architecture) |
| AUDIT-02 | System infers current and target Python runtime versions from repo configuration (`requires-python`, `.python-version`, `Dockerfile`, CI config) and flags deprecated syntax and stdlib usages (e.g., Python 3.7/3.8 → 3.12+) | D-01 precedence + expanded signal list; D-02 presets/recompute; Ruff `UP` + `vermin` + targeted AST removal map; verified CLI flags and probe results (see Patterns 2–3, Code Examples, Pitfalls) |
| AUDIT-03 | System flags outdated PyPI packages, yanked releases, known CVEs (`pip-audit`), and PEP 517/C-extension build hazards | PyPI JSON/PEP 691 metadata adapter; static `pip-audit --no-deps --disable-pip` pattern verified against pinned requirements; build-hazard heuristics; package grouping/conflicts (see Patterns 2–4, Code Examples) |
| AUDIT-04 | System maps breaking third-party SDK and framework API usages to exact file paths and line numbers using AST/CST symbol analysis | Stdlib `ast` import/symbol resolution + call/decorator mapping with 1-based `lineno`; optional `libcst`/`ast-grep-py`; playbook-defined patterns; parse-failure handling as unknown findings (see Patterns 2–4, Code Examples) |
| DOCS-01 | System queries PyPI JSON/PEP 691 metadata for target package versions and release notes | Verified `https://pypi.org/pypi/{pkg}/json` fields and PEP 691 `application/vnd.pypi.simple.v1+json` (`api-version 1.4`) fields; cache contract; release-note extraction limitations (see Pattern 4, Code Examples, Pitfalls) |
| DOCS-02 | System loads curated Markdown migration playbooks for high-churn Python libraries (e.g., Pydantic v1→v2, SQLAlchemy 1.4→2.0, Django/FastAPI, OpenAI/boto3) | D-17 seven v1 playbooks; YAML-frontmatter loader via PyYAML `safe_load`; `packaging.specifiers` version-range matching; expandable directory (see Pattern 4, Code Examples) |
| DOCS-03 | System retrieves live official documentation via Context7 MCP and web search fallback, attaching version-pinned doc citations to upgrade plan items and PR summaries | Verified Context7 MCP endpoint/tools + `mcp` 2.3.0 client API probe; `tavily-python` 0.8.5 signature; env-gated adapters; priority/conflict/discrepancy rules and ungrounded reason/timestamp (see Pattern 4, Code Examples, Assumptions Log) |
| PLAN-03 | System pauses execution at a durable `AWAITING_APPROVAL` gate after Stage 1 and never modifies repository code or launches target execution prior to approval | LangGraph `interrupt()` + `Command(resume=...)` verified on installed `langgraph 1.3.3`; separate gate node; durable `run_commands`; FSM transitions verified; parked `PREPARING_SANDBOX` exclusion from orphan reconciliation (see Patterns 1 & 5, Pitfalls, Validation Architecture) |
| PLAN-04 | User can inspect the structured Stage 1 audit report (severities, current vs target versions, affected call sites, doc citations) and selectively toggle individual dependency or migration items on/off before approving | Tiered collapsible Audit & Plan tab + filters/search + cascade linkage + acknowledgement + hash-pinned 409 flow; approval/read-only snapshot contracts; frontend testable pure selection module (see Patterns 3, 5, 6, Validation Architecture) |

</phase_requirements>

## Project Constraints (from AGENTS.md / GEMINI.md)

**`AGENTS.md`:** none exists at the repository root. The project instruction file is `C:/Users/shrey/Documents/Crowbar/GEMINI.md` (206 lines), read in full this session. Treat its directives with the same authority as locked decisions.

**Project-level constraints (`GEMINI.md:11-16`, verbatim):**

> - **Safety & Isolation**: Untrusted or broken legacy code and tests must execute inside an isolated Docker sandbox, never directly on the host server.
> - **Verification Integrity**: Test results reported to the user and attached to PRs must reflect real sandbox execution; failures must be surfaced transparently rather than masked.
> - **Documentation Grounding**: Code and API upgrades must cite live PyPI/official docs or curated migration guides rather than relying solely on stale model memory.
> - **Self-Hosted Simplicity**: Deployable for a single internal team without SaaS multi-tenancy overhead.

**Actionable directives for Phase 2 (all quoted from `GEMINI.md`):**

| Directive | Verbatim constraint / rule | Implication for Phase 2 |
|-----------|----------------------------|--------------------------|
| Static non-execution | "Executing target repo code/tests on the host worker" is in **What NOT to Use** (`GEMINI.md:132`); remediation is Docker sandboxes for test execution | Stage 1 must never execute repo code, `setup.py`, tests, pip installs, or untrusted tooling configs; only static parsing/subprocess allowlist |
| Docker socket / isolation | "Raw `/var/run/docker.sock` mounted directly into API/worker containers" is forbidden (`GEMINI.md:133`) | Phase 2 does not use Docker at all; no Docker socket access needed |
| Deterministic syntax upgrades | "Regex-only or pure LLM full-file rewrites for Python syntax upgrades" in **What NOT to Use** (`GEMINI.md:134`) | Use Ruff `UP` + `vermin` + AST checks; no regex-only call-site detection |
| Documentation grounding | "Relying solely on LLM training weights for third-party API migrations" in **What NOT to Use** (`GEMINI.md:135`) | Hybrid grounding with version-pinned citations; LLM optional summaries only (D-09/D-16) |
| Verification integrity | "Trusting LLM-reported test outcomes" in **What NOT to Use** (`GEMINI.md:136`) | Not exercised in Phase 2 (no test execution); keep deterministic plan data |
| Secret storage | "Storing GitHub OAuth tokens/PATs in browser `localStorage` or plaintext DB columns" in **What NOT to Use** (`GEMINI.md:137`) | Reuse existing BFF HttpOnly cookies/TokenVault; never place secrets in plan snapshots, findings, SSE, or long-lived checkpoint state |
| SSE transport | `sse-starlette` in **What NOT to Use** (`GEMINI.md:138`) | Continue using FastAPI native SSE + existing replayable event stream |
| Stack versions | `GEMINI.md:46-59` lists ruff `0.17.7`, libcst `1.9.0`, ast-grep-py `0.51.4`, pip-audit `2.10.1`, packaging `26.3`, httpx `0.29.0`, mcp `2.3.0`, tavily-python `0.8.5`; `GEMINI.md:30` lists host Python `3.14.11` | Registry/lock probes found packaging `26.4` and local Python `3.14.8` (`[VERIFIED: PyPI JSON probe / local env probe]`); use lock-current versions, do not downgrade packaging |
| No conventions yet | "Conventions not yet established. Will populate as patterns emerge during development." (`GEMINI.md:168`) | Follow existing codebase patterns from Phase 1 (Pydantic models, `_JSONType`, `emit_run_event`, `bffFetch`, Tailwind tokens) |
| Project skills | "No project skills found." (`GEMINI.md:182`) | No project skill patterns to apply |
| GSD workflow enforcement | "Before using Edit, Write, or other file-changing tools, start work through a GSD command..." (`GEMINI.md:189-197`) | Execution must run through GSD workflow commands; research/plan artifacts stay in sync |

**GSD configuration constraints (`[VERIFIED: .planning/config.json:23-54]`, verbatim values):**

- `"nyquist_validation": true` (line 27) and `"ui_phase": true` (line 31) → include Validation Architecture and UI-oriented research.
- `"security_enforcement": true` (line 52), `"security_asvs_level": 1` (line 53), `"security_block_on": "high"` (line 54) → include Security Domain at ASVS L1.
- `"human_verify_mode": "end-of-phase"` (line 35) and `"commit_docs": true` (line 3).

## Summary

Phase 2 replaces the Phase 1 read-only inventory stub with the full Stage 1 pipeline: git-tracked recursive static audit, Python runtime signal inference and target recomputation, outdated/yanked/CVE/build-hazard findings, AST call-site mapping to `file:line`, deterministic tiered plan revisions, hybrid version-pinned documentation grounding, and a durable `AWAITING_APPROVAL` pause served by the existing run detail page. The repository already has the right seams: `fsm.py` permits `AUDITING → PLANNING → AWAITING_APPROVAL → PREPARING_SANDBOX` and `AWAITING_APPROVAL → PLANNING | CANCELLED`; `graph.py` explicitly marks `inventory_audit_node` for replacement; `tasks.py` uses `AsyncPostgresSaver` checkpoints; `emit_run_event` provides scrubbed SSE telemetry; the Next.js BFF proxy automatically exposes new `/api/v1/...` routes.

The key research findings are operational, not conceptual. First, the installed Python stack already works: Ruff 0.17.7, `vermin` 1.9.2, `pip-audit` 2.10.1, `mcp` 2.3.0, `tavily-python` 0.8.5, `libcst` 1.9.0, and `ast-grep-py` 0.51.4 all install and import/run on the backend's Python 3.14.8 environment. Second, the production backend Dockerfile builds with `uv sync --frozen --no-dev`, so `ruff` (currently in the dev dependency group) must move into runtime dependencies before the worker can audit inside Compose; new dependencies also require a lock refresh because Compose builds with `--frozen`. Third, `vermin` detects minimum versions and some Python 2 syntax but does **not** flag 3.12 removals like `distutils` or `pkg_resources`; the D-05 targeted AST checks are strictly necessary, while Ruff `UP035` caught `from collections import Mapping`. Fourth, `pip-audit` can remain 100% static only when run on a synthetic pinned requirements file with `--no-deps --disable-pip --format json` (verified: it found 10 vulnerabilities for `requests==2.19.0` and exited 1). Fifth, LangGraph `interrupt()` works as expected on 1.3.3 (`__interrupt__` returned on first invoke, `aget_state(...).next == ('gate',)`, `Command(resume=...)` completes), but the gate must be a separate node with no side effects before `interrupt()` because the node re-runs from the top on resume.

**Primary recommendation:** Build a pure-Python `crowbar.audit` package of small, deterministic analyzers + grounding adapters operating only on a verified `git ls-files` snapshot, persist immutable `audit_reports` and hash-pinned `plan_revisions` plus a `run_commands` resume queue, and wire a two-node LangGraph continuation (`plan_node → approval_gate_node` using `interrupt()`/`Command(resume=...)`) whose approval endpoint upserts an immutable `run_approvals` snapshot, transitions the FSM to `PREPARING_SANDBOX`, and excludes parked `PREPARING_SANDBOX` runs from orphan recovery. Build the UI as an "Audit & Plan" tab on `/runs/[id]` driven entirely by server-validated revision hashes and default selections.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Git-tracked recursive static audit (manifests, runtime signals, syntax/stdlib, deps/CVEs, AST call sites) | API / Backend (Taskiq worker) | Database / Storage | Untrusted repo files are read only by the worker's host-side scan code; no browser or install-time execution; results persist to PostgreSQL |
| Target Python inference, preset override recomputation (D-01/D-02) | API / Backend (worker) | Database / Storage | Needs workspace file signals + persisted audit report; browser only requests a target value |
| Deterministic plan generation, severities, defaults, linkage, content hash (D-07..D-11, D-13) | API / Backend (worker) | Database / Storage | Authoritative plan must never be computed in the browser; revisions persisted immutably |
| Hybrid doc grounding (playbooks → PyPI → Context7 → Tavily) + cache (D-16..D-19) | API / Backend (worker adapters) | Database / Storage | External calls use server-side env secrets, timeouts, retry, and PostgreSQL cache; repo text is untrusted input |
| Durable approval pause, resume orchestration, parked state (D-12..D-15) | API / Backend (FastAPI + worker) | Database / Storage | LangGraph checkpoint + PostgreSQL command/approval rows are the source of truth; worker is the only graph runner |
| Approval validation, hash pinning, 409 conflict, cancel/re-plan transitions | API / Backend (FastAPI) | Database / Storage | Must validate under row lock (`transition_run_state` uses `SELECT ... FOR UPDATE`), not in client |
| Session auth, CSRF, BFF proxying of new endpoints | Frontend Server (Next.js route handlers) | API / Backend | Existing proxy already checks CSRF for mutations and injects Bearer token; no new BFF route needed (`web/.../api/proxy/[...path]/route.ts:41-54`) |
| Audit & Plan tab: tiered collapsible sections, filters/search, toggles, acknowledgement, target selector | Browser / Client | API / Backend | Interactive draft selection lives in client; server validates and persists; no new route (D-20) |
| Live plan/audit progress and attention updates | Browser / Client (EventSource) | API / Backend (`emit_run_event` + SSE) | Reuse replayable SSE; browser closes only on terminal events; add any new event names to fixed listener list |

## Standard Stack

### Core (Phase 2 additions and changes)

| Library / Tool | Version | Purpose | Why Standard |
|---------------|---------|---------|--------------|
| `ruff` | `0.17.7` | Deterministic Python syntax modernization findings (`UP` rules) | Already in project (`backend/pyproject.toml:29`, `backend/uv.lock:1349-1351`); must move from dev group to runtime dependencies because runtime Docker image uses `--no-dev` (see Pitfalls) |
| `vermin` | `1.9.2` | Minimum Python version inference + legacy syntax detection | Locked by D-05; verified CLI/Python API on backend Python 3.14.8; PyPI upload 2026-10-19 `[VERIFIED: PyPI JSON probe 2026-12-17; local CLI probe]` |
| `pip-audit` | `2.10.1` | Vulnerability lookup via PyPI Advisory/OSV for statically resolved pins | Listed in project STACK (`GEMINI.md:49`); verified static invocation (`--no-deps --disable-pip --format json`) against pinned temp requirements |
| `packaging` | `26.4` | PEP 440 versions/specifiers, PEP 508 requirements, markers, semver jump severity | Already installed transitively and locked (`backend/uv.lock:1031-1033`); declare directly because Phase 2 imports it. Note `GEMINI.md:50` says `26.3`; lock-current is `26.4` |
| `pyyaml` | `6.0.5` | Typed YAML frontmatter loading for Markdown playbooks (`yaml.safe_load`) | Already installed transitively and locked (`backend/uv.lock:1287-1289`); declare directly; avoids extra `python-frontmatter` dependency |
| `mcp` | `2.3.0` | Async MCP client for Context7 `resolve-library-id` / `query-docs` | Listed in project STACK (`GEMINI.md:58`); live Context7 MCP handshake/tool call verified with this version; env-gated (D-19) |
| `tavily-python` | `0.8.5` | Env-gated web search fallback adapter | Listed in project STACK (`GEMINI.md:59`); verified import + `TavilyClient.search` signature on Python 3.14; live call not run without API key |

### Supporting / existing (already present, reuse)

| Library / Tool | Version | Purpose | When to Use |
|---------------|---------|---------|-------------|
| Python | `3.14.8` (probe) / `requires-python = ">=3.14,<3.15"` (`backend/pyproject.toml:5`) | Runtime for FastAPI/worker and static analyzers | All audit/planning code runs here; never use host Python to execute repo code |
| LangGraph + AsyncPostgresSaver | `langgraph 1.3.3`, `langgraph-checkpoint-postgres 3.3.0` (installed) | Durable interrupt/resume approval gate | Gate node uses `langgraph.types.interrupt` / `Command(resume=...)` (probe verified) |
| FastAPI + Pydantic v2 | `fastapi>=0.168.0`, `pydantic>=2.14.4` (`pyproject.toml:7-8`) | Audit/plan/approval REST endpoints + response models | New routes under existing `/api/v1/runs/{run_id}/...` router |
| SQLAlchemy async + psycopg v3 + Alembic | `sqlalchemy>=2.1.10`, `psycopg>=3.3.10`, `alembic>=1.20.1` (`pyproject.toml:13-15`) | New tables/migration `0002` for reports/revisions/approvals/cache/commands | Follow `_JSONType` + UUID PK patterns in `db/models.py` |
| httpx | `0.29.0` (`pyproject.toml:19`) | PyPI JSON + PEP 691 HTTP calls | Use `httpx.AsyncClient` with timeout; fixed allowlisted URLs only |
| Taskiq + Valkey | existing `taskiq`, `taskiq-redis`, `taskiq-fastapi` | Resume worker invocation via existing `execute_run_task` queue + events | Enqueue `execute_run_task.kiq(str(run_id))` after writing durable command row |
| `ast` / `tomllib` / `configparser` / `hashlib` (stdlib) | Python 3.14.8 stdlib (probed `tomllib` import OK) | Static Python/setup.py AST analysis, TOML/INI parsing, canonical SHA-256 | Primary implementation for manifest parsing and call-site mapping |
| Next.js / React / React Query / lucide-react / Tailwind v4 | `next 16.5.1`, `react 19.3.1`, `@tanstack/react-query ^5.108.7`, `lucide-react ^1.91.0`, `tailwindcss ^4.3.5` (`web/package.json:12-29`) | Audit & Plan tab UI | No new frontend dependency needed |
| pytest + pytest-asyncio | `pytest>=9.2.0`, `pytest-asyncio` (`pyproject.toml:26-30`) | Backend test suite | Use existing `asyncio_mode = "auto"` and fake session/checkpointer patterns |
| Node test runner | Node `24.12.0` (`node --test tests/bff.test.ts`, `web/package.json:10`) | Frontend pure-logic tests | Add `web/tests/plan-selection.test.ts` for cascade/filter logic |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Stdlib `ast` for call-site mapping and targeted checks | `ast-grep-py 0.51.4` | Faster structural pattern queries over huge repos; adds Rust binding (installs/imports on Python 3.14 per probe). Use only if AST visitor performance is inadequate; `STACK.md` lists it as an accelerator |
| Stdlib `ast` | `libcst 1.9.0` | Lossless CST preserves comments/formatting; needed for Phase 4 codemods, unnecessary for read-only `file:line` audit. `libcst.parse_module` exists (probe) |
| `pip-audit` CLI on synthetic pinned requirements | `pip_audit._service.PyPIService` / `OsvService` direct | Private `_service` module API (introspected; `ResolvedDependency`, `query_all`) is not public/stable; CLI JSON schema is stable and verified |
| PyYAML `safe_load` frontmatter | `python-frontmatter` | Extra undetected/uninstalled dependency for a simple `---` split; no gain |
| `mcp` SDK for Context7 | raw `httpx` JSON-RPC/SSE | Probe works but reimplements MCP session/SSE handling; SDK already verified against `https://mcp.context7.com/mcp` |
| `vermin` CLI text parse | `vermin.detect` / `vermin.detect_paths` programmatic API | Signatures verified (`detect(source, config=None, path=None)`, `detect_paths(paths, hidden=False, processes=12, ignore_chars=None, scan_symlink_folders=False, config=None)`), but return shape not documented in probe; CLI with `--no-config-file` is predictable. Prefer CLI initially; inspect programmatic API if parsing is brittle |
| `basedpyright 1.40.2` | none | Post-migration type/symbol verification belongs to Phase 5, not read-only Stage 1; keep out of Phase 2 dependencies |

**Installation:**

```bash
# From backend/ — updates pyproject.toml + uv.lock. Compose images use --frozen, so lock MUST be refreshed.
cd backend
# 1) Move ruff out of [dependency-groups].dev into [project].dependencies (currently pyproject.toml:29)
# 2) Add runtime dependencies (direct imports):
uv add vermin==1.9.2 pip-audit==2.10.1 packaging==26.4 pyyaml==6.0.5 mcp==2.3.0 tavily-python==0.8.5 ruff==0.17.7
uv lock
# optional only if stdlib ast is insufficient:
# uv add libcst==1.9.0 ast-grep-py==0.51.4
```

**Version verification (2026-12-17):**

```text
PyPI JSON probe (latest version, upload date, requires_python):
  vermin        1.9.2  2026-10-19  >=3.0
  pip-audit     2.10.1 2026-06-10  >=3.10
  libcst        1.9.0  2026-07-29  >=3.9
  ast-grep-py   0.51.4 2026-12-12  >=3.8
  mcp           2.3.0  2026-10-02  >=3.10
  tavily-python 0.8.5  2026-10-06  >=3.8
  basedpyright  1.40.2 2026-10-04  >=3.10
  ruff          0.17.7 2026-12-10  >=3.7
  packaging     26.4   2026-11-23  >=3.10
  httpx         0.29.0 2026-11-26  >=3.10
Local backend Python 3.14.8 probes: `vermin --version` -> 1.9.2; `pip-audit --version` -> 2.10.1;
`ruff --version` -> 0.17.7; `import libcst, ast_grep_py, mcp, tavily` all succeeded.
```

## Package Legitimacy Audit

> **Seam limitation:** `gsd_run` / `gsd-tools.cjs` was not found on `PATH` and no local checkout was found, so `gsd_run query research-plan`, `query classify-confidence`, and `query package-legitimacy check` could not be executed in this environment. The audit below uses direct PyPI JSON metadata (`https://pypi.org/pypi/<pkg>/json`), PyPIStats weekly downloads where the endpoint returned data, project URLs, and local `uv`/CLI probes. Per the package provenance rule, all new package names are tagged `[ASSUMED]` for seam certification and **must be gated behind a `checkpoint:human-verify` task before adding dependencies**.

| Package | Registry | Age (first upload) | Downloads (last week, PyPIStats probe) | Source Repo | Verdict | Disposition |
|---------|----------|--------------------|----------------------------------------|-------------|---------|-------------|
| `vermin` | PyPI | ~8.8 yrs (2018-03-06) | 133,948 | github.com/netromdk/vermin | OK (direct probe) `[ASSUMED: seam]` | Approved — decision-locked (D-05); add human-verify checkpoint before install |
| `pip-audit` | PyPI | ~5.3 yrs (2021-09-16) | 10,954,478 | github.com/pypa/pip-audit | OK (direct probe) `[ASSUMED: seam]` | Approved — human-verify checkpoint before install |
| `mcp` | PyPI | ~2.1 yrs (2024-11-20) | 95,242,305 | modelcontextprotocol.io (`project_urls`; official SDK docs `py.sdk.modelcontextprotocol.io`) | OK (direct probe) `[ASSUMED: seam]` | Approved — env-gated adapter; human-verify checkpoint |
| `tavily-python` | PyPI | ~3.3 yrs (2023-09-06) | not returned by pypistats probe | github.com/tavily-ai/tavily-python | OK (direct probe; no download signal) `[ASSUMED: seam]` | Approved — env-gated adapter; human-verify checkpoint |
| `libcst` (optional) | PyPI | ~7.4 yrs (2019-08-07) | 9,796,663 | github.com/Instagram/LibCST | OK (direct probe) `[ASSUMED: seam]` | Optional — only if needed; human-verify checkpoint |
| `ast-grep-py` (optional) | PyPI | ~3.1 yrs (2023-11-06) | not returned by pypistats probe | github.com/ast-grep/ast-grep | OK (direct probe; recent latest upload 2026-12-12) `[ASSUMED: seam]` | Optional — only if AST visitor inadequate; human-verify checkpoint |
| `ruff` (existing project dep) | PyPI | ~4.3 yrs (2022-08-27) | 117,298,818 | docs.astral.sh/ruff | Already locked in `backend/uv.lock:1349-1351` | Move from dev to runtime dependency (version unchanged `0.17.7`) |
| `packaging` (existing transitive) | PyPI | ~12.3 yrs (2014-09-05) | 522,184,333 | github.com/pypa/packaging | Already locked in `backend/uv.lock:1031-1033` | Declare directly (`26.4`) |
| `pyyaml` (existing transitive) | PyPI | not probed; locked `6.0.5` (`backend/uv.lock:1287-1289`) | not probed | official PyYAML project | Already locked | Declare directly (`6.0.5`) |

**Packages removed due to [SLOP] verdict:** none.
**Packages flagged as suspicious [SUS]:** none — all probed packages have long histories, active releases, and identifiable official repositories; the only gap is the unavailable seam verdict.

*All packages discovered from training data/WebSearch would require `[ASSUMED]` regardless of registry lookup. Here the names come from locked decisions (`02-CONTEXT.md:26`, `02-CONTEXT.md:43-46`) and project research (`GEMINI.md:44-59`), and PyPI metadata confirms existence; the planner should still add one dependency-install human-verify checkpoint covering the table above.*

## Architecture Patterns

### System Architecture Diagram

```text
                    ENTRY POINT (Phase 1, unchanged)
  GitHub repo ──(shallow clone via GIT_ASKPASS)──> Worker clone_node ──> Run: QUEUED→CLONING
                                                         │  base_commit_sha, workspace rclone
                                                         ▼
┌────────────────────────── WORKER: Stage 1 static audit (NO repo code execution) ──────────────────────────┐
│ audit_node  (Run: CLONING→AUDITING→PLANNING)                                                                │
│  git ls-files -s -z (tracked files, mode check, symlink guard)                                             │
│    ├─ manifest parsers: pyproject.toml (tomllib), requirements*.txt, setup.cfg, setup.py (AST literal),   │
│    │  poetry.lock (tomllib), .python-version, Dockerfile, CI configs, tool-versions, runtime.txt           │
│    ├─ runtime inference: signals + precedence D-01 → current_python; group pkgs across manifests (D-04)    │
│    ├─ syntax/stdlib: ruff --isolated --select UP --target-version; vermin --no-config-file; AST removal map │
│    ├─ call sites: stdlib ast import/symbol resolution → findings at relative file:line (D-06 on failures) │
│    └─ dependencies: PyPI JSON/PEP 691 (outdated/yanked/build hazard) + pip-audit on synthetic pinned reqs   │
│  persists audit_reports (immutable report JSON) + legacy runs.inventory_summary_json                        │
└──────────────────────────────────────────────┬─────────────────────────────────────────────────────────────┘
                                               ▼
┌────────────────────────── WORKER: plan_node  (Run: PLANNING→AWAITING_APPROVAL) ────────────────────────────┐
│ deterministic plan builder (D-07..D-11): tiers, severities, default selection, linkage, item IDs           │
│ docs grounding priority (D-16..D-19): curated playbook → PyPI JSON/PEP 691 → Context7 MCP → Tavily        │
│    fail/timeout/unconfigured ──> ungrounded {reason, timestamp}; breaking SDK ungrounded => Blocker        │
│ persists plan_revisions (immutable JSON snapshot + canonical SHA-256 content_hash + target_python)         │
└──────────────────────────────────────────────┬─────────────────────────────────────────────────────────────┘
                                               ▼
                    WORKER: approval_gate_node  ── interrupt({plan_revision_id, content_hash, ...}) ──┐
                                               │                                                          │
                     (pending interrupt persisted in AsyncPostgresSaver checkpoint; status=AWAITING_APPROVAL)
                                               │                                                          │
                                               ▼                                                          │
        ┌─────────────────────────────── HUMAN APPROVAL UI (Browser /runs/[id]?tab=audit) ───────────────┐  │
        │ "Overview & Logs" | "Audit & Plan" (attention badge)                                              │  │
        │   tiered collapsible sections, filter chips/search, toggles (drafts, cascade-off)                 │  │
        └───────────────┬───────────────────────────┬───────────────────────────────┬──────────────────────┘  │
                        │ POST approval             │ POST replan {target}          │ POST cancel            │
                        ▼                           ▼                               ▼                        │
┌───────────────── API / BFF (auth + CSRF) ────────────────────────────────────────────────────────────────┐ │
│ Approval: validate revision/hash (409 on mismatch), selected≥1, blocker acks under row lock                │ │
│   persist run_approvals → Run AWAITING_APPROVAL→PREPARING_SANDBOX → event "parked awaiting Stage 2"         │ │
│   insert run_commands(approve) → enqueue execute_run_task(run_id)                                           │ │
│ Replan: Run AWAITING_APPROVAL→PLANNING → insert run_commands(replan,target) → enqueue execute_run_task     │ │
│ Cancel: Run AWAITING_APPROVAL→CANCELLED → terminal event                                                    │ │
└───────────────────────────────────────────────┬──────────────────────────────────────────────────────────┘
                                               │ Taskiq job (durable run_commands row)
                                               ▼
                          WORKER: load pending run_commands → graph.ainvoke(Command(resume=payload)) ────────┘
                                 │                         │
                       action=replan                action=approve
                                 ▼                         ▼
                       conditional edge → plan_node   gate returns → END (run parked in PREPARING_SANDBOX)
                       (new revision, defaults reset)  (Phase 3 resumes from PREPARING_SANDBOX)

EXTERNAL BOUNDARIES (server-side only, env-gated, timeout+cache): PyPI JSON/PEP 691 HTTPS · Context7 MCP HTTPS · Tavily HTTPS
```

### Recommended Project Structure

```text
backend/
├── alembic/versions/
│   └── 0002_stage1_audit_plan_approval.py   # new tables/indexes; never touches LangGraph checkpoint tables
├── src/crowbar/
│   ├── audit/
│   │   ├── contracts.py            # Pydantic AuditReport, Finding, PlanRevision, PlanItem, Citation, Ack models
│   │   ├── scope.py                # git ls-files scope, skip-dir filters, symlink/size/binary guards
│   │   ├── manifests.py            # static parsers + package grouping/conflicts + unknown findings
│   │   ├── runtime_infer.py        # D-01 signals and precedence; target presets
│   │   ├── syntax_scan.py          # ruff wrapper, vermin wrapper, AST removal checks, parse-failure findings
│   │   ├── callsites.py            # import/symbol resolution and call/decorator mapping
│   │   ├── dependencies.py         # PyPI metadata resolution, pip-audit static wrapper, build hazards
│   │   ├── plan.py                 # deterministic tiering/defaults/linkage/hash
│   │   ├── grounding.py            # source priority, conflict/discrepancy, ungrounded reason/timestamp
│   │   ├── docs_adapters.py        # pypi, context7 (mcp), tavily + TTL/ETag cache + timeouts
│   │   └── playbooks/
│   │       ├── loader.py           # frontmatter + Pydantic validation + SpecifierSet matching
│   │       ├── pydantic-v1-to-v2.md
│   │       ├── sqlalchemy-1.4-to-2.0.md
│   │       ├── django-2-3-to-4-5.md
│   │       ├── fastapi.md
│   │       ├── openai-sdk-v0-to-v1.md
│   │       ├── boto3-botocore.md
│   │       └── python-3.7-3.8-to-3.12.md
│   ├── orchestrator/
│   │   ├── graph.py                # replace stub with build_stage1_graph (or extend builder)
│   │   ├── tasks.py                # detect pending run_commands + Command(resume=...)
│   │   ├── broker.py               # exclude PREPARING_SANDBOX from reconcile_orphaned_runs
│   │   └── fsm.py                  # extend _MUTABLE_RUN_FIELDS only if new Run columns added
│   ├── api/
│   │   └── runs.py (or new audit/plan routes module included in main.py)
│   ├── db/models.py                # AuditReport, PlanRevision, RunApproval, DocCache, RunCommand
│   └── config.py                   # optional Context7/Tavily settings
└── tests/
    ├── test_audit_manifests.py
    ├── test_runtime_inference.py
    ├── test_syntax_and_stdlib.py
    ├── test_dependency_audit.py
    ├── test_callsites.py
    ├── test_playbooks.py
    ├── test_grounding_priority.py
    ├── test_plan_builder.py
    ├── test_approval_gate.py
    ├── test_plan_api.py
    └── helpers/audit_fixtures.py

web/
├── src/app/runs/[id]/page.tsx      # two-tab shell (Overview & Logs / Audit & Plan)
├── src/components/audit/           # AuditPlanTab, TierSection, PlanItemCard, CitationList, ConfirmModal...
├── src/lib/plan-selection.ts       # pure cascade/default/filter/ack logic (testable)
├── src/hooks/useRunEvents.ts       # add any new event names to EVENT_NAMES
└── tests/plan-selection.test.ts    # node --test pure selection/cascade/filter behavior
```

### Verified Codebase Integration Points (verbatim quotes beside claims)

| Integration point | Verified fact (verbatim quote + citation) | Phase 2 consequence |
|-------------------|------------------------------------------|---------------------|
| FSM transitions | `RunState.AUDITING: frozenset({RunState.PLANNING, RunState.COMPLETED, RunState.FAILED, RunState.CANCELLED})`; `RunState.AWAITING_APPROVAL: frozenset({RunState.PREPARING_SANDBOX, RunState.PLANNING, RunState.FAILED, RunState.CANCELLED})` `[VERIFIED: backend/src/crowbar/orchestrator/fsm.py:30-38]` | All Phase 2 transitions already legal; no FSM graph change needed |
| Transition helper field whitelist | `unsupported = set(updates.keys()) - _MUTABLE_RUN_FIELDS` / `raise ValueError(f"Unsupported Run update field(s): ...")` `[VERIFIED: backend/src/crowbar/orchestrator/fsm.py:101-103]`; fields end at `"completed_at"` `[VERIFIED: backend/src/crowbar/orchestrator/fsm.py:61-72]` | If new columns are added to `runs`, add them to `_MUTABLE_RUN_FIELDS`; otherwise use separate table writes. No new `runs` columns are required by the recommended design |
| Orphan reconciliation bug surface | `in_flight_states = tuple(state for state in ACTIVE_RUN_STATES if state not in {RunState.QUEUED, RunState.AWAITING_APPROVAL})` `[VERIFIED: backend/src/crowbar/orchestrator/broker.py:52-54]` | Parked `PREPARING_SANDBOX` runs are currently treated as orphans on worker restart; add `RunState.PREPARING_SANDBOX` exclusion (D-12) and test |
| Phase 1 stub to replace | `"""Phase 1 read-only inventory stub. Phase 2 replaces this node with full static AST/CVE/docs auditing and a LangGraph \`interrupt()\` gate transitioning to \`AWAITING_APPROVAL\`."""` `[VERIFIED: backend/src/crowbar/orchestrator/graph.py:158-163]` | Replace `inventory_audit_node`; keep `_MANIFEST_FILENAMES` values: `"requirements.txt", "pyproject.toml", "poetry.lock", "setup.py", "setup.cfg", ".python-version"` `[VERIFIED: graph.py:21-28]` as minimum manifest set and extend recursively |
| Existing resume mechanism | `if resumed and existing_checkpoint is not None: await graph.ainvoke(None, config=config)` `[VERIFIED: backend/src/crowbar/orchestrator/tasks.py:102-106]` | `ainvoke(None)` cannot answer a pending `interrupt()`; add pending-command detection and call `graph.ainvoke(Command(resume=payload), config)` |
| Worker entrypoint | `@broker.task(task_name="crowbar.execute_run")` / `async def execute_run_task(run_id: str, context: Annotated[Context, TaskiqDepends()])` `[VERIFIED: backend/src/crowbar/orchestrator/tasks.py:150-153]` | Keep one-argument `run_id` signature; worker reads durable `run_commands` row, avoiding changes to all enqueue call sites |
| Existing trigger route | `phase_scope="foundation"` `[VERIFIED: backend/src/crowbar/api/repos.py:343-345]`; `await execute_run_task.kiq(str(run.id))` `[VERIFIED: backend/src/crowbar/api/repos.py:354]` | Decide whether Phase 2 runs keep `"foundation"` or use a new `phase_scope`; do not break existing `RunSummaryResponse` consumers |
| Persistence pattern | `_JSONType = JSON().with_variant(JSONB(), "postgresql")` `[VERIFIED: backend/src/crowbar/db/models.py:28]`; `RunState` enum values end with `AWAITING_APPROVAL = "AWAITING_APPROVAL"` / `PREPARING_SANDBOX = "PREPARING_SANDBOX"` `[VERIFIED: models.py:35-51]` | New tables use UUID PKs, `_JSONType`, timezone-aware timestamps, named constraints/indexes like Phase 1 |
| Telemetry API | `async def emit_run_event(session, valkey, scrubber, run_id, *, event_type, stage, level, message, payload=None, is_terminal=False)` `[VERIFIED: backend/src/crowbar/services/telemetry.py:21-34]`; channel `return f"crowbar:run:{run_id}:events"` `[VERIFIED: telemetry.py:16-18]` | Use for audit/plan/parked/cancel events; messages/payloads are scrubbed, committed, and published |
| Run API router prefix | `router = APIRouter(prefix="/api/v1/runs", tags=["runs"])` `[VERIFIED: backend/src/crowbar/api/runs.py:30]` | Add audit/plan/approval/replan/cancel routes under this prefix |
| BFF proxy mapping | `const upstreamUrl = new URL(\`${getApiBaseUrl()}/api/v1/${joinedPath}\`);` `[VERIFIED: web/src/app/api/proxy/[...path]/route.ts:41-42]`; `bffFetch` builds `/api/proxy/${path.replace(/^\/+/, "")}` `[VERIFIED: web/src/lib/api-client.ts:51-53]` | Frontend calls `bffFetch("runs/${runId}/plan")` → backend `/api/v1/runs/{run_id}/plan`; no new proxy route. Mutations auto-send CSRF header (`api-client.ts:44-49`) |
| SSE event allowlist | `const EVENT_NAMES = ["stage_changed", "clone_completed", "run_completed", "run_failed", "run_resumed", "run_requeued", "log", "message"] as const;` `[VERIFIED: web/src/hooks/useRunEvents.ts:20-29]`; `Terminal` set includes `"COMPLETED", "COMPLETED_WITH_TEST_WARNINGS", "FAILED", "CANCELLED"` `[VERIFIED: useRunEvents.ts:31-36]` | Any new server event type not added to `EVENT_NAMES` will be silently dropped by the browser listener (`useRunEvents.ts:98-104`); update the array or reuse `stage_changed`/`log` |
| Run detail page | `StageStepper` + `LogTerminal` currently rendered sequentially `[VERIFIED: web/src/app/runs/[id]/page.tsx:136-138]`; `StageStepper` marks `{ key: "PLANNING", label: "Upgrade Plan", phase: "Phase 2" }` and `{ key: "AWAITING_APPROVAL", label: "Human Approval", phase: "Phase 2" }` `[VERIFIED: web/src/components/StageStepper.tsx:12-15]` | Wrap existing content in "Overview & Logs" tab; add "Audit & Plan" tab; update stepper to treat PLANNING/AWAITING_APPROVAL as active Phase 2 stages, not "upcoming" |
| Docker runtime deps | `RUN --mount=type=cache,target=/root/.cache/uv \ uv sync --frozen --no-install-project --no-dev` and `RUN --mount=type=cache,target=/root/.cache/uv \ uv sync --frozen --no-dev` `[VERIFIED: backend/Dockerfile:13-18]`; `ruff>=0.17.7` is in `[dependency-groups].dev` `[VERIFIED: backend/pyproject.toml:25-30]` | `ruff` is absent from the production api/worker image today; move it to `[project].dependencies`, update lock; `--frozen` means stale `uv.lock` fails image build |
| Existing tests affected | Test builds `build_phase1_graph(...)` and resumes with `interrupt_before=["inventory_audit_node"]` `[VERIFIED: backend/tests/test_state_machine_and_recovery.py:708-738]`; then asserts `assert orphan_audit.status == RunState.COMPLETED` `[VERIFIED: ...:742]` | Replacing the Phase 1 graph breaks this expectation; update the recovery test to Phase 2 semantics (resume from AUDITING reaches `AWAITING_APPROVAL`, not `COMPLETED`) and add parked-run exclusion test |

### Pattern 1: Durable HITL Approval Gate via LangGraph `interrupt()` / `Command(resume=...)`

**What:** Split planning and the approval pause into separate graph nodes. `plan_node` computes/rewrites the plan and transitions `PLANNING → AWAITING_APPROVAL`; `approval_gate_node` begins with `decision = interrupt({...})` and has **no writes or side effects before the interrupt**. On resume, LangGraph re-runs the gate node from its first line and returns the resume value. A conditional edge sends `"replan"` back to `plan_node` and `"approve"` to a terminal park node.

**When to use:** Every Stage 1 run. This is the only durable pause mechanism for PLAN-03; do not add a parallel custom "pause table" state machine around LangGraph.

**Verified runtime behavior (local probe, `langgraph 1.3.3`):**

```text
first invoke out: {'x': 1, '__interrupt__': [Interrupt(value={'question': 'approve?', 'x': 1}, id='...', response_schema=None)]}
snap.next: ('gate',)   snap.interrupts: (Interrupt(value=...),)   snap.values: {'x': 1}
interrupt returned: {'ok': True}
resume out: {'x': 11, 'approved': True, 'decision': {'ok': True}}
snap2.next: ()   values: {'x': 11, 'approved': True, 'decision': {'ok': True}}
```

`[VERIFIED: Temp/opencode/lg_probe.py run with backend venv (Python 3.14.8, langgraph 1.3.3, MemorySaver)]`

**Key rules:**

- Import from `langgraph.types import Command, interrupt`; graph compile uses the existing `AsyncPostgresSaver` (`db/session.py:34-65`).
- Never resume an interrupted thread with `graph.ainvoke(None, config)`; pass `Command(resume=<payload>)`. (Existing `tasks.py:104-105` uses `None` only for pre-interrupt checkpoints created via `interrupt_before`; preserve that branch for legacy recovery, add a `Command` branch for pending interrupts.)
- Gate node idempotence: do not emit events or insert rows before `interrupt()`; after resume, validate the referenced `approval_id`/`revision_id` before returning. If the worker crashes mid-resume, re-running the gate must not duplicate approvals (endpoint owns approval row creation; gate only reads).
- Store pending action in durable `run_commands` so a re-enqueued `execute_run_task(run_id)` after worker restart can reconstruct the `Command(resume=payload)` (see Pattern 5).

### Pattern 2: Git-Tracked, Static-Only Workspace Scan & Tool Isolation

**What:** Build file scope from `git ls-files` (not `rglob`), verify file modes/symlinks, and invoke external analyzers as allowlisted subprocesses with explicit safe flags. Never import or execute repo files.

**Implementation rules:**

1. Run `git -C <repo_dir> -c core.fsmonitor=false ls-files -s -z` (arg list, timeout, controlled env) or `git ls-files -z`; split NUL records; parse mode/object/stage/path. Keep regular tracked files only; **skip mode `120000` symlinks** (or record an unknown finding) and reject any path resolving outside `repo_dir.resolve()`.
2. Apply D-03 skip rules by path segment: `.venv`, `venv`, `env`, `node_modules`, `build`, `dist`, `.tox`, `.pytest_cache`, `site-packages`, plus `.git`. Include test files. Nested manifests are in scope; label relative POSIX paths.
3. Guard sizes/binary: skip files above a configured cap (e.g., 1–2 MiB for source scanning) or containing NUL bytes; record `skipped`/unknown info; cap total file count and per-tool timeout to prevent DoS.
4. Tool invocation (`asyncio.create_subprocess_exec`, no shell, `cwd=repo_dir`, minimal env):
   - Ruff: `ruff check --isolated --no-cache --no-fix --select UP --target-version py{target} --output-format json -- <relative_paths...>`. `--isolated` is required to ignore untrusted repo `pyproject.toml`/ruff config (verified flag exists; `--no-cache`, `--no-fix`, `--output-format json` verified).
   - Vermin: `vermin --no-config-file --no-tips -p 2 -vv -- <relative_paths...>`; set `-p` below the default 12 processes to bound CPU. Parse output and/or inspect `vermin.detect_paths` programmatically (signature verified); never let a repo `vermin.ini` influence execution (`--no-config-file`).
   - Path list chunking: argv length limits on large repos; pass relative paths with `--` terminator; normalize any output filename back to `Path(p).resolve().relative_to(repo_dir.resolve()).as_posix()` and drop/reject paths outside the repo.
5. Python files: read as UTF-8 with `errors="strict"` (fallback `tokenize`/latin-1? prefer record decode error as unknown finding) and `ast.parse`; catch `SyntaxError`, `ValueError`, `MemoryError`; **never `exec`, `eval`, `compile` with execution, `import`, or `runpy`**. `setup.py` is parsed with `ast.parse` and only `ast.literal_eval` on literal nodes; dynamic expressions become unknown findings (D-06).
6. No target code execution at any point; `pip-audit` must not resolve via pip (Pattern 4 / Code Examples).

### Pattern 3: Deterministic Plan Builder, Target Recomputation & Hash Pinning

**What:** A pure function `build_plan(audit_report, target_python, grounding_results, revision_number) -> PlanSnapshot` with stable ordering, deterministic item IDs, server-computed defaults, and a canonical SHA-256 hash.

**Rules:**

- **Ordering:** tiers in fixed order `blockers`, `sdk_migrations`, `safe_upgrades`, `informational`; within tier sort by severity rank (`Blocker > High > Medium > Low`), then package/title, then first `file_path:line`. Findings sorted by `(file_path, line_start, code)`. Citations sorted by source priority then URL/title. This makes JSON snapshots and hashes reproducible.
- **Item identity:** deterministic slug/UUIDv5 from `(kind, package_or_runtime, normalized primary finding fingerprint)` or revision-scoped UUID; never rely on DB insertion order. Approval payload references item IDs from the exact revision.
- **Severity taxonomy (D-11):** `Blocker | High | Medium | Low`. Informational notes are nested inside `item.notes[]` / finding details, not a fifth severity.
- **Tiering and default selection (D-07/D-10/D-18):**

| Tier | Content | Default selection |
|------|---------|-------------------|
| `blockers` | Blocker-severity findings/items, ungrounded breaking SDK/API migrations, blocking unparseable/unknown manifests | OFF; selecting/approving requires explicit acknowledgement for unselected/unselectable blockers (D-14/D-18) |
| `sdk_migrations` | Major-version dependency upgrades + linked breaking SDK/API migrations (`Pydantic v1→v2`, `SQLAlchemy 1.4→2.0`, etc.) | OFF by default (risky / breaking) |
| `safe_upgrades` | Safe mechanical items: safe syntax/stdlib fixes, target-Python runtime migration item, patch/minor dependency upgrades | ON by default (D-10) |
| `informational` | Purely informational audit findings (no toggle) | N/A; rendered inside item/finding details (D-07/D-11) |

- **Target-sensitive recomputation (D-02):** `audit_report` stores raw scan inputs (vermin min versions, source inventory, manifest graph, AST symbols). `build_plan` recomputes target-dependent checks for `target_python` (re-run Ruff `UP` with the new `--target-version` or reuse per-target cached results; apply targeted removal map for target; recalc dependency target-version compatibility). Current/target Python recorded on revision; changing target creates a new revision and resets defaults.
- **Hash (D-13):** Canonicalize semantic content only (exclude volatile DB IDs/timestamps, or include revision_number and target as semantic): `sha256(json.dumps(content, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()`. Approval request must send `plan_revision_id + content_hash`; server recomputes/compares stored hash and current revision; mismatch → 409.
- **Immutability:** never update `plan_revisions.plan_json` or `run_approvals`; new recompute inserts new revision row. `plan_revisions` rows are never deleted while referenced by approvals. Post-approval, API refuses replan/cancel/plan edits (FSM has no `PREPARING_SANDBOX → PLANNING` edge).

### Pattern 4: Hybrid Documentation Grounding, Adapter Gating & PostgreSQL Cache (D-16..D-19, DOCS-01..03)

**What:** Resolve documentation evidence through a fixed priority chain and attach version-pinned citations to plan items; never let external service failures fail the run. Every source is an adapter with a stable `source` enum and cache key.

**Priority chain (exact order from D-16):**

1. **Curated Markdown playbook** — match when `SpecifierSet(playbook.package_spec)` contains the resolved target version (and source version if declared) for the package/runtime. Frontmatter holds: `package`, `ecosystem`, `source_version_range` / `target_version_range`, `breaking_patterns` (AST selectors + rationale), `citations[]` with `url`, `title`, `version`, `accessed_at`.
2. **PyPI JSON + PEP 691 metadata & release notes** for the exact resolved target version.
   - `GET https://pypi.org/pypi/{package}/json` → `info.version`, `info.requires_python`, `info.project_urls`, and per-release rows under `releases[version][]` with `yanked`, `yanked_reason`, `upload_time_iso_8601`, `requires_python`, `digests`. Verified live for `pydantic` (latest 2.14.4) and `openai` (3.71.0) `[VERIFIED: PyPI JSON probe 2026-12-17]`.
   - `GET https://pypi.org/simple/{package}/` with `Accept: application/vnd.pypi.simple.v1+json` → content-type `application/vnd.pypi.simple.v1+json`, `meta.api-version` `1.4`, per-file keys include `filename`, `requires-python`, `upload-time`, `yanked`, `hashes`, `core-metadata`, `data-dist-info-metadata`, `provenance`, `url`, `size` `[VERIFIED: PEP 691 live probe 2026-12-17]`. Use this for exact version→file metadata and yanked/yank-reason checks when JSON API omits file-level detail; fall back to JSON API if 406/404.
   - Release notes are **not** a structured PyPI API field: derive only from `info.project_urls` (e.g. `Changelog`, `Release Notes`, `Changes`) or playbook citation; when absent, record a citation with `kind="metadata"` and do not fabricate notes.
3. **Context7 MCP** — only when `CROWBAR_CONTEXT7_ENABLED`/URL/key configured (env-gated). Endpoint `https://mcp.context7.com/mcp` (streamable HTTP). Verified handshake: `tools/list` returns **`resolve-library-id`** (`query`, `libraryName`) and **`query-docs`** (`libraryId`, `query`; optional `version`, `language`). Live call returned library ID `/pydantic/pydantic` in results `[VERIFIED: Context7 MCP probe 2026-12-17]`. Client pattern: `mcp.client.streamable_http.streamable_http_client(url)` yields a 2-tuple `(read_stream, write_stream)` (probe printed `streams type tuple`, `len 2`), wrap in `from mcp import ClientSession`; `await session.initialize()`; `await session.call_tool("resolve-library-id", {...})`; take `res.content[0].text`, then `await session.call_tool("query-docs", {"libraryId": ..., "query": ..., "version": target_version})`. Set an explicit `httpx` timeout; per D-19 one timeout + at most one retry.
4. **Web search fallback (Tavily)** — `tavily-python` 0.8.5 `TavilyClient(api_key=...).search(query, max_results=N, timeout=...)` is synchronous (`requests`-based), so wrap in `asyncio.to_thread` from the adapter; env-gated key; only run when the higher three sources produced no version-pinned citation for the item. Do not send repository source text in queries — send only package/version/symbol names to limit data exfiltration.

**Adapter/cache contract (recommended design):**

```text
doc_cache
  cache_key TEXT PRIMARY KEY          # "<source>:<ecosystem>:<package>:<version>:<normalized-query-hash>"
  source TEXT NOT NULL                # 'pypi_json' | 'pep691' | 'context7' | 'tavily'
  package TEXT NOT NULL
  version TEXT                        # NULL for package-level metadata
  response_json JSONB NOT NULL
  etag TEXT
  fetched_at TIMESTAMPTZ NOT NULL
  expires_at TIMESTAMPTZ NOT NULL     # TTL per source
```

- On read: if `expires_at > now`, return cached `response_json`. On miss/expiry: call adapter with `httpx.Timeout(...)` / MCP timeout; on success upsert row (replace `response_json`, `etag`, timestamps); on network/4xx/5xx/timeout/parse error return a structured `LookupFailure(reason, timestamp)` rather than raising — a failed lookup produces an ungrounded item (D-18), never a failed run.
- Config additions in `Settings` (`backend/src/crowbar/config.py:21-48`, which uses `SettingsConfigDict(env_file=".env", extra="ignore")` `[VERIFIED: backend/src/crowbar/config.py:24-28]`): optional `context7_enabled: bool = False`, `context7_mcp_url: str`, `context7_api_key: str = ""` (optional Bearer/header if service requires it), `tavily_api_key: str = ""`, `tavily_enabled: bool = False`, plus timeouts/TTLs. Keep all optional with safe defaults so existing required-secret validation (`config.py:49-74`) is unaffected; never log key values.
- **Conflict rule (D-16):** If playbook guidance and live docs disagree on a breaking change or target version, keep the playbook guidance as primary, add both citations, and surface a `discrepancy` note with each source's `accessed_at`/version — do not drop either citation.
- **Ungrounded classification (D-18):**
  - Breaking SDK/API migration item with no citations → `severity = Blocker`, `grounding = {status: "ungrounded", reason, checked_sources, timestamp}`; requires acknowledgement if left unselected.
  - Deterministic syntax/runtime/dependency mechanical item with no citations → keep its computed severity, attach `ungrounded` warning badge, approvable.
  - Externally-caused ungrounded without configured adapters records `reason = "adapter_not_configured"` vs `"no_match"` vs `"lookup_failed: <source>"`.

### Pattern 5: Approval Gate API, Durable Resume Queue, FSM & Orphan Reconciliation (D-12..D-15, PLAN-03/04)

**What:** Two durable tables coordinate the worker graph and the FastAPI approval endpoints; every state transition is validated under `transition_run_state` (`SELECT ... FOR UPDATE` per Phase 1 FSM) and every resume is triggered through a persisted command row so worker restarts are safe.

**Recommended tables/migration (`0002`, `down_revision = "0001_initial_schema"`):**

```text
audit_reports
  id UUID PK, run_id UUID FK runs(id) ON DELETE CASCADE, created_at TIMESTAMPTZ
  base_commit_sha TEXT NOT NULL, report_json JSONB NOT NULL, report_hash TEXT NOT NULL
  (UNIQUE run_id, report_hash)

plan_revisions
  id UUID PK, run_id UUID FK runs(id) ON DELETE CASCADE, revision_number INTEGER NOT NULL
  target_python TEXT NOT NULL, audit_report_id UUID FK audit_reports(id)
  plan_json JSONB NOT NULL        # full tiered snapshot incl. items, findings, citations, defaults
  content_hash TEXT NOT NULL      # SHA-256 over canonical plan_json content
  created_at TIMESTAMPTZ NOT NULL
  (UNIQUE run_id, revision_number)   # append-only; never UPDATE plan_json

run_approvals
  id UUID PK, run_id UUID FK runs(id) ON DELETE CASCADE,
  plan_revision_id UUID FK plan_revisions(id), plan_content_hash TEXT NOT NULL,
  approver TEXT NOT NULL,            # authenticated user identity from Phase 1 auth
  approved_item_ids JSONB NOT NULL,  # string[]; must be non-empty and subset of revision items
  acknowledged_blockers JSONB NOT NULL,  # [{item_id, kind: "unselected_blocker"|"ungrounded_sdk", note}]
  snapshot_json JSONB NOT NULL,      # immutable copy of approved plan revision + selection + target
  created_at TIMESTAMPTZ NOT NULL
  UNIQUE (plan_revision_id)          # one approval per revision

run_commands
  id UUID PK, run_id UUID FK runs(id) ON DELETE CASCADE,
  kind TEXT NOT NULL,                # 'approve' | 'replan'
  payload_json JSONB NOT NULL,       # approval_id, target_python, etc.
  status TEXT NOT NULL DEFAULT 'pending',  # pending | consumed | failed
  created_at TIMESTAMPTZ NOT NULL, consumed_at TIMESTAMPTZ
  INDEX (run_id, status, created_at)
```

**Approval endpoint (`POST /api/v1/runs/{run_id}/approval`, behind existing `get_current_user`):**

1. Request body: `{plan_revision_id, plan_content_hash, selected_item_ids: string[], acknowledged_blocker_ids: string[], target_python}`. Reject non-`AWAITING_APPROVAL` runs with 409; reject missing auth with existing 401 dependency.
2. **Hash pin (D-13):** inside the transaction lock, load the run's current latest `plan_revisions` row and compare `id` + recomputed/stored `content_hash`. Any mismatch → HTTP **409 Conflict** with `{detail: "plan revision changed", current_revision_id, current_content_hash}` and write nothing.
3. **Selection validation (D-14):** `selected_item_ids` must be non-empty (else 422/400), subset of items in that revision, and must not include informational-only entries. Compute blocker gaps: every item whose tier is `blockers` OR whose severity is `Blocker` and not in `selected_item_ids` must appear in `acknowledged_blocker_ids` (also ungrounded breaking SDK items per D-18); missing ack → 422/409 with list of required acknowledgements.
4. Persist `run_approvals` row with immutable `snapshot_json` = `{revision, target_python, selected_item_ids, acknowledged_blockers, approved_at, approver}`.
5. Transition `AWAITING_APPROVAL → PREPARING_SANDBOX` using existing `transition_run_state` (allowed edge, `fsm.py:30-38`) under row lock.
6. Emit scrubbed event via `emit_run_event` with `event_type="stage_changed"` (already in the frontend allowlist), `stage="PREPARING_SANDBOX"`, message like `"Plan approved — run parked awaiting Stage 2"`, payload `{plan_revision_id, approval_id, parked: true}`.
7. Insert `run_commands(kind='approve', payload={approval_id, revision_id})` and enqueue `await execute_run_task.kiq(str(run_id))` after commit (outbox-lite: command row is durable before enqueue; worker is idempotent if enqueued twice).
8. Idempotency: a repeat POST with the same revision/hash after the run left `AWAITING_APPROVAL` returns 409 (already approved/parked) rather than creating a second approval; approval rows are never mutated.

**Re-plan endpoint (`POST /api/v1/runs/{run_id}/replan`, D-15/D-22):**

1. Body `{target_python}` where target must be one of `3.10..3.14` (preset validation; invalid → 422).
2. Under lock verify run is `AWAITING_APPROVAL`. Transition `AWAITING_APPROVAL → PLANNING` (FSM edge verified `fsm.py:30-38`).
3. Insert `run_commands(kind='replan', payload={target_python})`; emit `stage_changed` to `PLANNING`; enqueue `execute_run_task.kiq(run_id)`.
4. Worker detects the pending `replan` command, resumes/continues Stage 1 computation: recomputes target-dependent findings and inserts **revision N+1** with **server defaults** (toggle drafts discarded; target stays the requested preset, D-22), transitions `PLANNING → AWAITING_APPROVAL`, then reaches the approval gate.

**Cancel endpoint (`POST /api/v1/runs/{run_id}/cancel`, D-15):**

- Only from `AWAITING_APPROVAL` (or any non-terminal per existing policy — keep narrow to `AWAITING_APPROVAL` for Phase 2): transition to `CANCELLED` via `transition_run_state`, emit terminal scrubbed event; do not create `run_commands`; leave any checkpoint to be ignored (and ensure orphan reconciliation treats terminal states as terminal).

**Worker resume and command consumption (recommended):**

- Before `graph.ainvoke`, `tasks.run_execution_pipeline` checks `run_commands` for a `pending` row:
  - `approve`: mark consumed; call `graph.ainvoke(Command(resume={"decision": "approve", "approval_id": ...}), config=config)`.
  - `replan`: mark consumed; call `graph.ainvoke(Command(resume={"decision": "replan", "target_python": ...}), config=config)`.
  - If no pending command and `existing_checkpoint` exists, preserve the existing `graph.ainvoke(None, config)` behavior for legacy interrupted checkpoints (`tasks.py:102-106`); if no checkpoint, `ainvoke(initial_state, config)`.
- The graph's conditional edge after the gate routes `"replan"` → `plan_node` (which computes new revision and returns to `approval_gate_node` via another `interrupt(...)`) and `"approve"` → terminal end while the DB run stays parked in `PREPARING_SANDBOX` (Phase 3 resumes from this state; do not call `transition_run_state` after approval in the gate).
- Add a unique/partial index or `SELECT ... FOR UPDATE` guard when consuming a command so two workers cannot consume the same command.

**Orphan reconciliation fix (D-12):**

- Current code excludes only queued and awaiting-approval states from in-flight: `in_flight_states = tuple(state for state in ACTIVE_RUN_STATES if state not in {RunState.QUEUED, RunState.AWAITING_APPROVAL})` `[VERIFIED: backend/src/crowbar/orchestrator/broker.py:52-54]`. Parked `PREPARING_SANDBOX` runs would be seen as orphans on worker startup and requeued/mutated.
- Extend the exclusion with `RunState.PREPARING_SANDBOX` (and confirm `CANCELLED`/terminal aren't active). Rationale: a parked run has no in-flight task; only Phase 3 will consume it. Alternative: a `parked_for_stage2 BOOLEAN` column on `runs` — but that requires adding a column migration and extending `fsm._MUTABLE_RUN_FIELDS` (`fsm.py:61-72`) because `transition_run_state` rejects unknown fields (`fsm.py:101-103`); the state-based exclusion needs no schema change and matches D-12's "exclude/handle parked `PREPARING_SANDBOX` runs".
- Test: create parked run in `PREPARING_SANDBOX` with no Taskiq task, run `reconcile_orphaned_runs`, assert it remains `PREPARING_SANDBOX`, no new events, not enqueued; existing test `test_reconcile_orphaned_runs_requeues_partial_and_resumes_checkpoint` (`backend/tests/test_state_machine_and_recovery.py:607-742`) needs updating since the Phase 1 stub's `COMPLETED` expectation changes.

### Pattern 6: Audit & Plan Tab & Approval UX (D-20..D-22, PLAN-04)

**What:** Keep `/runs/[id]` as the single route. Convert the page body into a tabbed shell; "Overview & Logs" is the existing stepper + terminal; "Audit & Plan" renders the server-computed revision with pure client-side draft/cascade state.

- **Data access:** server components or client `fetch` through existing `bffFetch` (`web/src/lib/api-client.ts:51-53` routes to `/api/proxy/...` which maps to backend `/api/v1/...`, `web/src/app/api/proxy/[...path]/route.ts:41-42`). Mutations automatically include the CSRF header from `api-client.ts:44-49`. Add a backend `GET /api/v1/runs/{run_id}/audit` returning audit report + latest plan revision (items/findings/citations/defaults/hash) + status + existing approval if any; and `GET /api/v1/runs/{run_id}/plan` or fold into the audit response. Do not create a new Next.js route.
- **Tab state:** derive initial tab from `?tab=audit` query (optional) or local state; show an attention badge on "Audit & Plan" when `status === "AWAITING_APPROVAL"` and no approval exists. Poll the audit endpoint (existing page polls run every ~4s until terminal; use React Query with `refetchInterval` while status is `PLANNING`/`AWAITING_APPROVAL`) and/or listen for SSE `stage_changed` events.
- **Rendering structure:** four collapsible tier sections in fixed order (Blockers, Breaking SDK & Dependency Migrations, Safe Syntax & Runtime Upgrades, Informational audit findings). Filter chips by severity and category (dependency, runtime, syntax/stdlib, build hazard, SDK API) plus a search box over package/title/file path. Each expanded item shows: current→target versions, severity badge, finding rows with `relative/path.py:line` (1-based line numbers from AST), version-pinned citations (title + URL + version + year/timestamp + source label + discrepancy badge), ungrounded warning badge/reason, and an independent checkbox toggle. Informational findings are displayed read-only without toggles.
- **Pure selection module (`web/src/lib/plan-selection.ts`):** no React imports so it can be unit-tested with `node --test` directly on Node 24. Functions:
  - `initialSelection(plan)` — server-provided defaults (or recompute from item `default_selected`).
  - `toggleItem(selection, itemId, plan)` — cascade off: turning a dependency/package item OFF deselects linked SDK/API migration items and marks linked call-site findings deferred; re-enabling the parent does NOT silently re-enable overridden children; manually re-enabling a dependent while parent is off sets `override: true` and exposes a visible linkage warning; turning parent back ON clears override or keeps child selection.
  - `visibleItems(plan, {severity, category, query})` — deterministic filter.
  - `approvalPreflight(plan, selection, ackSet)` — returns `{canSubmit, needsAck, missingAckIds, selectedCount}` enforcing ≥1 and blocker acknowledgement.
- **Approval submission:** send `plan_revision_id` + `plan_content_hash` from the loaded revision (never recompute hash in browser). On 409: show a reload/review modal, refetch latest revision, discard local drafts, keep the tab open. On success: swap to read-only approved snapshot view from the approval response or refetched run; disable toggles/replan/cancel. After approval the run is parked (`PREPARING_SANDBOX`) and the UI shows the parked status and "awaiting Stage 2" copy.
- **Re-plan / Cancel controls:** "Request re-plan" opens target Python preset selector (3.10–3.14, defaulting to the current revision's target) with an explanation that toggle changes will be discarded; "Reject / Cancel run" requires confirmation and calls cancel. After approval, both controls are hidden.
- **Stage stepper:** `StageStepper.tsx` currently marks `PLANNING` and `AWAITING_APPROVAL` as upcoming Phase 2 items (`web/src/components/StageStepper.tsx:12-15`); update so `PLANNING` (label "Static Audit & Plan" or "Upgrade Plan") and `AWAITING_APPROVAL` ("Human Approval") are active Phase 2 stages and only `PREPARING_SANDBOX` onwards remain upcoming Phase 3+ (`StageStepper.tsx:15-20`).
- **SSE listener:** `EVENT_NAMES` in `web/src/hooks/useRunEvents.ts:20-29` includes `stage_changed`, `log`, `message`, etc. Reuse those existing event types for audit/plan/parked events (e.g. `stage_changed` payload with `parked: true`), or add explicit names to `EVENT_NAMES` (`useRunEvents.ts:98-104`) if new types are introduced — unknown names are dropped silently.

### Anti-Patterns to Avoid

- **Executing `setup.py` or importing repo modules to read metadata:** even `pip install --dry-run`, `python setup.py --name`, or `importlib.metadata` against repo packages can run arbitrary code. Use `ast.parse` + literal evaluation only; dynamic metadata → unknown finding (D-06).
- **Using `rglob` over the workspace:** ignores `.gitignore` and picks up `.venv`/`node_modules`; use `git ls-files -s -z` plus explicit skip dirs (D-03).
- **Running tooling without isolation flags:** repo `pyproject.toml` ruff config or `vermin.ini` can alter analyzer behavior (`--isolated` / `--no-config-file` required); never enable autofix flags in Stage 1 (`--no-fix`).
- **Letting `pip-audit` resolve dependencies with pip:** would download/install/resolve or run build hooks; pin from static resolution into a synthetic requirement file and pass `--no-deps --disable-pip`.
- **Deterministic plan fields computed in the browser or by an LLM:** toggles/defaults are server-computed and hash-pinned; LLM text is strictly optional decoration (D-09).
- **Mutating run state from inside a node after resuming the gate or using `graph.update_state` to fabricate decisions:** endpoints own transitions/approvals; gate reads and parks only.
- **Putting `interrupt()` after side effects in a node:** the node re-executes from its first line on resume; any pre-interrupt write/event is duplicated.
- **Approving based on the client's version of defaults/hash:** always verify revision/hash server-side under lock; never trust client-computed item sets or hash.
- **Sending repo files or secrets to external doc/search APIs:** only send package/version/symbol metadata; never raw source or env values. Scrub any outgoing or returned text before persistence if it can contain tokens (reuse `SecretScrubber`).
- **Adding new `runs` columns without updating `fsm._MUTABLE_RUN_FIELDS`:** `transition_run_state` raises `ValueError` for unsupported update keys.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Version comparison, specifiers, markers, conflicting requirement detection | String parsing / custom semver | `packaging.version.Version`, `SpecifierSet`, `Requirement`, `Marker` (`26.4`, probe-verified import in backend venv) | PEP 440/508 edge cases (epochs, pre-releases, local versions, `; python_version < "3.11"` marker evaluation) |
| Python syntax/version-rule detection | Regex scanners over source | Ruff `UP` rules (`ruff check --isolated --select UP --target-version py312 --output-format json`) + `vermin` for minimum-version inference | Ruff implements AST-based UP rules with exact file/row/col; vermin handles legacy/Python-2 syntax detection that Python 3 `ast.parse` rejects |
| Python 3.12 stdlib removals/changes | Assumed `vermin` coverage | Targeted `ast` import/attribute checks (`distutils`, `collections` ABC aliases, `pkg_resources`, other 3.12 removals) | Probe showed vermin did not flag `import distutils`, `import pkg_resources`, or `collections.Mapping`; `UP035` caught the collections import but removals need explicit checks (D-05) |
| CVE/advisory lookup | Hand-curated CVE lists or scraping advisory pages | `pip-audit --no-deps --disable-pip --format json -s pypi -r <synthetic pinned reqs>` | Maintained vulnerability sources/service (PyPI advisory / OSV), stable JSON; verified to report vulns and exit 1 |
| PyPI version/yanked metadata | HTML scraping of pypi.org/project pages | PyPI JSON API `https://pypi.org/pypi/{pkg}/json` + PEP 691 Simple API JSON (`Accept: application/vnd.pypi.simple.v1+json`) | Official structured metadata with `requires_python`, yanked flags, upload times, hashes; no HTML fragility |
| Markdown frontmatter parsing | Regex `---` splitting and ad-hoc YAML | `yaml.safe_load` (PyYAML `6.0.5`, probe-verified import) with Pydantic validation | Safe YAML parsing, typed validation errors, supports nested citations/patterns |
| MCP client protocol | Custom JSON-RPC/SSE HTTP client | `mcp` `2.3.0` `streamable_http_client` + `ClientSession` (probe-verified with Context7 endpoint) | Handles session init, SSE framing, tool calls; avoids protocol drift |
| Web search HTTP integration | Hand-rolled Tavily HTTP client/scraping | `tavily-python` `0.8.5` `TavilyClient.search` (probe-verified signature) | Supported SDK, handles auth/payload; wrap sync call in `asyncio.to_thread` |
| Durable human-in-the-loop pause | Custom "approval wait" polling loop or ad-hoc DB flag table | LangGraph `interrupt()` + `Command(resume=...)` with existing `AsyncPostgresSaver` | Durable across worker restarts; already the run execution graph's checkpoint store (probe-verified on `langgraph 1.3.3`) |
| Repo file enumeration | `os.walk`/`Path.rglob` | `git ls-files -s -z` plus explicit filters + symlink/size guards | Respects `.gitignore`, exposes git modes (symlinks) and tracked scope; avoids virtualenv/node_modules noise (D-03) |
| Canonical content hashing | Dict ordering / custom string concat | `json.dumps(..., sort_keys=True, separators=(",", ":"), ensure_ascii=False)` then SHA-256 | Deterministic hash across Python versions and dict insertion orders |
| DB/event scrubbing | New redaction regexes in audit modules | Existing `SecretScrubber` + `emit_run_event` | Already scanned/scrubbed and tested in Phase 1; reuse for all findings/events |

**Key insight:** Stage 1's value is trustworthy, deterministic, version-pinned evidence. Every non-trivial parsing/scanning/metadata problem already has a maintained, lockfile-compatible tool; custom code is warranted only for the narrow Crowbar-specific pieces (manifest grouping/conflicts, D-01 precedence, call-site mapping, plan builder, hash pinning, UI selection).

## Common Pitfalls

### Pitfall 1: Executing untrusted repo code while "parsing" manifests or auditing
**What goes wrong:** Running `python setup.py`, importing repo packages, `pip install`, `pip-audit` with pip resolution/build isolation, or executing repo-defined Ruff/tox configs can run arbitrary legacy code and violates the Phase 2 non-execution boundary (and GEMINI.md "What NOT to Use").
**Why it happens:** Standard tooling defaults resolve/execute; `setup.py` has no declarative format; people assume `pip-audit -r requirements.txt` is static.
**How to avoid:** AST-only parsing for `setup.py` and targeted checks; `pip-audit --no-deps --disable-pip` on statically pinned synthetic requirements; `ruff --isolated`, `vermin --no-config-file`; no imports from repo source; test with a canary repo whose `setup.py`/test raises and writes a marker.
**Warning signs:** `pip install`/`pip-audit` logs mentioning build isolation or downloading project packages; tests that spawn repo Python files; subprocess calls without `--no-deps --disable-pip`.

### Pitfall 2: `vermin` false confidence on Python 3.12 removals
**What goes wrong:** Relying on `vermin` alone misses `import distutils`, `pkg_resources`, and `collections.Mapping`-style removals, producing an incomplete audit for the default 3.12 target.
**Why it happens:** `vermin` detects minimum syntax version and some legacy constructs; removal/deprecation semantics are outside its scope (probe confirmed with `--violations --target=3.12`).
**How to avoid:** Layer D-05's three mechanisms: Ruff `UP` (e.g., `UP035`), vermin, and a targeted AST import/attribute removal table keyed by target version; add tests with a fixture containing all three.
**Warning signs:** Removal map empty for 3.12; findings only from Ruff syntax rules; no AST visitor for `collections`/`distutils`/`pkg_resources`.

### Pitfall 3: LangGraph interrupt node re-executes on resume; side effects double-fire
**What goes wrong:** Writing events or transition rows before `interrupt()` in the gate node, or putting the plan computation and the interrupt in the same node, causes duplicate side effects or recomputation that mints a new revision/hash right before approval validation.
**Why it happens:** LangGraph resumes by re-running the interrupted node from its start; the probe confirmed `Command(resume=...)` re-executes pre-interrupt code and `interrupt()` returns the resume value.
**How to avoid:** Keep `plan_node` and `approval_gate_node` separate; gate has zero DB/queue side effects before `interrupt()`; only validate/read after resume; endpoints own transitions and approval persistence. Use conditional edge from gate to `plan_node` for replan.
**Warning signs:** Revision hash changes after a failed approval attempt; duplicate `stage_changed` events on resume; approval handler inside graph node.

### Pitfall 4: Re-plan fails because worker resumes with `None` or has no way to route to `plan_node`
**What goes wrong:** Existing `tasks.py` resume path calls `graph.ainvoke(None, config)`; with a pending `interrupt()` that is wrong, and replanning from `AWAITING_APPROVAL → PLANNING` needs to continue the graph at `plan_node` instead of re-running `clone_node`/`audit_node`.
**Why it happens:** Phase 1 only had checkpoint resume after an interruption before `inventory_audit_node`; it never resumed an `interrupt()` value.
**How to avoid:** Detect pending `run_commands`; resume with `Command(resume={"decision": "replan", "target_python": ...})` and let the gate's conditional edge route to `plan_node`; ensure `plan_node` increments `revision_number` from DB max, resets defaults, preserves the requested target, and returns to the gate (which interrupts again). Never re-enter `clone_node`/`audit_node` on replan (the audit report is reusable unless target-dependent scan outputs must be recomputed — recompute those inside `plan_node` from stored raw inputs).
**Warning signs:** Replan triggers a clone; new revision missing or same number; worker calls `ainvoke(None)` while gate interrupted.

### Pitfall 5: Stale plan hash / client-side hash drift → spurious or missing 409
**What goes wrong:** Browser computes hash on a subset/reshaped payload, or server recomputes hash over a dict including revision IDs/timestamps; approval always 409s or never detects stale revisions.
**Why it happens:** Canonical JSON rules not shared/defined; DB serialization differences (JSONB ordering, key naming).
**How to avoid:** Compute `content_hash` server-side from the exact stored canonical `plan_json` right before insert and store it in the row; approval compares stored hash + revision id against request and verifies current latest revision id; never recompute from a different shaped client payload. Test that `json.dumps(sort_keys=True, separators=(",", ":"))` round-trip through JSONB preserves the hash.
**Warning signs:** `content_hash` not stored on the revision row; client recomputing via JS stringify; hash mismatch after JSONB round trip.

### Pitfall 6: `PREPARING_SANDBOX` parked runs get requeued/mutated by orphan reconciliation
**What goes wrong:** Worker restart or periodic reconciliation treats parked runs as orphans, re-enqueues them, or transitions them, defeating the durable parked state (D-12).
**Why it happens:** `in_flight_states` in `broker.py:52-54` excludes only `QUEUED` and `AWAITING_APPROVAL`; `PREPARING_SANDBOX` remains in `ACTIVE_RUN_STATES`.
**How to avoid:** Exclude `RunState.PREPARING_SANDBOX` in the comprehension (and ensure cancellation/failed cleanup does not touch parked runs). Add unit test with fake store asserting no events/enqueue on parked run.
**Warning signs:** Parked run status flips to `QUEUED`/`FAILED` after worker restart; reconciliation test fixtures don't include `PREPARING_SANDBOX`.

### Pitfall 7: `ruff` missing from production worker image
**What goes wrong:** Ruff works in local `uv run` (dev group installed) but the Compose worker image uses `uv sync --frozen --no-dev`, so `ruff` is absent and the audit node fails in Docker even though tests pass locally.
**Why it happens:** `ruff>=0.17.7` is in `[dependency-groups].dev` (`backend/pyproject.toml:25-30`); Dockerfile installs with `--no-dev` (`backend/Dockerfile:13-18`).
**How to avoid:** Move `ruff` to `[project].dependencies`, add all new runtime packages there, and refresh `uv.lock` (`uv lock`). Verify with a Docker build when Docker is available, or inspect `uv export --no-dev`/lock members.
**Warning signs:** `uv.lock` unchanged; adding deps via `uv add --dev`; worker logs `FileNotFoundError: ruff`.

### Pitfall 8: Symlink/path escape and huge/binary files in workspace scan
**What goes wrong:** A tracked symlink pointing outside the workspace (or a giant generated file) makes the scanner read host files or hang/OOM.
**Why it happens:** `git ls-files` can include symlinks (mode `120000`) and large files; `Path.read_text` follows symlinks.
**How to avoid:** Parse `git ls-files -s -z` modes, skip symlinks/record finding, verify `resolved.is_relative_to(workspace.resolve())`, enforce max file size, skip binary/NUL content, cap file count and per-tool timeout.
**Warning signs:** Reading via `Path.resolve()` only after read; scanner hangs on lockfiles/bundles; no size cap.

### Pitfall 9: `pip-audit` with unpinned or hashed requirements / VCS entries
**What goes wrong:** `pip-audit -r requirements.txt` tries to resolve unpinned deps (network/pip), errors on VCS/URL/`-e`/`--index-url` lines, warns/fails on hashes or `--disable-pip` semantics; malformed manifests crash the audit.
**Why it happens:** `pip-audit` expects resolvable requirements; D-06 says such entries must become unknown findings, not failures.
**How to avoid:** Build a synthetic temp requirements file containing only statically resolved exact `name==version` pins; skip VCS/URL/editable/private-index lines and record warning/blocker unknown findings with manifest path and line; run `pip-audit --no-deps --disable-pip --format json -s pypi -r /tmp/...`; parse JSON and treat exit code 1 as "vulns found", not crash; catch timeouts/network errors as ungrounded/unknown finding (degrade).
**Warning signs:** Passing user requirements file directly to pip-audit; exceptions killing audit_node on one bad line; missing VCS/private-index finding.

### Pitfall 10: Target-dependent findings not recomputed (or toggles leaked across target/re-plan changes)
**What goes wrong:** Changing target from 3.12 to 3.10/3.14 keeps old syntax/removal findings, or re-plan preserves old toggle drafts contrary to D-15/D-22.
**Why it happens:** Audit findings cached once with a fixed target; UI state kept across revision change.
**How to avoid:** Store target-independent raw scan data on `audit_reports`, compute target-dependent findings in `build_plan` for the revision target (Ruff `UP` with `--target-version py310..py314`, removal map by target, dependency `requires_python` compatibility against target), always generate a new revision on target change/re-plan with server defaults; frontend discards drafts when revision id/hash changes and on 409.
**Warning signs:** `plan_revisions.target_python` same across target changes; findings identical for 3.10 vs 3.14; client selection state keyed only by item title.

### Pitfall 11: Prompt injection / SSRF / secret leakage in external docs and untrusted repo content
**What goes wrong:** Repository README/comments contain instructions aimed at an optional LLM summarizer, or malicious `project_urls`/citations point at private/internal hosts; fetched doc text or errors leak tokens into events.
**Why it happens:** Grounding inputs and fetched pages are untrusted; optional LLM summaries process repo/doc text.
**How to avoid:** Treat repo text/doc content as data only; never let LLM output affect structure/items/severities/citations (D-09); fetch only allowlisted doc hosts/URLs from PyPI metadata with timeout and no internal-address targets; scrub event payloads via `emit_run_event` and `SecretScrubber`; never include API keys in queries or logs.
**Warning signs:** LLM call receiving plan structure and returning JSON used directly; fetching arbitrary `project_urls` without host policy; events carrying raw exception text with URLs/tokens.

### Pitfall 12: Breaking existing Phase 1 recovery test and SSE contract
**What goes wrong:** Replacing `inventory_audit_node` in `graph.py` breaks `test_reconcile_orphaned_runs_requeues_partial_and_resumes_checkpoint` (`backend/tests/test_state_machine_and_recovery.py:607-742`) that expects `COMPLETED` after resuming; new event types are silently ignored by the browser because `EVENT_NAMES` (`web/src/hooks/useRunEvents.ts:20-29`) is a closed list.
**Why it happens:** Phase 1 test exercises `build_phase1_graph` and `interrupt_before=["inventory_audit_node"]`; Phase 2 changes graph shape and gate semantics.
**How to avoid:** Decide explicitly whether to keep `build_phase1_graph` for Phase 1 compatibility tests and add `build_stage1_graph`, or update Phase 1 tests to Phase 2 semantics (`AUDITING` interrupted state resumes to `AWAITING_APPROVAL`); document choice in plan. Reuse existing event names or update `EVENT_NAMES` + tests.
**Warning signs:** Half the test suite fails after graph change; browser shows no progress events despite DB events.

### Pitfall 13: Concurrent approval/re-plan/cancel race or duplicate enqueue
**What goes wrong:** Two browser tabs approve and re-plan simultaneously, or worker and API both mutate run state; approval snapshots duplicate or a replan overwrites an approval.
**Why it happens:** Check-then-act outside a transaction/lock; no uniqueness on `run_approvals.plan_revision_id`; enqueue outside durable commit.
**How to avoid:** Use `transition_run_state`'s row lock (existing `SELECT ... FOR UPDATE`), validate status inside same transaction as insert, unique constraint on approval per revision, `run_commands` pending uniqueness/worker claim with `FOR UPDATE`, 409 on non-`AWAITING_APPROVAL`.
**Warning signs:** Two approval rows for one revision; status check before `with session.begin()`; approval succeeds after cancel.

### Pitfall 14: `target_python`/preset misuse and current-python rollups
**What goes wrong:** Accepting arbitrary target strings (e.g., `"3.12.4"`, `"py312"`), returning non-preset versions, or writing target into mutable `runs` columns outside `_MUTABLE_RUN_FIELDS`.
**Why it happens:** Loose string fields; new run columns.
**How to avoid:** Validate with `Literal["3.10","3.11","3.12","3.13","3.14"]`/enum and `packaging.Version`; default `"3.12"`; store target on `plan_revisions` (and snapshot), not `runs`, unless extending `_MUTABLE_RUN_FIELDS` safely; present all D-01 signals on report with precedence-resolved effective version.
**Warning signs:** DB enum/migration needed for target; target absent from plan revision JSON.

## Code Examples

Verified/runnable patterns from probes and official docs; snippets marked `# Design` are recommended implementation skeletons, with discrete in-repo values quoted verbatim in the Verified Codebase Integration Points table above.

### 1. Git-tracked scope with skip dirs and symlink/size guards (`# Design`; `git ls-files -s -z` verified locally on this repo)

```python
import subprocess
from pathlib import Path

SKIP_DIRS = {".git", ".venv", "venv", "env", "node_modules", "build", "dist", ".tox", ".pytest_cache", "site-packages"}
MAX_BYTES = 2 * 1024 * 1024

def list_tracked_files(repo_dir: Path) -> list[tuple[str, Path]]:
    raw = subprocess.run(
        ["git", "-C", str(repo_dir), "-c", "core.fsmonitor=false", "ls-files", "-s", "-z"],
        check=True, capture_output=True, timeout=60,
    ).stdout
    out: list[tuple[str, Path]] = []
    root = repo_dir.resolve()
    for rec in raw.split(b"\0"):
        if not rec:
            continue
        meta, rel = rec.split(b"\t", 1)
        mode, _sha, _stage = meta.decode().split()
        rel_posix = rel.decode("utf-8", "surrogateescape")
        parts = rel_posix.split("/")
        if mode == "120000":          # tracked symlink: do not follow
            continue
        if any(p in SKIP_DIRS for p in parts[:-1]):
            continue
        full = (root / rel_posix)
        try:
            resolved = full.resolve(strict=True)
        except OSError:
            continue
        if not resolved.is_relative_to(root):
            continue
        if not resolved.is_file() or resolved.stat().st_size > MAX_BYTES:
            continue
        out.append((rel_posix, resolved))
    return out
```

### 2. Static manifest parsers (`# Design`; `tomllib`, `configparser`, `ast`, `packaging` probe-verified in backend env)

```python
import ast, configparser, tomllib
from pathlib import Path
from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet
from packaging.utils import canonicalize_name

def parse_pyproject(path: Path) -> list[Requirement]:
    data = tomllib.loads(path.read_text("utf-8"))
    project = data.get("project", {})
    reqs = [Requirement(r) for r in project.get("dependencies", [])]
    poetry = data.get("tool", {}).get("poetry", {})
    for name, spec in (poetry.get("dependencies") or {}).items():
        if name.lower() == "python":
            continue
        if isinstance(spec, str):
            reqs.append(Requirement(f"{name}{spec}"))
        elif isinstance(spec, dict) and "version" in spec:
            reqs.append(Requirement(f"{name}{spec['version']}"))
    return reqs

def parse_setup_py_static(path: Path) -> dict:
    """AST-only extraction; never exec/import. Dynamic expressions -> unknown finding."""
    tree = ast.parse(path.read_text("utf-8"), filename=str(path))
    found: dict = {"python_requires": None, "install_requires": [], "unknown": []}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "setup":
            for kw in node.keywords:
                if kw.arg == "python_requires" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                    found["python_requires"] = kw.value.value
                elif kw.arg == "install_requires" and isinstance(kw.value, (ast.List, ast.Tuple)):
                    for elt in kw.value.elts:
                        if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                            found["install_requires"].append(elt.value)
                        else:
                            found["unknown"].append(("install_requires", elt.lineno))
                elif kw.arg in {"python_requires", "install_requires"}:
                    found["unknown"].append((kw.arg, kw.value.lineno))
    return found

def parse_requirements(path: Path) -> tuple[list[Requirement], list[dict]]:
    reqs, unknown = [], []
    for lineno, raw in enumerate(path.read_text("utf-8").splitlines(), start=1):
        line = raw.split("#", 1)[0].strip()
        if not line or line.startswith(("--index-url", "--extra-index-url", "--find-links", "-f")):
            if line:
                unknown.append({"path": path.name, "line": lineno, "reason": "private_index_or_find_links", "text": raw.strip()})
            continue
        if line.startswith(("-e ", "-r ", "-c ", "git+", "http://", "https://", "svn+", "hg+", "bzr+")) or " @ " in line:
            unknown.append({"path": path.name, "line": lineno, "reason": "vcs_or_url_or_editable", "text": raw.strip()})
            continue
        try:
            reqs.append(Requirement(line))
        except Exception as exc:
            unknown.append({"path": path.name, "line": lineno, "reason": f"unparsable:{type(exc).__name__}", "text": raw.strip()})
    return reqs, unknown

def parse_setup_cfg(path: Path) -> dict[str, str]:
    cp = configparser.ConfigParser()
    cp.read_string(path.read_text("utf-8"))
    out: dict[str, str] = {}
    if cp.has_option("options", "python_requires"):
        out["python_requires"] = cp.get("options", "python_requires")
    return out
```

Grouping/conflict rule (D-04): normalize with `canonicalize_name`, map `package -> list[ManifestDecl(path, specifier, marker, raw)]`; if combined specifiers for the same target environment have an empty intersection (check via `SpecifierSet` membership over a coarse version probe / pairwise marker eval per Python target), emit explicit `conflict: true` on the single package finding listing every manifest source.

### 3. Runtime signal inference precedence (D-01; `# Design`)

```python
from packaging.specifiers import SpecifierSet
from packaging.version import Version

# Fixed precedence; lower index wins for "effective current version" (first non-empty signal).
PRECEDENCE = ["requires_python", "python_version_file", "dockerfile_from", "ci_config",
              "setup_cfg_python_requires", "setup_py_python_requires",
              "trove_classifiers", "tool_versions", "runtime_txt"]

def resolve_current_python(signals: list[dict]) -> tuple[str | None, list[dict]]:
    # Each signal: {"kind", "path", "raw", "specifier"|"version"}
    ordered = sorted(signals, key=lambda s: PRECEDENCE.index(s["kind"]))
    for sig in ordered:
        if sig.get("version"):
            return sig["version"], signals
        spec = sig.get("specifier")
        if spec:
            ss = SpecifierSet(spec.replace(" ", ""))
            # "current" = minimum supported version implied by lower bound if present
            candidates = sorted({v for v in ss.filter([])} or [], key=Version)  # simplified; parse lower bound instead
            if candidates:
                return str(candidates[0]), signals
    return None, signals
```

Implementation note: rather than `SpecifierSet.filter`, explicitly parse the lowest version satisfying the specifier (iterate preset list `3.6..3.15`, pick lowest `Version(v) in ss`; unbounded `>=3.8` → `"3.8"`; `==3.9.*` → `"3.9"`). For `Dockerfile` parse `FROM python:3.x...` tags (including `-slim`/`-alpine` suffixes); for `.python-version` and `runtime.txt` read the pinned version; for classifiers parse `Programming Language :: Python :: 3.X`; for GitHub Actions parse `python-version:` matrix entries. All signals recorded with `path` and `raw` on the audit report.

### 4. Static syntax/stdlib checks (verified CLI behavior on backend Python 3.14.8)

```bash
# Ruff UP rules as JSON, isolated from any repo config. Exit code 1 means findings exist.
ruff check --isolated --no-cache --no-fix --select UP --target-version py312 --output-format json -- path/to/repo
# Output array items include: code (e.g. "UP035"), filename, location.row, location.column,
# end_location, message, url, name, severity, fix, noqa_row

# Vermin minimum-version inference + legacy syntax; never load repo config.
vermin --no-config-file --no-tips -p 4 -vv path/to/repo
# Observed lines: "!2, 3.10 a.py" (match statement), "print \"hello world\"" -> "2.0, !3" incompatible;
# --violations --target=3.12 shows version violations only and did NOT flag distutils/pkg_resources/collections.Mapping.
```

```python
# Targeted AST removal/changed checks (D-05) — supplement vermin/ruff
import ast
from pathlib import Path

REMOVALS_312 = {
    "distutils": "removed in 3.12 (PEP 632)",
    "pkg_resources": "no longer pre-installed in 3.12 venvs (setuptools)",
    "imp": "removed in 3.12",
    "asynchat": "removed in 3.12",
    "asyncore": "removed in 3.12",
    "smtpd": "removed in 3.12",
}
COLLECTIONS_ABC_ALIASES = {"Mapping", "MutableMapping", "Sequence", "MutableSequence", "Set", "MutableSet", "Iterable", "Iterator", "Callable", "Hashable", "Sized", "Container", "Collection", "Generator", "Awaitable", "Coroutine", "AsyncIterable", "AsyncIterator", "AsyncGenerator", "Reversible"}

def check_removals(tree: ast.AST, target: str) -> list[dict]:
    findings = []
    if target == "3.12":
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root = alias.name.split(".")[0]
                    if root in REMOVALS_312:
                        findings.append({"code": "CB-REMOVAL-312", "line": node.lineno, "message": REMOVALS_312[root], "symbol": alias.name})
            elif isinstance(node, ast.ImportFrom) and node.module:
                root = node.module.split(".")[0]
                if root in REMOVALS_312:
                    findings.append({"code": "CB-REMOVAL-312", "line": node.lineno, "message": REMOVALS_312[root], "symbol": node.module})
                if node.module == "collections":
                    for alias in node.names:
                        if alias.name in COLLECTIONS_ABC_ALIASES:
                            findings.append({"code": "CB-COLLECTIONS-ABC", "line": node.lineno, "message": "collections ABC alias moved to collections.abc", "symbol": f"collections.{alias.name}"})
            elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "collections":
                if node.attr in COLLECTIONS_ABC_ALIASES:
                    findings.append({"code": "CB-COLLECTIONS-ATTR", "line": node.lineno, "message": "collections ABC attribute moved to collections.abc", "symbol": f"collections.{node.attr}"})
    return findings
```

### 5. AST call-site mapping to exact `file:line` (AUDIT-04; `# Design`)

```python
import ast

# Playbook "breaking_patterns" are data, e.g.:
#   {"package": "pydantic", "kind": "import", "symbol": "pydantic.BaseModel", "target": "pydantic>=2"}
#   {"package": "sqlalchemy", "kind": "call", "symbol": "session.query", "target": "sqlalchemy>=2"}
def map_callsites(path: str, source: str, patterns: list[dict]) -> list[dict]:
    tree = ast.parse(source, filename=path)
    aliases: dict[str, str] = {}   # local import name -> fully qualified
    hits: list[dict] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                aliases[a.asname or a.name.split(".")[0]] = a.asname or a.name
        elif isinstance(node, ast.ImportFrom) and node.module:
            for a in node.names:
                if a.name != "*":
                    aliases[a.asname or a.name] = f"{node.module}.{a.name}"
    def qual(node: ast.AST) -> str | None:
        if isinstance(node, ast.Name):
            return aliases.get(node.id, node.id)
        if isinstance(node, ast.Attribute):
            base = qual(node.value)
            return f"{base}.{node.attr}" if base else None
        return None
    for node in ast.walk(tree):
        q = qual(node.func if isinstance(node, ast.Call) else node)
        if not q:
            continue
        for pat in patterns:
            if q == pat["symbol"] or q.endswith("." + pat["symbol"]) or q.startswith(pat["symbol"] + "."):
                hits.append({"file": path, "line": node.lineno, "col": node.col_offset,
                             "end_line": getattr(node, "end_lineno", node.lineno),
                             "symbol": q, "pattern": pat["symbol"], "package": pat.get("package")})
    return hits
```

Use `ast.ImportFrom.level > 0` relative imports as repo-local (ignore for third-party mapping) and keep a module→qualified-name fallback for decorators/subscripts. `libcst`/`ast-grep-py` are optional accelerators if performance or precision requires; the playbook format should not depend on which engine runs (store symbol patterns, not engine-specific queries).

### 6. Static `pip-audit` (verified against `requests==2.19.0`)

```bash
# Synthetic file contains only statically resolved exact pins, one per line.
pip-audit --no-deps --disable-pip --format json -s pypi -r /tmp/crowbar_pins.txt
# Probe output shape: {"dependencies":[{"name":"requests","version":"2.19.0","vulns":[{"id":"PYSEC-...","fix_versions":[...]}]}],"fixes":[]}
# Exit code 1 when vulnerabilities exist; parse stdout JSON and treat rc 1 as findings, not failure.
```

### 7. PyPI JSON + PEP 691 metadata (`# Design`; endpoints probed live 2026-12-17)

```python
import httpx

async def fetch_pypi_json(client: httpx.AsyncClient, package: str) -> dict:
    r = await client.get(f"https://pypi.org/pypi/{package}/json", timeout=10.0)
    r.raise_for_status()
    return r.json()   # info.version / info.requires_python / info.project_urls / releases[ver][*]

async def fetch_simple_json(client: httpx.AsyncClient, package: str) -> dict:
    r = await client.get(
        f"https://pypi.org/simple/{package}/",
        headers={"Accept": "application/vnd.pypi.simple.v1+json"},
        timeout=10.0,
    )
    r.raise_for_status()
    return r.json()   # meta.api-version=1.4; files[]: filename, requires-python, upload-time, yanked, hashes
```

### 8. Playbook loader with YAML frontmatter (D-17; `yaml.safe_load` probe-verified)

```python
from pathlib import Path
import yaml
from packaging.specifiers import SpecifierSet
from packaging.version import Version

def load_playbooks(directory: Path) -> list[dict]:
    playbooks = []
    for path in sorted(directory.glob("*.md")):
        text = path.read_text("utf-8")
        if not text.startswith("---\n"):
            continue
        _empty, front, body = text.split("---\n", 2)
        meta = yaml.safe_load(front) or {}
        meta["body"] = body.strip()
        meta["source_path"] = path.name
        playbooks.append(meta)
    return playbooks

def matching_playbooks(playbooks: list[dict], package: str, version: str) -> list[dict]:
    v = Version(version)
    out = []
    for pb in playbooks:
        if pb.get("package", "").lower() != package.lower():
            continue
        spec = pb.get("version_spec") or pb.get("target_version_range")
        if spec and v not in SpecifierSet(spec):
            continue
        out.append(pb)
    return out
```

Each of the seven v1 files (`pydantic-v1-to-v2.md`, `sqlalchemy-1.4-to-2.0.md`, `django-2-3-to-4-5.md`, `fastapi.md`, `openai-sdk-v0-to-v1.md`, `boto3-botocore.md`, `python-3.7-3.8-to-3.12.md`) has frontmatter fields `package`, `source_version_range`, `target_version_range` (exact key names are an implementation choice; keep one and validate with Pydantic), `breaking_patterns`, and `citations` (`url`, `title`, `version`, `accessed_at`). Adding a file is the only step needed to extend coverage.

### 9. LangGraph durable gate (verified pattern on `langgraph 1.3.3`)

```python
from typing import Any, TypedDict
from langgraph.graph import StateGraph, END
from langgraph.types import Command, interrupt

class Stage1State(TypedDict, total=False):
    run_id: str
    target_python: str
    plan_revision_id: str
    plan_content_hash: str
    decision: dict[str, Any]

async def plan_node(state: Stage1State) -> dict[str, Any]:
    # deterministic revision insert; transition PLANNING -> AWAITING_APPROVAL
    rev = await compute_or_replan(state)
    return {"plan_revision_id": rev.id, "plan_content_hash": rev.content_hash, "target_python": rev.target_python}

async def approval_gate_node(state: Stage1State) -> dict[str, Any]:
    # NO side effects before interrupt(); node re-executes from top on resume.
    decision = interrupt({
        "plan_revision_id": state["plan_revision_id"],
        "plan_content_hash": state["plan_content_hash"],
        "target_python": state["target_python"],
    })
    return {"decision": decision}

# ... build graph: clone/audit/plan -> approval_gate_node
# gate conditional edge: lambda s: "replan" if s["decision"].get("decision") == "replan" else "park"
#   "replan" -> "plan_node" ; "park" -> END
# resume from worker after command row:
#   await graph.ainvoke(Command(resume={"decision": "replan", "target_python": "3.11"}), config=config)
#   await graph.ainvoke(Command(resume={"decision": "approve", "approval_id": str(aid)}), config=config)
```

### 10. Canonical plan hash and approval endpoint skeleton (`# Design`)

```python
import hashlib, json
def canonical_plan_hash(plan_json: dict) -> str:
    payload = json.dumps(plan_json, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()

# FastAPI route under the existing runs router
@router.post("/{run_id}/approval")
async def approve_run(run_id: uuid.UUID, body: ApprovalRequest, user: AuthenticatedUser = Depends(get_current_user), session=Depends(get_db)):
    async with session.begin():
        run = await session.scalar(select(Run).where(Run.id == run_id).with_for_update())
        if run is None: raise HTTPException(404, "Run not found")
        if run.status != RunState.AWAITING_APPROVAL: raise HTTPException(409, "Run is not awaiting approval")
        latest = await latest_plan_revision(session, run_id)
        if latest is None or latest.id != body.plan_revision_id or latest.content_hash != body.plan_content_hash:
            raise HTTPException(409, {"detail": "Plan revision changed; reload and review", "current_revision_id": str(latest.id) if latest else None, "current_content_hash": latest.content_hash if latest else None})
        validate_selection_or_422(latest, body)   # >=1 selected, blocker ack coverage
        approval = insert_immutable_approval(session, run, latest, body, user)
        await transition_run_state(session, run, RunState.PREPARING_SANDBOX)  # locked run row
        await emit_run_event(session, valkey, scrubber, run.id, event_type="stage_changed", stage="PREPARING_SANDBOX", level="info", message="Plan approved — run parked awaiting Stage 2", payload={"plan_revision_id": str(latest.id), "approval_id": str(approval.id), "parked": True})
        insert_run_command(session, run.id, "approve", {"approval_id": str(approval.id), "plan_revision_id": str(latest.id)})
    await execute_run_task.kiq(str(run.id))
    return ApprovalResponse(approval_id=approval.id, run_status=RunState.PREPARING_SANDBOX)
```

(`transition_run_state` call must use the Phase 1 helper's actual parameter signature; inspect `fsm.py:92-126` before coding. Note the existing `_MUTABLE_RUN_FIELDS` allowlist; no new run columns are needed by this design.)

### 11. Context7 MCP client (probe-verified against `mcp 2.3.0`)

```python
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

async def context7_lookup(query: str, library_name: str, version: str | None = None) -> str:
    async with streamable_http_client("https://mcp.context7.com/mcp") as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            res = await session.call_tool("resolve-library-id", {"query": query, "libraryName": library_name})
            lib_text = res.content[0].text if res.content else ""
            # parse the first "/org/pkg" library ID from lib_text, then:
            args = {"libraryId": chosen_id, "query": query}
            if version:
                args["version"] = version
            docs = await session.call_tool("query-docs", args)
            return docs.content[0].text if docs.content else ""
```

Wrap the entire call in `asyncio.wait_for(..., timeout=cfg.context7_timeout_s)`; on timeout/exception return `LookupFailure("context7", reason, now)`; respect env gating and cache by `(library_id, version, normalized_query)`.

### 12. Tavily fallback via thread (probe-verified signature)

```python
import asyncio
from tavily import TavilyClient

async def tavily_search(query: str, api_key: str, max_results: int = 5) -> dict:
    client = TavilyClient(api_key=api_key, timeout=15)
    return await asyncio.to_thread(client.search, query, max_results=max_results, search_depth="basic")
```

### 13. Frontend pure selection logic (`# Design`; test with `node --test`)

```ts
export type SelectionState = { selected: Set<string>; overrides: Set<string> };

export function toggleItem(state: SelectionState, itemId: string, plan: PlanSnapshot): SelectionState {
  const next = { selected: new Set(state.selected), overrides: new Set(state.overrides) };
  const item = plan.items.find((i) => i.id === itemId);
  if (!item) return state;
  if (next.selected.has(itemId)) {
    next.selected.delete(itemId);
    for (const dep of plan.items.filter((i) => item.linkedItemIds?.includes(i.id))) {
      if (next.selected.has(dep.id)) { next.selected.delete(dep.id); }
      next.overrides.delete(dep.id);
    }
  } else {
    next.selected.add(itemId);
    const parentOff = plan.items.some((p) => p.linkedItemIds?.includes(itemId) && !next.selected.has(p.id));
    if (parentOff) next.overrides.add(itemId);
  }
  return next;
}
```

Also export `approvalPreflight(plan, selection, ackIds)` returning `canSubmit = selected.size >= 1 && missingAckIds.length === 0`, where `missingAckIds = plan.items.filter(i => i.severity === "Blocker" && !selection.selected.has(i.id) && !ackIds.has(i.id)).map(i => i.id)` plus ungrounded breaking SDK items (server enforces the same rule).

### 14. Canary non-execution fixture (`# Design`)

```python
# A test repo fixture contains:
#   setup.py: top-level `raise SystemExit("executed")` plus a dynamic `install_requires=get_reqs()`
#   README.md / docstrings: an embedded fake prompt-injection string telling an LLM to approve everything
#   tests/test_boom.py: `open("pwned.marker","w")` at import
# Assertions: audit completes; `pwned.marker` absent; no temp/workspace writes outside DB;
# dynamic setup.py metadata recorded as an explicit unknown finding with line; no external call receives repo text.
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Execute `setup.py` / `pip install -e .` to inspect legacy metadata | AST static extraction (`ast.parse` + literal eval) and explicit unknown findings | Project constraint (GEMINI.md; D-06) | 100% non-executing audit; unsafe repos can be inspected |
| Regex-only syntax upgrades | AST-based linters (Ruff `UP`, vermin) + targeted AST removal checks | Phase 2 decision D-05; verified Ruff/vermin behavior | Accurate `file:line` findings; catches 3.12 removals vermin misses |
| LLM-memory migration guidance | Hybrid version-pinned grounding: curated playbooks → PyPI metadata → Context7 MCP → web search, with cached adapters | Project requirement (GEMINI.md:135; D-16..D-19) | Verifiable citations; works offline; LLM optional only |
| Git tree walk via filesystem | `git ls-files -s -z` + explicit skip dirs + symlink/size guards | D-03; probe-verified git output | Respects `.gitignore`, no virtualenv/node_modules noise |
| Polling/manual approval handshake | LangGraph `interrupt()` + `Command(resume=...)` durable checkpoint pause + hash-pinned approval snapshot | D-12..D-15; verified on LangGraph 1.3.3 | Survives worker restarts; immutable approvals; parked `PREPARING_SANDBOX` |
| `pip-audit -r requirements.txt` resolving live | `pip-audit --no-deps --disable-pip --format json` on statically pinned synthetic requirements | Verified probe 2026-12-17 | Static CVE lookup without pip resolution/execution |

**Deprecated/outdated:**
- `sse-starlette` — explicitly forbidden (GEMINI.md:138); use FastAPI native SSE.
- `python-frontmatter` — unnecessary extra dependency; use PyYAML `safe_load` on `---` delimited frontmatter.
- `basedpyright` — belongs to post-migration verification (Phase 5), not Stage 1 static audit.
- Direct `pip_audit._service` APIs — private/undocumented; prefer CLI JSON.
- Raw Docker socket mounts — forbidden (GEMINI.md:133); Phase 3 uses isolated sandboxes; Phase 2 does not use Docker.

## Assumptions Log

> Claims tagged `[ASSUMED]` or design assumptions not directly verified in this session. The planner/discuss-phase should confirm where risk is material.

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | `gsd_run` seam verdicts unavailable (no `gsd-tools.cjs`); package legitimacy relies on direct PyPI/PyPIStats probes and must be gated by a `checkpoint:human-verify` before dependency installation | Package Legitimacy Audit | Planner skips human-verify for new packages |
| A2 | `tavily-python` live `search()` behavior was not exercised (no API key); signature/import on Python 3.14 verified; `pypistats` returned no download figures for it and `ast-grep-py` | Standard Stack / Package Audit | Adapter error mapping may need adjustment; low popularity being vetted by checkpoint |
| A3 | Context7 requires no API key for the public endpoint in this environment; production may require a key/header; `streamable_http_client` returned a plain 2-tuple in probe and may be an async context manager in docs use — probe used direct `as (read, write)` successfully | Pattern 4 / Code Examples | Auth header config or client API adjustment |
| A4 | PyPI release "notes" are not exposed by the JSON API; only `project_urls`/playbook citations can ground them | Pattern 4 / DOCS-01 | Over-promising release-note grounding in plan; should cite changelog URL/metadata only |
| A5 | PyPI Simple API (PEP 691) and JSON API remain unauthenticated and the `v1+json` content type stays supported; probe used `api-version 1.4` | Pattern 4 | Adapter content negotiation needs fallback |
| A6 | Python 3.12 removal list in Code Example 4 covers the main D-05 cases (`distutils`, `collections` ABC, `pkg_resources`) and the observed extra removals; exact full 3.12+3.13/3.14 removal matrix is largest-effort implementation content | Pattern 2 / Code Examples | Missed removal entries; plan should allocate tasks to codify full removal table from official docs |
| A7 | LangGraph installed is `1.3.3` and checkpoint-postgres `3.3.0` (STACK.md lists 1.3.2/3.2.1); behavior verified on installed versions; `Command(resume=...)` and `Interrupt` API assumed stable within 1.3.x | Standard Stack / Pattern 1 | Pin/lock informs docs vs installed version drift |
| A8 | Existing Phase 1 tests run without live Postgres/Valkey via fakes; new migration and real `AsyncPostgresSaver` interrupt persistence were not exercised against live Postgres in this session (Docker daemon unavailable) | Validation Architecture / Environment Availability | Integration-only bugs; add Compose-level UAT/human verification step in plan |
| A9 | No separate `the agent's Discretion` section exists in `02-CONTEXT.md`; implementation details inside D-01..D-22 are implicitly left to the planner | User Constraints | Planner may not know it can choose implementation mechanics; research recommends defaults |
| A10 | `backend/Dockerfile` installs dependencies with `uv sync --frozen --no-dev` (verified lines 13-18); adding/moving deps requires a `uv lock` refresh and Docker rebuild, not exercised here because Docker daemon is down | Pitfall 7 / Environment Availability | Compose build fails at `--frozen` or at runtime if ruff stays dev-only |
| A11 | Existing Phase 1 recovery test `test_reconcile_orphaned_runs_requeues_partial_and_resumes_checkpoint` assumes Phase 1 stub reaches `COMPLETED`; plan must update it and decide whether `build_phase1_graph` is retained | Pattern 5 / Pitfall 12 | Test suite regression or accidental removal of Phase 1 recovery coverage |
| A12 | Frontend tests via `node --test tests/*.test.ts` run with Node 24.12.0 native TS support (existing `bff.test.ts` passes 8/8); new `plan-selection.ts` unit tests can use same runner, but React component rendering tests are not set up | Validation Architecture | Component-level behavior only verified through build/typecheck + UAT unless a test runner is added |
| A13 | Optional LLM summarizer is out of scope for required Phase 2 behavior; no LLM client/dependency is assumed and D-09 requires zero-key operation | Pattern 4 / Standard Stack | Planner might add LLM dependency/latency; should treat as optional/no-op extension |
| A14 | PyPI metadata/Context7 cache TTL values, retry counts, and size/timeout caps are implementation choices; proposed defaults are not validated against production load | Pattern 4 | Cache staleness or DoS thresholds need tuning; keep configurable |

## Open Questions (RESOLVED)

1. **Retain or replace `build_phase1_graph`?**
   - What we know: `graph.py` labels `inventory_audit_node` as a Phase 1 stub to be replaced (`backend/src/crowbar/orchestrator/graph.py:158-163`), and `tasks.py` hardcodes `build_phase1_graph` (`tasks.py:19`, `tasks.py:85`). The Phase 1 recovery test builds the Phase 1 graph and asserts `COMPLETED` (`backend/tests/test_state_machine_and_recovery.py:607-742`).
   - What's unclear: whether the planner wants to keep `build_phase1_graph` for backward-compatible node/helper tests or fully replace the graph shape.
   - Recommendation: Rename/replace to a single Stage 1 graph builder (`build_stage1_graph`, or keep the name `build_phase1_graph` to avoid churn) and update the recovery test to assert resume to `AWAITING_APPROVAL`; don't keep two graph definitions long-term.
   - RESOLVED: Keep `build_phase1_graph` name to avoid churn; `02-09` replaces its node set with Stage 1 nodes (audit/plan/approval gate) while preserving the builder name and helper surface for Phase 1 recovery tests.

2. **`phase_scope` value for Phase 2 runs.**
   - What we know: Phase 1 run creation sets `phase_scope="foundation"` (`backend/src/crowbar/api/repos.py:343-345`, as recorded during exploration).
   - What's unclear: whether existing runs/rows should keep `"foundation"` and be audited by Stage 1, or a new scope string ("audit" / "stage1") is introduced. `RunSummaryResponse` exposes `phase_scope: str` (`api/repos.py:71` in the earlier read).
   - Recommendation: Keep `"foundation"` for compatibility unless the roadmap defines scope names; derive Stage 1 behavior from `RunState`/graph, not `phase_scope`.
   - RESOLVED: Keep `"foundation"` for existing runs; Stage 1 behavior is derived from `RunState`/graph per D-12/D-15, not from `phase_scope` (02-04/02-09).

3. **Target Python below the inferred current version.**
   - What we know: D-02 allows presets 3.10–3.14 with default 3.12; D-01 resolves a `current_python`.
   - What's unclear: whether selecting a target lower than `current_python` should be blocked or merely warned (target-dependent checks are defined for upgrade direction).
   - Recommendation: Allow all presets (contract says presets 3.10–3.14) but surface a clear "target lower than inferred current" warning in plan metadata and UI; server still deterministically computes for the chosen target.
   - RESOLVED: All presets 3.10–3.14 are allowed; `runtime_infer.validate_target_python` accepts them, and `build_plan`/`recompute_target_findings` compute deterministically for the chosen target with a warning metadata note when target < current (D-02, D-22).

4. **Playbook frontmatter/pattern schema exact shape.**
   - What we know: D-17 requires structured Markdown with frontmatter (package, version range, breaking patterns, citations) and an expandable loader. D-05/D-16/D-17 lock behavior, not field names.
   - What's unclear: final field names (`version_spec` vs `target_version_range`), AST selector vocabulary, and how much prose body is shown vs structured patterns.
   - Recommendation: Define a small Pydantic model in `audit/contracts.py`, validate all seven bundled files at load/test time, and keep selectors declarative (import/call/decorator/attribute symbol patterns) so switching AST vs libcst/ast-grep doesn't change data.
   - RESOLVED: Pydantic `PlaybookSpec` model in `audit/contracts.py` with fields `package`, `version_spec`, `breaking_patterns`, `citations`; `playbooks/loader.py` validates all seven bundled Markdown files at load (02-03); selectors are declarative import/call/decorator/attribute patterns.

5. **Live Postgres migration + checkpoint verification in Phase 2.**
   - What we know: Docker daemon is not running in this research environment; backend tests pass (66 passed, 1 skipped) with fakes/MemorySaver; `alembic/env.py` excludes LangGraph tables (`alembic/env.py:24-42`).
   - What's unclear: whether the execution environment will have Postgres for running `alembic upgrade head` and exercising a real `AsyncPostgresSaver` resume.
   - Recommendation: Keep unit tests fake-based (fast, no services) and add an optional integration test/Compose UAT step + `checkpoint:human-verify` in the plan for the migration and real interrupt round-trip.
   - RESOLVED: Unit tests are fake-based/MemorySaver (02-04/02-09); `02-04` Task 1 includes `alembic heads` verification; a Compose-level integration/human checkpoint for live Postgres `AsyncPostgresSaver` resume is deferred to Phase 3 (Docker-dependent).

6. **Context7 auth and Tavily key in deployment.**
   - What we know: Context7 public MCP endpoint worked without a key in probe; Tavily was not called without a key; D-19 requires env-gated optional adapters.
   - What's unclear: whether production Compose will supply Context7/Tavily credentials; whether Context7 needs a Bearer header/tool args key.
   - Recommendation: Treat both as optional; default disabled; add env vars to `.env.example` and `compose.yaml` pass-through with empty defaults; ensure the audit completes with both disabled (tested).
   - RESOLVED: Both adapters default disabled with env-gated flags (`context7_enabled`, `tavily_enabled`) and empty-default env vars in `.env.example`/`compose.yaml` (02-01/02-07); audit completes with both disabled via playbook→PyPI fallback.

7. **Release-notes grounding depth (DOCS-01).**
   - What we know: PyPI JSON has no free-text release notes; only `project_urls` and metadata.
   - What's unclear: whether Phase 2 should fetch a changelog URL from `project_urls` (extra SSRF surface) or only cite it as metadata.
   - Recommendation: For v1, attach the changelog URL as a version-pinned metadata citation without fetching arbitrary pages; rely on curated playbooks + Context7 for prose guidance.
   - RESOLVED: Attach `project_urls` changelog/documentation URLs as version-pinned metadata citations only (never fetch arbitrary pages; SSRF blocked by http(s)-only URL validation); prose guidance comes from curated playbooks + Context7 (02-07 Task 1).

8. **Optional LLM summary seam.**
   - What we know: D-09 permits optional plain-language summaries only, and Stage 1 must work with no LLM key.
   - What's unclear: whether Phase 2 should even include the optional hook or leave it out.
   - Recommendation: Leave the LLM summarizer out of Phase 2 implementation unless trivial to add behind a pure post-processing hook that cannot mutate plan structure; prioritize the deterministic pipeline and UI.
   - RESOLVED: LLM summarizer left out of Phase 2; no LLM client/dependency assumed, zero-key operation enforced (D-09); optional summary hook deferred to a later phase (02-08 Task 3 notes `summary` is caller-supplied only, never generated).

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python | Backend runtime / tools | ✓ | 3.14.8 (backend venv via `uv run`) | — (`pyproject.toml` requires `>=3.14,<3.15`) |
| uv | Backend dependency manager | ✓ | 0.10.2 | — |
| Node.js | Next.js / node --test | ✓ | v24.12.0 | — |
| npm | Web scripts | ✓ | 11.6.2 | — |
| git | `git ls-files` scope + workspace | ✓ | 2.50.1 | — |
| PyPI JSON API / PEP 691 Simple API | Metadata adapter (DOCS-01/AUDIT-03) | ✓ (live probe) | API version 1.4 | Cached DB only; ungrounded fallback (D-19) |
| Context7 MCP endpoint | Docs adapter (DOCS-03) | ✓ (live probe, unauthenticated) | Server info v4.9.13 | Skip adapter; ungrounded fallback |
| Tavily API key | Web search fallback | ✗ (no key; import verified) | — | Adapter disabled; ungrounded fallback (D-19) |
| LLM API key | Optional summaries only | ✗ | — | Not required (D-09) |
| Docker daemon | Build image / live Postgres/Valkey | ✗ (not running) | — | Phase 2 does not require Docker; unit tests use fakes; verify image build/migration in human checkpoint when Docker available |
| PostgreSQL | Migrations + integration | not probed (Docker down) | — | Fake session/store unit tests; Compose UAT for integration |
| Valkey | Pub/Sub events | not probed | — | Tests pass `valkey=None` (`emit_run_event` handles optional valkey as in Phase 1 tests) |
| `gsd_run` / `gsd-tools.cjs` | GSD seam (planning process only) | ✗ (not on PATH / no local checkout) | — | Direct probes performed; no runtime dependency |

**Missing dependencies with no fallback:**
- None blocking implementation/unit validation. Docker/Postgres live verification is blocking only for end-to-end UAT and should be scheduled as a checkpoint when the Compose environment is available.

**Missing dependencies with fallback:**
- Tavily/LLM keys → env-gated adapters skipped, ungrounded path handles items; Docker/Postgres/Valkey → in-memory/fake test doubles already used by Phase 1 tests.

## Validation Architecture

> `workflow.nyquist_validation` is `true` in `.planning/config.json:27`; section included (`ui_phase: true`, `human_verify_mode: "end-of-phase"`).

### Test Framework

| Property | Value |
|----------|-------|
| Framework | Backend: pytest `9.2.0` + pytest-asyncio (`asyncio_mode = "auto"`, `backend/pyproject.toml:39-42`); Frontend: Node test runner (`node --test tests/bff.test.ts`, Node 24.12.0, `web/package.json:10`) |
| Config file | `backend/pyproject.toml` (pytest `[tool.pytest.ini_options]`, lines 39-42); web has no separate test config |
| Quick run command | Backend: `uv run --directory backend pytest -q <new_test_file> -x`; Frontend: `npm --prefix web test` |
| Full suite command | `uv run --directory backend pytest -q` (baseline 66 passed, 1 skipped in ~3.5s) + `npm --prefix web run lint && npm --prefix web run test && cd web && npx tsc --noEmit && npm run build` (build if feasible in plan; note Next build may be slower) |

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| AUDIT-01 | Parse `requirements*.txt`, `pyproject.toml` (PEP 621 + poetry), `poetry.lock`, `setup.py` (AST literal only), `setup.cfg`; group packages across manifests; conflicting specs flagged; dynamic/VCS/malformed → explicit unknown finding, no execution | unit | `uv run --directory backend pytest -q tests/test_audit_manifests.py -x` | ❌ Wave 0 |
| AUDIT-02 | D-01 signal detection & precedence (all signal kinds + `path` attached); target presets validated; syntax/stdlib findings via Ruff `UP`, vermin, targeted AST removal checks; target change recomputes findings | unit (+ optional subprocess integration with installed ruff/vermin on fixture) | `uv run --directory backend pytest -q tests/test_runtime_inference.py tests/test_syntax_and_stdlib.py -x` | ❌ Wave 0 |
| AUDIT-03 | Outdated / yanked / `requires_python` mismatch from metadata fixtures; static `pip-audit` JSON parsing on pinned synthetic file (subprocess mocked; one optional live/network-marked test); PEP 517 / C-extension build-hazard heuristics (e.g., setup.py use, ext_modules, pyproject `build-backend`, sdist-only/no wheel info); unknown findings for unparseable | unit | `uv run --directory backend pytest -q tests/test_dependency_audit.py -x` | ❌ Wave 0 |
| AUDIT-04 | Import alias + attribute + call + decorator resolution to exact `file` and 1-based `line` per playbook patterns; unparseable file recorded as unknown finding and scan continues; parse failure doesn't abort audit | unit | `uv run --directory backend pytest -q tests/test_callsites.py -x` | ❌ Wave 0 |
| DOCS-01 | PyPI JSON + PEP 691 parsing with `httpx.MockTransport` (fields: yanked, requires_python, release upload times, project_urls); timeout/error → `LookupFailure`; cache hit/miss/expiry behavior via fake cache/store | unit | `uv run --directory backend pytest -q tests/test_docs_adapters.py -x` | ❌ Wave 0 |
| DOCS-02 | All seven playbooks load and validate; specifier-range matching selects correct playbook for target version; expandable directory picks up a new file without code change; malformed frontmatter fails clearly in tests | unit | `uv run --directory backend pytest -q tests/test_playbooks.py -x` | ❌ Wave 0 |
| DOCS-03 | Priority chain playbook → PyPI → Context7 → Tavily using fake adapters; env-gated adapters skipped when unset; discrepancy note when playbook vs live docs conflict; ungrounded breaking SDK → Blocker + reason/timestamp; ungrounded mechanical → warning badge and approvable; adapter timeout does not fail run | unit | `uv run --directory backend pytest -q tests/test_grounding_priority.py -x` | ❌ Wave 0 |
| PLAN-03 | Plan builder deterministic (same inputs → identical hash; ordering fixed); gate node interrupts without side effects; `Command(resume=...)` replan routes to `plan_node` (new revision, defaults reset, target preserved) and approve parks at `PREPARING_SANDBOX`; FSM disallows plan changes after approval; parked `PREPARING_SANDBOX` excluded from `reconcile_orphaned_runs`; canary repo never executes (`setup.py`/test marker absent) | unit + in-memory checkpointer | `uv run --directory backend pytest -q tests/test_approval_gate.py tests/test_state_machine_and_recovery.py -x` | ❌ Wave 0 (update existing test) |
| PLAN-04 | Approval endpoint: 409 on stale revision/hash, 409 on non-`AWAITING_APPROVAL`, 422 on zero selected, 422/409 missing blocker ack, success persists immutable snapshot + transitions + emits parked event; replan/cancel endpoints; frontend `plan-selection.ts` cascade off/override/ack preflight/filter tests | unit/API + frontend unit | `uv run --directory backend pytest -q tests/test_plan_api.py -x` ; `npm --prefix web test` | ❌ Wave 0 |
| UI (D-20..D-22) | Two tabs on run detail, attention badge, read-only approved snapshot, disabled controls after approval, 409 reload flow; stage stepper active Phase 2 states | typecheck/build + manual/UAT (no component test runner) | `npm --prefix web run lint && cd web && npx tsc --noEmit && npm run build` ; manual UAT end-of-phase | ❌ Wave 0 (plan-selection.ts test only) |

### Sampling Rate

- **Per task commit:** targeted new test file(s) (`uv run --directory backend pytest -q tests/test_<area>.py -x`; `npm --prefix web test` for UI logic changes).
- **Per wave merge:** full backend suite (`uv run --directory backend pytest -q`) + web lint/test/typecheck.
- **Phase gate:** Full backend suite green (existing 66 + new tests), `npm --prefix web run lint`, `npm --prefix web test`, `tsc --noEmit`, successful `npm --prefix web run build`; Compose UAT for migration + live parked run once Docker is available; run `/gsd-verify-work`.

### Wave 0 Gaps

- [ ] `backend/tests/test_audit_manifests.py` — covers AUDIT-01 (manifest parsers, grouping, conflicts, unknown findings, static non-execution)
- [ ] `backend/tests/test_runtime_inference.py` — covers AUDIT-02 (all D-01 signals/precedence)
- [ ] `backend/tests/test_syntax_and_stdlib.py` — covers AUDIT-02 (Ruff/vermin adapters + 3.12 removal AST checks, target recompute)
- [ ] `backend/tests/test_dependency_audit.py` — covers AUDIT-03 (metadata fixtures, static pip-audit, build hazards)
- [ ] `backend/tests/test_callsites.py` — covers AUDIT-04 (symbol/call/decorator mapping to file:line)
- [ ] `backend/tests/test_docs_adapters.py` — covers DOCS-01/D-19 (PyPI JSON, PEP 691, cache, failure degradation)
- [ ] `backend/tests/test_playbooks.py` — covers DOCS-02 (loader, seven playbooks, specifier matching, expandable dir)
- [ ] `backend/tests/test_grounding_priority.py` — covers DOCS-03/D-16..D-18 (priority chain, conflict/discrepancy, ungrounded severity)
- [ ] `backend/tests/test_plan_builder.py` — covers D-07..D-11/D-13 (determinism, tiering, defaults, cascade graph, hash)
- [ ] `backend/tests/test_approval_gate.py` — covers PLAN-03 (LangGraph interrupt/resume, replan routing, parked state, non-execution canary)
- [ ] `backend/tests/test_plan_api.py` — covers PLAN-04/D-12..D-15 (409/422/ack/snapshot/replan/cancel, auth)
- [ ] `backend/tests/test_state_machine_and_recovery.py` — update existing recovery assertion + add parked `PREPARING_SANDBOX` exclusion from `reconcile_orphaned_runs`
- [ ] `backend/tests/helpers/audit_fixtures.py` — synthetic repo fixtures (manifests, legacy syntax, callsites, canary setup.py/README)
- [ ] `web/src/lib/plan-selection.ts` + `web/tests/plan-selection.test.ts` — covers cascade-off/override/defaults/preflight/filter logic
- [ ] `web/src/components/audit/*` + `web/src/app/runs/[id]/page.tsx` tab shell — manual UAT coverage (no React test runner installed)
- [ ] New runtime dependencies in `backend/pyproject.toml` + `uv.lock` refresh (vermin, pip-audit, packaging, pyyaml, mcp, tavily-python, ruff moved to runtime) — required before audit node tests that invoke CLIs
- [ ] Migration `0002_...` + model tests/fixtures (offline SQL compilation or Compose UAT)

## Security Domain

> `security_enforcement: true` (`security_asvs_level: 1`, `security_block_on: "high"`) per `.planning/config.json:52-54`. Auth, sessions, crypto, and CSRF already exist from Phase 1; Phase 2 adds untrusted input parsing, external fetches, and approval authorization.

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|------------------|
| V2 Authentication | Yes (reuse) | Existing `get_current_user` dependency on all new run endpoints; 401 without session/token; no new auth paths |
| V3 Session Management | Yes (reuse) | Existing HttpOnly cookies + BFF proxy; CSRF header already sent by `bffFetch` and verified in proxy |
| V4 Access Control | Yes | Approval/replan/cancel endpoints require authenticated user and run ownership/visibility as enforced by existing run endpoints; record approver identity in `run_approvals`; reject state transitions from unauthorized/duplicate requests with 409/403 |
| V5 Input Validation | Yes | Pydantic request models; `Literal["3.10".."3.14"]` target presets; item IDs validated against revision; path traversal/symlink checks; file size/count caps; URL allowlist/http(s) only for citations; `yaml.safe_load`; `ast.literal_eval` only; JSON parse error handling |
| V6 Cryptography | Yes (minimal) | SHA-256 via stdlib `hashlib` for plan content hash; reuse existing Fernet `TokenVault` only if secrets stored; never hand-roll crypto; SHA-256 here is integrity pinning, not password hashing |

### Known Threat Patterns for FastAPI + Next.js + static-analysis worker stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Prompt injection in repo files/README/docstrings targeting optional LLM summarizer | Tampering / Elevation of privilege | Treat all repo/doc content as untrusted data; LLM cannot affect items/severities/citations (D-09); no tool/command execution from summaries; keep summarizer off by default/optional |
| Arbitrary code execution via `setup.py`, repo imports, pip/build hooks, or tool config loading | Elevation of privilege / Tampering | AST-only manifest parsing; `pip-audit --no-deps --disable-pip` on synthetic pins; `ruff --isolated`; `vermin --no-config-file`; no exec/eval/import of repo; canary test asserts marker absent |
| Command injection through malicious filenames/paths passed to subprocess | Tampering / Elevation | `asyncio.create_subprocess_exec` arg lists (no shell), `--` terminator, relative paths normalized and verified inside workspace, reject NUL/newlines, skip symlinks |
| Path traversal / symlink escape (e.g., `git ls-files` tracked symlink to `/etc/passwd` or `.env`) | Information disclosure | Parse git modes, skip `120000`, `resolve()` + `is_relative_to(root)`, never read `.env` or outside repo, size/NUL binary guards |
| SSRF via `project_urls`/citation URLs or redirects | Information disclosure | Fetch only allowlisted official hosts (pypi.org, context7.com, tavily API) with fixed endpoints; do not fetch arbitrary `project_urls`; reject private/loopback/link-local targets; disable redirects or re-validate |
| XSS from legacy repo strings (package names, paths, doc snippets, error messages) rendered in dashboard | Tampering | React text rendering (no `dangerouslySetInnerHTML`); validate citation URLs `https?://`; CSP if present; treat doc text as plain text |
| Secret leakage into events, logs, plan snapshots, or error summaries | Information disclosure | Reuse `emit_run_event` + `SecretScrubber`; never include env keys/tokens in payloads; redact authorization headers from adapter errors; scrub before persistence and SSE |
| CSRF on approval/replan/cancel mutations | Spoofing / Tampering | Existing BFF CSRF cookie+header check (`api/proxy/[...path]/route.ts`, `bffFetch`); do not add new routes bypassing proxy; API remains Bearer-auth protected |
| Approval forgery / replay / stale-revision substitution | Spoofing / Repudiation / Tampering | Authenticated approver recorded; hash + revision pinned with 409 on mismatch; immutable approval snapshot; unique per revision; row-locked transition; post-approval endpoints 409 |
| Resource exhaustion (huge repo, giant files, many external calls, pathological YAML/JSON) | Denial of service | Tracked-file count/size caps, timeouts on subprocesses and HTTP, bounded parallel vermin processes, cache TTL, bounded request body, `yaml.safe_load` (no object constructors), cap plan/finding counts |
| Malicious dependency/supply chain (slopsquatted packages) | Tampering | Package legitimacy checkpoint before adding deps; exact pins + `uv.lock`; `--frozen` Docker installs; no dynamic install at runtime |
| Concurrent approval race / double submit | Tampering / Repudiation | Row lock via `transition_run_state`, status re-check in transaction, unique approval per revision, idempotency by returning 409 for processed state |
| Unchecked `project_urls`/citation links opening `javascript:` URLs | Tampering | Frontend URL validation and `rel="noopener noreferrer"`; backend validates scheme |

## Sources

### Primary (HIGH confidence)
- **Live probes this session (2026-12-17, Python 3.14.8 / Node 24.12.0 / local repo):**
  - PyPI JSON API `https://pypi.org/pypi/{pkg}/json` fields and release metadata (pydantic 2.14.4, openai 3.71.0)
  - PEP 691 Simple API `https://pypi.org/simple/pydantic/` (`application/vnd.pypi.simple.v1+json`, `meta.api-version 1.4`, file keys)
  - PyPIStats weekly downloads for legitimacy table (vermin 133,948; pip-audit 10,954,478; mcp 95,242,305; libcst 9,796,663; ruff 117,298,818; packaging 522,184,333; tavily-python and ast-grep-py not returned)
  - PyPI upload/first-release metadata and `requires_python` for all Standard Stack packages
  - Context7 MCP endpoint `https://mcp.context7.com/mcp`: initialize, tools/list (`resolve-library-id`, `query-docs`), live call returning `/pydantic/pydantic`
  - `mcp 2.3.0` `streamable_http_client` + `ClientSession` handshake in probe `mcp_client_probe.py`
  - `langgraph 1.3.3` interrupt/resume probe (`lg_probe.py`): `__interrupt__`, `snap.next`, `snap.interrupts`, `Command(resume=...)` re-executes node from top
  - Ruff `0.17.7` CLI (`--isolated`, `--no-cache`, `--no-fix`, `--select UP`, `--target-version py312`, `--output-format json`) and JSON fields; `UP035` detection on `collections` import
  - `vermin 1.9.2` CLI (`--no-config-file`, `--no-tips`, `-vv`, `--violations --target=3.12`), output samples, and Python API signatures (`detect`, `detect_paths`)
  - `pip-audit 2.10.1` static invocation (`--no-deps --disable-pip --format json -s pypi -r`) returning 10 vulns for `requests==2.19.0`; `--help` flags
  - `tavily-python 0.8.5` import and `TavilyClient.search` signature
  - `libcst 1.9.0`, `ast-grep-py 0.51.4` Python 3.14 install/import checks
  - Baseline backend tests: 66 passed, 1 skipped; web `bff.test.ts`: 8 passed; `npm run lint` clean
  - In-repo files read verbatim this session (quotes and line ranges in Integration Points table): `backend/pyproject.toml`, `backend/Dockerfile`, `backend/uv.lock`, `backend/src/crowbar/orchestrator/{graph,fsm,tasks,broker}.py`, `backend/src/crowbar/config.py`, `backend/src/crowbar/db/models.py`, `backend/src/crowbar/db/session.py`, `backend/src/crowbar/services/telemetry.py`, `backend/src/crowbar/api/{runs,repos}.py`, `backend/src/crowbar/security/scrubber.py`, `backend/alembic/env.py`, `backend/tests/test_state_machine_and_recovery.py`, `backend/tests/conftest.py`, `web/src/app/runs/[id]/page.tsx`, `web/src/app/api/proxy/[...path]/route.ts`, `web/src/lib/api-client.ts`, `web/src/hooks/useRunEvents.ts`, `web/src/components/StageStepper.tsx`, `web/package.json`, `GEMINI.md`, `.planning/config.json`, `.planning/REQUIREMENTS.md`, `02-CONTEXT.md`
- **Official documentation fetched:** Python 3.12 What's New (https://docs.python.org/3/whatsnew/3.12.html — top portion read: PEP 632 `distutils` removal, `asynchat`/`asyncore`/`imp` removal, venv no longer pre-installs setuptools/pkg_resources); Context7 MCP server tool list from live server; PyPI JSON/PEP 691 observed responses.

### Secondary (MEDIUM confidence)
- `.planning/research/STACK.md`, `ARCHITECTURE.md`, `FEATURES.md`, `PITFALLS.md` (project research, some versions slightly behind installed lock e.g. LangGraph 1.3.2 vs 1.3.3, packaging 26.3 vs 26.4)
- `GEMINI.md` stack/what-not-to-use/workflow guidelines
- PyPI JSON API documentation semantics inferred from live response shape (not fetched from packaging.python.org docs page)
- Tavily Python SDK docs assumed from package metadata/import signature (live call not executed)

### Tertiary (LOW confidence)
- Exhaustive Python 3.12–3.14 removal/deprecation matrix (example table covers observed/D-05 cases; full matrix must be compiled during implementation from official Python What's New docs)
- Release-notes availability via `project_urls` (no universal structured source)
- Context7 auth requirements in production (public endpoint worked unauthenticated)

## Metadata

**Confidence breakdown:**
- Standard Stack: HIGH — PyPI metadata, lockfile presence, Python 3.14.8 install/import/CLI probes, and exact in-repo dependency declarations verified; MEDIUM only for optional `libcst`/`ast-grep-py` (not needed for baseline) and `tavily-python` live call (no key).
- Architecture: MEDIUM-HIGH — codebase seams quotes verified verbatim; LangGraph interrupt/resume behavior verified on installed version and in-memory checkpointer; DB schema/migration and live Postgres/AsyncPostgresSaver round-trip not exercised (no Docker).
- Pitfalls: HIGH for tool/config/environment pitfalls verified by probes and repo reads; MEDIUM for UI/UX pitfalls based on code inspection and existing patterns.
- Requirements mapping: HIGH — all nine Phase 2 requirement IDs and D-01..D-22 reviewed and mapped; source content for seven bundled playbooks remains implementation-time work (the playbook *format/loader* is researched, not the prose content).

**Research date:** 2026-12-17
**Valid until:** 2027-01-16 (30 days for stable code/architecture; re-check external PyPI/Context7/Tavily APIs and package versions before execution if later; Python 3.14 targeting and dependency versions may move faster — verify `uv lock` after adding dependencies).

