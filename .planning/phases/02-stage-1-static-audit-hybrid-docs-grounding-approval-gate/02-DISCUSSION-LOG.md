# Phase 2: Stage 1 Static Audit, Hybrid Docs Grounding & Approval Gate - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-12-17
**Phase:** 2-Stage 1 Static Audit, Hybrid Docs Grounding & Approval Gate
**Areas discussed:** Target Python & repo scope, Plan item structure & toggles, Approval gate outcome, Doc grounding & fallback, Audit report UX flow

---

## Target Python & repo scope

| Option | Description | Selected |
|--------|-------------|----------|
| Precedence + target 3.12 | Current = fixed precedence (requires-python → .python-version → Dockerfile → CI), all signals recorded; target defaults 3.12, user-overridable | ✓ |
| Lowest version + target 3.12 | Current = lowest version found (conservative), target 3.12 | |
| Newest signal + target 3.12 | Current = newest/highest version found, target 3.12 | |

**User's choice:** Precedence + target 3.12
**Notes:** All detected signals recorded.

| Option | Description | Selected |
|--------|-------------|----------|
| Recursive, path-labeled | Walk git workspace recursively, label manifests/source by relative path; nested manifests in scope | ✓ |
| Root-level only | Audit only root manifests; nested manifests informational | |
| Root + opt-in nested | Default root, user picks sub-projects to audit | |

**User's choice:** Recursive, path-labeled

| Option | Description | Selected |
|--------|-------------|----------|
| Group by package | One finding per package listing all manifest sources; conflicting specs flagged | ✓ |
| Per-manifest items | Separate item per (manifest path, package) | |
| Root-most wins | Shallowest manifest authoritative; nested informational | |

**User's choice:** Group by package

| Option | Description | Selected |
|--------|-------------|----------|
| Override + recompute | User picks target presets in approval UI; recomputes target-dependent findings before approval; recorded on snapshot | ✓ |
| Fixed 3.12 in v1 | Target locked to 3.12, no override | |
| Override without recompute | Target editable but findings stay based on original target | |

**User's choice:** Override + recompute

| Option | Description | Selected |
|--------|-------------|----------|
| Ruff UP + vermin | vermin infers minimum Python version; Ruff UP flags deprecated syntax; AST checks for 3.12 removals | ✓ |
| Ruff UP + AST checks only | No vermin; Ruff UP + hand-written AST visitors | |
| Custom AST only | Pure Python ast/LibCST visitors, no external tools | |

**User's choice:** Ruff UP + vermin
**Notes:** Added vermin as backend dependency (resolves STATE.md open blocker).

| Option | Description | Selected |
|--------|-------------|----------|
| Explicit unknown finding | Continue audit; record explicit unparsed/dynamic finding with path/line and severity; never execute | ✓ |
| Best-effort, silent | Extract what is static; omit dynamic/unparseable without finding | |
| Fail entire run | Treat unparseable manifest as fatal audit error | |

**User's choice:** Explicit unknown finding

| Option | Description | Selected |
|--------|-------------|----------|
| 3.12, 3.13, 3.14 | Only modern roadmap baseline+ targets | |
| 3.10 through 3.14 | Offer intermediate targets too | ✓ |
| Any 3.x input | Free-form validated Python 3.x entry | |

**User's choice:** 3.10 through 3.14

| Option | Description | Selected |
|--------|-------------|----------|
| Git-tracked + std ignore | Scan only git-tracked files (respects .gitignore) + skip .venv/venv/env, node_modules, build, dist, .tox, .pytest_cache, site-packages | ✓ |
| Std ignore only | Filesystem walk skipping standard dirs; untracked/ignored files still scanned | |
| Tracked, also skip tests | Same as selected but exclude tests/ and fixture dirs | |

**User's choice:** Git-tracked + std ignore

| Option | Description | Selected |
|--------|-------------|----------|
| Broad signal set | requires-python, setup.cfg python_requires, AST-literal setup.py python_requires, .python-version, Dockerfile FROM tags, GHA/tox/Travis CI, trove classifiers, .tool-versions, runtime.txt | ✓ |
| Roadmap minimum set | Only requires-python, .python-version, Dockerfile, common CI | |
| Config files only | Only requires-python/setup.cfg and .python-version; Dockerfile/CI informational | |

**User's choice:** Broad signal set

---

## Plan item structure & toggles

| Option | Description | Selected |
|--------|-------------|----------|
| Grouped items, per-item toggle | Tiered sections (Blockers / Breaking SDK & Dependency Migrations / Safe Syntax & Runtime Upgrades); each actionable unit independently toggleable | ✓ |
| Umbrella per package | One coarse toggle per package/framework + single runtime toggle | |
| Per-finding toggles | Every finding/call site individually toggleable | |

**User's choice:** Grouped items, per-item toggle

| Option | Description | Selected |
|--------|-------------|----------|
| Cascade off + override | Dependency off auto-deselects linked SDK items/marks call sites deferred; user can manually re-enable with warning | ✓ |
| Independent toggles | Fully independent items with linkage badges only | |
| Strict parent/child | Child items locked to parent state | |

**User's choice:** Cascade off + override

| Option | Description | Selected |
|--------|-------------|----------|
| Deterministic + optional LLM | Deterministic plan items/citations; optional LLM plain-language summaries only (never alters items/citations); works with no LLM key | ✓ (after discussion) |
| LLM-synthesized plan | LLM planner synthesizes/prioritizes items with strict schema validation; requires LLM key | |
| Deterministic only (no LLM) | No LLM call in Stage 1 at all | |

**User's choice:** Deterministic plan items + optional LLM summary (free-text answer: "Prefer it Deterministic with optional LLM, but how good of a upgrade plan a deterministic approach can produce is the question. If you think a deterministic approach will suffice, prefer it over llm")
**Notes:** Assistant assessed deterministic plan generation suffices for v1 because items/severities/citations derive from audit facts and doc retrieval; optional LLM only adds prose summaries. User confirmed: "Alright go ahead with it".

| Option | Description | Selected |
|--------|-------------|----------|
| All items ON | Every actionable item selected by default | |
| Safe ON, risky OFF | Safe mechanical syntax/runtime/patch+minor ON; major/breaking SDK and build-hazard/blocker OFF pending opt-in | ✓ |
| All items OFF | Nothing selected until user opts in | |

**User's choice:** Safe ON, risky OFF

---

## Approval gate outcome

| Option | Description | Selected |
|--------|-------------|----------|
| Stay AWAITING_APPROVAL, approved flag | Persist approval + hash but keep status AWAITING_APPROVAL with approved marker; Phase 3 adds transition | |
| Transition to PREPARING_SANDBOX | Persist approval, transition AWAITING_APPROVAL → PREPARING_SANDBOX, log parked event; update orphan reconciliation to exclude/handle parked runs | ✓ |
| Mark COMPLETED (plan approved) | Add AWAITING_APPROVAL → COMPLETED transition, terminate run | |

**User's choice:** Transition to PREPARING_SANDBOX

| Option | Description | Selected |
|--------|-------------|----------|
| Request re-plan + cancel | Toggles/target are drafts; explicit Request re-plan → PLANNING regenerates plan; separate Reject/Cancel → CANCELLED; no changes after approval | ✓ |
| Reject = re-plan | Reject returns to PLANNING; separate cancel action | |
| Approve or cancel only | No re-plan loop in Phase 2 | |

**User's choice:** Request re-plan + cancel

| Option | Description | Selected |
|--------|-------------|----------|
| Hash-pinned approval | Immutable plan revisions with content hash; approval includes revision ID/hash; mismatch → 409 Conflict; approved snapshot stored permanently | ✓ |
| Approve latest server-side | Approval applies to latest stored plan, no hash check | |
| Hash-pinned + notes | Hash-pinned plus approver notes/deferral reasons | |

**User's choice:** Hash-pinned approval

| Option | Description | Selected |
|--------|-------------|----------|
| ≥1 item + blocker ack | Approve disabled at zero selected; unselected/blocker items require explicit acknowledgement recorded with snapshot | ✓ |
| ≥1 item only | Zero selected disabled; no extra blocker confirmation | |
| Zero-item allowed | Allow approving empty scope | |

**User's choice:** ≥1 item + blocker ack

---

## Doc grounding & fallback

| Option | Description | Selected |
|--------|-------------|----------|
| Playbook wins, live enriches | Priority: curated playbook → PyPI JSON/PEP 691 metadata/release notes → Context7 MCP → web search (Tavily). Playbook preferred on conflict but discrepancy/date surfaced; citations version-pinned | ✓ |
| Live docs win, playbook hints | PyPI/Context7/web primary; playbook fallback only | |
| PyPI pins, playbook defines | PyPI only for version resolution; playbooks primary guidance; Context7/web fill gaps | |

**User's choice:** Playbook wins, live enriches

| Option | Description | Selected |
|--------|-------------|----------|
| Six named + Python runtime | Pydantic v1→v2, SQLAlchemy 1.4→2.0, Django 2/3→4/5, FastAPI, OpenAI SDK v0→v1, boto3/botocore, plus Python 3.7/3.8→3.12 runtime/stdlib | ✓ |
| Four core guides | Pydantic, SQLAlchemy, Django, OpenAI/boto3 | |
| Minimal two-guide seed | Pydantic + SQLAlchemy only | |

**User's choice:** Six named + Python runtime

| Option | Description | Selected |
|--------|-------------|----------|
| Warning, still approvable | Ungrounded items get warning badge, remain approvable | |
| Blocker + acknowledgement | Ungrounded breaking SDK/API items become blocker severity requiring explicit ack; mechanical items warn | ✓ |
| Unapprovable until grounded | Ungrounded semantic items cannot be selected/approved | |

**User's choice:** Blocker + acknowledgement

| Option | Description | Selected |
|--------|-------------|----------|
| Env-gated + PG cache | Context7 MCP URL/API key and Tavily keys optional env config; adapters skipped when unconfigured; PG cache keyed (package, version, source) with TTL/ETag; timeouts/retry; failures degrade to ungrounded path | ✓ |
| Env-gated + disk cache | Optional adapters, disk cache on workspace volume | |
| Always-on public lookups | No persistent cache | |

**User's choice:** Env-gated + PG cache

---

## Audit report UX flow

| Option | Description | Selected |
|--------|-------------|----------|
| Dedicated plan route | New route `/runs/[id]/plan` linked from run detail; summary card + CTA | |
| Inline on run detail | Extend `/runs/[id]` with target selector + tiered plan sections above log terminal | |
| Tabs on run detail | Two tabs: "Overview & Logs" and "Audit & Plan" with attention badge when approval pending | ✓ |

**User's choice:** Tabs on run detail

| Option | Description | Selected |
|--------|-------------|----------|
| Tiered sections + filters | Collapsible tiered sections + severity/category filter chips and search; expandable items show file:line findings, current→target versions, severity, citations, independent toggle | ✓ |
| Single filterable table | One flat sortable/filterable table | |
| Tiered cards only | Collapsible cards without filters/search | |

**User's choice:** Tiered sections + filters

| Option | Description | Selected |
|--------|-------------|----------|
| Keep target, reset toggles | Re-plan uses current target Python, discards toggle drafts, regenerates defaults as new revision | ✓ |
| Reapply matching toggles | Keep target and reapply prior selections to matching item keys | |
| Full fresh restart | Discard target override and re-infer from repo | |

**User's choice:** Keep target, reset toggles

| Option | Description | Selected |
|--------|-------------|----------|
| Blocker/High/Med/Low | Four actionable severities; informational notes nested in details | ✓ |
| Blocker/High/Med/Low/Info | Five levels including standalone Info distress | |
| Blocker/Warning/Info | Three-level simple scale | |

**User's choice:** Blocker/High/Med/Low

---

## the agent's Discretion

- Exact PostgreSQL schema/table and Alembic migration design for audit findings, plan revisions/items, approvals, and doc cache.
- Internal backend module layout, API route naming/payload shapes, and LangGraph node decomposition.
- Cache TTL/ETag values, retry/backoff specifics, and env var names for optional Context7/Tavily/LLM settings.
- Exact UI component structure and visual styling within the established Tailwind/React Query patterns.
- Choice of optional LLM provider config details; no LLM required for Stage 1 functionality.

## Deferred Ideas

- Stage 2 execution of approved plans (`PREPARING_SANDBOX` onward) belongs to Phases 3–5.
- Custom playbook editor, incremental multi-PR campaigns, scheduled re-audits — v2 requirements.
- Full lockfile regeneration and bounded self-healing Docker loop — v2 requirements.
- LLM-synthesized plan generation — not in Phase 2.
