# Phase 2: Stage 1 Static Audit, Hybrid Docs Grounding & Approval Gate - Context

**Gathered:** 2026-12-17
**Status:** Ready for planning
**Mode:** Interactive discussion (5 areas)

<domain>
## Phase Boundary

Deliver the read-only, 100% non-executing Stage 1 static audit of a connected legacy Python repository (recursive manifest parsing, Python runtime inference, deprecated syntax/stdlib detection, outdated/yanked/CVE package findings, PEP 517/C-extension build hazards, and AST/CST SDK call-site mapping to exact file paths and line numbers), hybrid documentation grounding (curated Markdown playbooks + PyPI JSON/PEP 691 metadata + Context7 MCP + web search fallback) with version-pinned citations attached to upgrade plan items, and the durable `AWAITING_APPROVAL` pause with a selective plan-toggle approval UI in the dashboard.

Requirements covered: AUDIT-01, AUDIT-02, AUDIT-03, AUDIT-04, DOCS-01, DOCS-02, DOCS-03, PLAN-03, PLAN-04.

Zero repository edits and zero target-code execution are permitted in this phase (Docker sandbox execution, baseline characterization, and Stage 2 migrations belong to Phases 3–5). After approval, runs are parked in `PREPARING_SANDBOX` awaiting Stage 2; they are not executed in Phase 2.

</domain>

<decisions>
## Implementation Decisions

### Target Python Inference & Repo Scope
- **D-01:** Infer the repo's current Python version using a fixed precedence order: `requires-python` (pyproject/PEP 621) → `.python-version` → `Dockerfile` `FROM python` tags → CI config (GitHub Actions, `tox.ini`, `.travis.yml`). Use a broad signal set — also detect `setup.cfg [options] python_requires`, literal `setup.py` `python_requires` via AST, trove `Programming Language :: Python` classifiers, `.tool-versions`, and `runtime.txt`. Record ALL detected signals (with source file) on the audit report, and resolve the effective current version by that precedence order. Missing signals are simply absent.
- **D-02:** Default target Python is **3.12**. In the Stage 1 review UI the user may override the target via presets **3.10, 3.11, 3.12, 3.13, 3.14**. Changing the target recomputes target-dependent findings/plan items (deprecated syntax/stdlib flags, version compatibility) before approval and records the target version on the plan snapshot/revision.
- **D-03:** Discovery is **recursive and path-labeled**: walk the cloned workspace and label every manifest and source file by its relative path; nested manifests are in scope (extends the Phase 1 root-only inventory). Scan only **git-tracked files** (respects repo `.gitignore`) and additionally skip virtualenvs (`.venv`, `venv`, `env`), `node_modules`, `build/`, `dist/`, `.tox`, `.pytest_cache`, and `site-packages`. Test files are included in scanning.
- **D-04:** A package declared in multiple manifests is **grouped by package**: one finding per package listing all manifest sources and specs; conflicting requirements across manifests are flagged explicitly as a conflict.
- **D-05:** Deprecated Python syntax/stdlib detection and minimum-version inference use **Ruff `UP` rules + `vermin`**, plus targeted AST checks for Python 3.12 removals/changes (`distutils` removal, `collections` ABC imports, `pkg_resources`). Add `vermin` as a backend dependency.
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

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Project & Requirements
- `.planning/REQUIREMENTS.md` — v1 requirements: AUDIT-01..04, DOCS-01..03, PLAN-03, PLAN-04 and out-of-scope boundaries (no in-browser IDE, no silent test rewriting, no arbitrary external REST schema negotiation)
- `.planning/ROADMAP.md` — Phase 2 goal, requirements mapping, success criteria, and phase boundary vs Phase 3 sandbox
- `.planning/PROJECT.md` — core value, constraints (documentation grounding, safety & isolation, verification integrity), key decisions
- `.planning/STATE.md` — prior decisions and the open blocker resolved here (`vermin` + exact v1 playbook set)

### Prior Phase Context
- `.planning/phases/01-control-plane-foundation-auth-durable-state-machine/01-CONTEXT.md` — Phase 1 locked decisions (14-state FSM, AsyncPostgresSaver, Taskiq/Valkey, API/BFF patterns, secret scrubbing, `inventory_audit_node` stub replacement note)
- `.planning/phases/01-control-plane-foundation-auth-durable-state-machine/01-RESEARCH.md` — Phase 1 implementation research/architecture and security constraints

### Research Grounding
- `.planning/research/PITFALLS.md` — Pitfall 4 (Stage 1 prompt injection & install-time RCE — pure static analysis), Pitfall 5 (PEP 517 / C-extension hazards), Pitfall 6 (hallucinated SDK APIs & Python 3.12 breaks), UX pitfalls (tiered Stage 1 report, approval fatigue)
- `.planning/research/FEATURES.md` — Stage 1 audit/plan feature expectations, hybrid doc grounding, selective plan toggling, breaking call-site AST mapping
- `.planning/research/ARCHITECTURE.md` — Stage 1 read-only flow, UpgradePlan schema/data contracts, two-stage state machine pattern, anti-patterns
- `.planning/research/STACK.md` — recommended libraries (ruff, libcst, ast-grep-py, pip-audit, packaging, basedpyright, mcp, tavily-python, httpx, anthropic/openai optional) and versions

No external ADR/spec documents exist beyond these planning artifacts.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `backend/src/crowbar/orchestrator/graph.py` — `build_phase1_graph` (StateGraph with `clone_node` → `inventory_audit_node`); `inventory_audit_node` docstring explicitly marks it for replacement with full static AST/CVE/docs auditing + `interrupt()` gate. `_MANIFEST_FILENAMES` and `_scan_workspace_inventory` are the current Phase 1 read-only stub.
- `backend/src/crowbar/orchestrator/fsm.py` — `transition_run_state` (row-locked `SELECT ... FOR UPDATE`), `ALLOWED_TRANSITIONS` already permits `AUDITING → PLANNING → AWAITING_APPROVAL → PREPARING_SANDBOX` and `AWAITING_APPROVAL → PLANNING | CANCELLED`.
- `backend/src/crowbar/orchestrator/broker.py` — `reconcile_orphaned_runs` currently excludes `QUEUED` and `AWAITING_APPROVAL` from orphan re-enqueue; must be updated for parked `PREPARING_SANDBOX` runs.
- `backend/src/crowbar/orchestrator/tasks.py` — Taskiq `run_execution_pipeline` builds the graph per run, invokes with `thread_id=str(run_uuid)`, resumes with `graph.ainvoke(None, config)` when `resumed_from_checkpoint`.
- `backend/src/crowbar/db/models.py` — SQLAlchemy async models (`Run`, `RunEvent`, `Repository`, `GitHubConnection`), `RunState` enum, `_JSONType` JSONB variant pattern. Alembic migrations live in `backend/alembic/versions/` (only `0001_initial_schema.py` exists).
- `backend/src/crowbar/services/telemetry.py` — `emit_run_event` scrubs secrets, allocates monotonic per-run `seq`, persists `RunEvent`, publishes to Valkey; reuse for Stage 1 progress/audit events (e.g., findings, plan ready, parked approval).
- `backend/src/crowbar/security/scrubber.py` — `SecretScrubber` (register active secrets; scrub messages/dicts). `backend/src/crowbar/security/crypto.py` — `TokenVault`.
- `backend/src/crowbar/config.py` — `Settings` pydantic-settings env pattern (`CROWBAR_*`), `get_settings()` cached. Extend for env-gated `CONTEXT7_*` / `TAVILY_*` / optional LLM settings.
- `backend/src/crowbar/services/workspace.py` — `WorkspaceManager.repo_dir(run_id)` gives the clean host-side cloned workspace path for read-only scanning.
- `backend/src/crowbar/api/deps.py` — auth/DB/Valkey/Settings FastAPI dependencies (`get_current_user`, `get_db`, `get_valkey`, `get_settings_dep`). Routers in `api/repos.py` and `api/runs.py` show Pydantic response model patterns and `/api/v1` routing.
- `web/src/app/runs/[id]/page.tsx` — run detail page (React Query polling, `StageStepper`, `LogTerminal`, `useRunEvents`); extend into the two tabs.
- `web/src/components/StageStepper.tsx` — currently marks `PLANNING`, `AWAITING_APPROVAL` as upcoming Phase 2 stages; update to show active Phase 2 stages.
- `web/src/lib/api-client.ts` — `bffFetch` handles CSRF header for mutating methods and proxies `/api/proxy/...`; reuse for audit/plan/approval/re-plan requests.
- `web/src/app/api/proxy/[...path]/route.ts` — existing BFF proxy to FastAPI; new `/api/v1/...` endpoints are reachable without new BFF route files.
- `web/src/hooks/useRunEvents.ts` — SSE hook with reconnect/replay; run events can signal when plan/approval is ready.

### Established Patterns
- LangGraph nodes use `TypedDict(total=False)` state + `AsyncPostgresSaver` checkpointing; durable HITL gate uses `interrupt()` / `Command(resume=...)`.
- All persisted/streamed telemetry goes through `emit_run_event` + `SecretScrubber`; never emit raw repo secrets or API keys.
- FSM mutations always go through `transition_run_state` under row lock; no direct state writes.
- Alembic explicit migration files; keep LangGraph checkpointer tables isolated.
- Next.js App Router client components with React Query + Tailwind design tokens (`border-border`, `bg-surface`, `text-muted`, `accent`, `danger`, `warning`, `success`) + `lucide-react` icons + existing `AppShell` sidebar.
- Backend tests in `backend/tests/` with `pytest-asyncio`; frontend BFF tests in `web/tests/bff.test.ts` (`node --test`).

### Integration Points
- Replace `inventory_audit_node` / `build_phase1_graph` wiring in `graph.py` and `tasks.py` with Stage 1 audit → plan → `interrupt()` approval gate (new graph/nodes or Phase 2 graph builder).
- New Alembic migration(s) for audit findings, plan revisions/items, approvals, doc cache (and any needed indexes/constraints).
- New FastAPI endpoints under `/api/v1/runs/{run_id}/...` for audit report retrieval, plan retrieval/revision, target override/recompute, approval submission/acknowledgement, re-plan, cancel; proxied through existing BFF route.
- Worker resume path for approval: approval endpoint transitions state/records approval and resumes the LangGraph thread via `Command(resume=...)` / enqueues a Taskiq job that advances to parked `PREPARING_SANDBOX`.
- Run detail page tabs + `StageStepper` + new audit/plan components; optional new dashboard sidebar nav not required.
- Env additions in `.env.example` / `config.py` / `compose.yaml` for optional Context7/Tavily/LLM settings.

</code_context>

<specifics>
## Specific Ideas

- Canary static-audit regression: a repo with malicious `setup.py` (`raise SystemExit` / file write) and prompt-injection `README.md` must complete Stage 1 with zero code execution and zero credentials touched.
- Map breaking SDK/framework API usages to exact `file:line` call sites via AST/CST symbol analysis.
- Attach version-pinned documentation citations to every upgrade plan item (and later PR summaries).
- Tiered report sections should prevent "giant wall of warnings" approval fatigue (Pitfalls UX guidance).
- Approval UI should surface selected vs deferred counts, ungrounded/blocker acknowledgement, and the plan revision hash; conflicts return 409 with reload prompt.
- Re-plan recomputes with selected target Python and resets toggle drafts to defaults; approved plans are immutable/read-only.
- Doc cache in PostgreSQL keyed `(package, version, source)` with TTL/ETag so restarts/re-plans reuse deterministic citations.

</specifics>

<deferred>
## Deferred Ideas

- Execution of approved runs from `PREPARING_SANDBOX` onward (airgapped Docker sandboxes, baseline characterization, migration engine, final verification, PR publishing) — Phases 3–5, not Phase 2.
- Custom team playbook editor, multi-step incremental upgrade campaigns, scheduled re-audits — v2 requirements (DOCS-V2-01, PLAN-V2-01, AUDIT-V2-01).
- Full lockfile regeneration inside sandbox and bounded self-healing Docker loop — v2 (MIGR-V2-01/02).
- LLM-synthesized plan generation beyond optional plain-language summaries — not in Phase 2.

None of the discussion expanded Phase 2 scope beyond the roadmap boundary.

</deferred>

---

*Phase: 02-stage-1-static-audit-hybrid-docs-grounding-approval-gate*
*Context gathered: 2026-12-17*
