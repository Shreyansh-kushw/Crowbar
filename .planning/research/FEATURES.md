# Feature Research

**Domain:** AI-Powered Legacy Python Repository Modernization Agent & Self-Hosted Web Dashboard
**Researched:** 2026-12-15
**Confidence:** HIGH (competitor workflows and Python modernization tooling verified via current vendor/OSS documentation)

## Feature Landscape

### Table Stakes (Users Expect These)

Features users assume exist in any repository modernization tool or PR-generating coding agent. Missing these causes immediate abandonment or distrust.

| Feature | Why Expected | Complexity | Notes |
|---------|--------------|------------|-------|
| **GitHub OAuth / PAT Repository Connection** | Users must connect both public and private internal repos without CLI-only friction | LOW | Support fine-grained PATs for quick self-hosted setup and GitHub OAuth/App installation for seamless private repo cloning and PR creation. |
| **Multi-Manifest Python Dependency Discovery** | Legacy Python repos rarely use a single standard manifest; they mix `requirements.txt`, `setup.py`, `setup.cfg`, `Pipfile`, `poetry.lock`, and `pyproject.toml` | MEDIUM | Must parse pinned/unpinned/range constraints, detect transitive vs direct imports (e.g., via AST import scanning / `deptry` patterns), and infer target Python version (`requires-python`, `.python-version`, `Dockerfile`, CI YAML). |
| **Outdated Package, CVE & Python Runtime Auditing** | Teams expect an actionable inventory of what is actually broken, EOL, or vulnerable before touching code | MEDIUM | Query PyPI JSON API for latest stable versions and deprecation/yanked metadata; cross-check OSV/PyPI advisory DB (`pip-audit`); detect deprecated Python syntax/stdlib usage (`vermin`, Ruff `UP` rules). |
| **Isolated Branch Creation & Clean PR Delivery** | Standard code-review integration; developers expect reviewable diffs on a feature branch, never direct pushes to `main` | LOW | Create deterministic branch names (e.g., `crowbar/modernize-<run-id>`), commit logical changes, and open a structured GitHub PR with change summary and file-by-file rationale. |
| **Real-Time Job Progress & Streaming Logs** | Long-running repo scans, LLM reasoning, and Docker builds look hung without live feedback | MEDIUM | WebSocket or SSE event stream in the dashboard showing current stage (Clone → Audit → Plan → Transform → Docker Test → PR) plus expandable execution logs. |
| **Human-Readable Diff & Audit Report Viewer** | Engineers will not blindly trust an AI PR without inspecting what changed and why | MEDIUM | Render structured audit findings (severity, current vs target version, affected files) and unified/side-by-side diffs or change previews inside the dashboard. |
| **Deterministic Syntax & Formatting Hygiene** | Modernization diffs become unreadable if formatting drifts or safe syntax upgrades are left to stochastic LLM edits | LOW | Run deterministic AST/CST tooling (`ruff --fix` with `UP` pyupgrade rules, `ruff format`) for Python idiom upgrades so LLM tokens are reserved for semantic SDK/API migrations. |
| **Isolated Sandbox Execution** | Legacy repos and unverified LLM edits must never execute arbitrary `setup.py` / `pytest` code on the host server | HIGH | Every test run, `pip install`, and verification step runs inside an ephemeral Docker container with network/filesystem boundaries and resource limits. |
| **Run History & Status Dashboard** | Internal teams run modernization across multiple legacy services and need to resume or inspect past audits | LOW | Persist repo connection state, audit reports, upgrade plans, approval decisions, sandbox logs, and resulting PR links per run. |

### Differentiators (Competitive Advantage)

Features that separate Crowbar from generic dependency bots (Dependabot, Renovate), general coding agents (Devin, OpenHands), and enterprise Java/JS codemod platforms (Moderne, Grit).

| Feature | Value Proposition | Complexity | Notes |
|---------|-------------------|------------|-------|
| **Two-Stage Plan-Approve-Execute Gate** | Eliminates "runaway agent" large-scale unwanted diffs by splitting Stage 1 (read-only audit + editable upgrade plan) from Stage 2 (branch edits + Docker verification + PR) | MEDIUM | Unlike Renovate/Dependabot (immediate PR spam) or autonomous agents (hard to steer mid-flight), users approve or scope down specific packages, target Python version, and SDK migrations *before* any code is modified. |
| **Hybrid Documentation Grounding (Live Docs + Curated Playbooks)** | Prevents LLM API hallucination on breaking Python upgrades (e.g., Pydantic v1→v2, SQLAlchemy 1.4→2.0, Django, FastAPI, OpenAI/boto3 SDKs) | HIGH | Combines deterministic curated migration playbooks (and tools like `bump-pydantic` / LibCST codemods) for high-churn libraries with live PyPI release notes, official docs, and web lookup for long-tail packages—citing exact doc URLs in the plan and PR. |
| **Auto-Generated Characterization & Smoke Tests (Zero-Test Fallback)** | Most bit-rotted Python repos have 0% test coverage or broken test suites; traditional tools either skip testing or hallucinate passes | HIGH | Detects missing/empty test suites, generates non-invasive baseline characterization/import/smoke tests *before* applying migrations (capturing pre-migration behavior/signatures), runs them in Docker against both baseline and upgraded environments, and flags divergences transparently. |
| **Verifiable Docker Test Evidence Attached to PRs** | Gives PR reviewers high confidence by embedding reproducible container command, Python image tag, pass/fail counts, exit codes, and raw test output summary | MEDIUM | Directly enforces verification integrity: if tests fail or only smoke tests ran, the PR explicitly labels the status (`VERIFIED`, `PARTIAL`, or `FAILED`) rather than masking failures. |
| **Selective Plan Scoping & Exclusion Toggles** | Teams often want Python 3.8→3.12 syntax + safe minor bumps now while deferring a risky ORM rewrite to a separate PR | MEDIUM | Users can toggle individual dependency bumps or migration steps on/off in the Stage 1 plan UI before triggering Stage 2 execution. |
| **Self-Healing Docker Build & Test Loop (Bounded)** | Legacy repos frequently fail initial container builds (missing OS apt libs like `libpq-dev`, obsolete `pip` flags, `pkg_resources` issues); a bounded agent loop diagnoses and adapts the ephemeral test Dockerfile | HIGH | Strictly bounded iterations (e.g., max 3–5 attempts) with transparent logging so environment fixes don't silently alter production logic or loop indefinitely. |
| **Breaking Call-Site AST Mapping** | Shows users *exact file paths and line numbers* where deprecated Python stdlib or third-party SDK APIs are invoked during Stage 1 audit | MEDIUM | Uses Python `ast` / `LibCST` symbol resolution to link each dependency upgrade to concrete call sites in the repo, estimating blast radius accurately. |

### Anti-Features (Commonly Requested, Often Problematic)

Features that look attractive on a roadmap but create severe safety, scope, or maintenance problems in v1.

| Feature | Why Requested | Why Problematic | Alternative |
|---------|---------------|-----------------|-------------|
| **Autonomous Direct-to-Main Merges / Auto-Merge** | "Set it and forget it" sounds appealing for maintenance toil | Legacy Python repos often lack complete test coverage; even passing smoke tests can hide subtle behavioral regressions (e.g., timezone handling, decimal precision, async event loops). Destroys developer trust. | Enforce mandatory Stage 1 plan approval + Stage 2 PR review. Provide clear PR confidence/evidence badges so human merge takes 30 seconds. |
| **Multi-Language / Polyglot Support in v1** | Teams also have Node.js, Go, or Java legacy services | Dilutes AST analysis, documentation playbooks, package resolution, and Docker runtime matrix across ecosystems, causing shallow/brittle migrations everywhere. | Stay strictly Python-first in v1 (`requirements.txt`, `pyproject.toml`, `setup.py`, `poetry.lock`, Python stdlib/SDKs) with clean adapter interfaces for future ecosystems. |
| **Multi-Tenant SaaS Billing, RBAC & Org Management** | Standard SaaS checklist items | Crowbar is designed as a self-hosted internal developer tool; building Stripe billing, org SSO tiers, and tenant isolation delays core migration quality by months. | Ship single-team self-hosted auth (local admin/team session or GitHub OAuth allowlist) via Docker Compose. |
| **Fleet-Wide Simultaneous Bulk PR Storms** | "Upgrade all 200 repos with one click" | Overwhelms engineering review queues, duplicates effort if playbooks need tuning, and risks simultaneous broken services (Renovate PR fatigue). | Support single-repo deep modernization runs triggered intentionally from a clean dashboard queue. |
| **In-Browser Full IDE / Arbitrary Manual Code Editor** | Users want to tweak generated code right in the dashboard | Rebuilding VS Code in the browser adds massive UI complexity for edge cases better handled in GitHub PR review or local `git checkout`. | Keep Stage 1 plan interactive (checkboxes, target Python version selector, notes/constraints) and let GitHub PR handle line-level code edits/review. |
| **Silent Test Rewriting to Make Broken Suites Pass** | Tempting way to make an agent report "100% tests passing" | Faking or weakening existing assertions to fit new library behavior masks real regressions and violates verification integrity. | Strictly separate *existing* tests (never weaken assertions without flagging) from *newly generated* characterization tests; report real failures verbatim in the PR. |
| **Arbitrary External REST/HTTP Schema Negotiation** | Microservices talk to undocumented external APIs | Inferring or migrating external HTTP service contracts without OpenAPI specs or live production credentials leads to guesswork and runtime outages. | Focus strictly on Python dependencies, Python runtime/stdlib syntax, and documented Python client SDKs/libraries. |

## Feature Dependencies

```
[GitHub OAuth / PAT Connection]
    └──requires──> [Run History & State Persistence]
    └──enables───> [Repo Clone & Manifest/Python Target Discovery]
                       └──requires──> [AST Call-Site & Import Mapping]
                       └──requires──> [Outdated Package, CVE & Runtime Audit]
                                          └──requires──> [Hybrid Docs & Playbook Lookup]
                                                             └──enables──> [Stage 1: Structured Audit & Interactive Plan UI]
                                                                               └──requires──> [Two-Stage Approval Gate]
                                                                                                  └──enables──> [Stage 2: Deterministic + Agentic Code Transformation]
                                                                                                                    └──requires──> [Isolated Docker Sandbox Runner]
                                                                                                                    └──enables───> [PR Creation with Audit & Docker Evidence]

[Auto-Generated Characterization Tests] ──enhances──> [Isolated Docker Sandbox Runner]
[Auto-Generated Characterization Tests] ──requires──> [Repo Clone & Manifest/Python Target Discovery]
[Selective Plan Scoping Toggles] ──enhances──> [Stage 1: Structured Audit & Interactive Plan UI]
[Self-Healing Docker Build Loop] ──enhances──> [Isolated Docker Sandbox Runner]
[Real-Time Job Progress & Logs] ──enhances──> [Stage 1 & Stage 2 Execution]

[Autonomous Auto-Merge] ──conflicts──> [Two-Stage Approval Gate]
[Silent Test Assertion Rewriting] ──conflicts──> [Verifiable Docker Test Evidence]
```

### Dependency Notes

- **Stage 1 Audit & Plan requires Manifest Discovery + AST Call-Site Mapping + Hybrid Docs Lookup:** You cannot present an accurate, trustworthy upgrade plan without knowing *which* packages are pinned, *where* their APIs are called in source files, and *what* the official migration docs say changed between the installed version and target version.
- **Stage 2 Transformation requires Two-Stage Approval Gate:** No branch mutations, file edits, or PR writes may fire until the user explicitly approves the Stage 1 plan (preserving the core safety boundary).
- **PR Evidence requires Isolated Docker Sandbox Runner:** Crowbar's PR is not a generic Renovate bump; attaching real exit codes, runtime versions, and test counts requires executing inside an ephemeral Docker container first.
- **Characterization Test Generation enhances Sandbox Verification (with ordering constraint):** Characterization tests must be generated and run against the *baseline* (pre-upgrade) environment inside Docker *before* applying Stage 2 upgrades, otherwise they cannot verify behavioral equivalence across the migration.
- **Autonomous Auto-Merge conflicts with Two-Stage Approval Gate:** Even if all Docker tests pass, Crowbar's product promise is human-reviewed PRs backed by evidence, not unreviewed production pushes.

## MVP Definition

### Launch With (v1)

Minimum viable product needed to validate Crowbar's core value: safely turning a bit-rotted Python repo into a verified, doc-grounded GitHub PR via two-stage approval.

- [ ] **GitHub OAuth / PAT Repo Connection** — Connect public or private GitHub repositories from the self-hosted web UI.
- [ ] **Python Manifest & AST Discovery** — Parse `requirements.txt`, `pyproject.toml`, `poetry.lock`, `setup.py`, infer current Python version, and map import/API call sites.
- [ ] **Dependency, CVE & Python Runtime Audit** — Flag outdated PyPI packages, known CVEs, deprecated Python syntax/stdlib (`vermin` / Ruff `UP`), and breaking SDK usages.
- [ ] **Hybrid Documentation Grounding** — Combine live PyPI metadata/release notes + official docs search with curated migration playbooks for top legacy Python libraries (e.g., Pydantic, SQLAlchemy, Django/Flask/FastAPI, requests/urllib3, boto3).
- [ ] **Stage 1 Dashboard: Audit Report & Approval Plan** — Present findings, blast radius, doc citations, and selectable upgrade items; block Stage 2 until human approves.
- [ ] **Stage 2 Execution: Deterministic + LLM Code Modernization** — Apply `ruff`/`pyupgrade`/codemods first, then doc-grounded LLM edits for breaking SDK/API calls on an isolated branch.
- [ ] **Isolated Docker Test Runner + Zero-Test Characterization Generator** — Run existing `pytest`/`unittest` suites in Docker; if no tests exist, generate baseline smoke/characterization tests, run before/after, and capture raw output.
- [ ] **GitHub PR Delivery with Verifiable Evidence** — Open PR containing modernized code, audit summary, doc citations, and honest Docker test verification table.
- [ ] **Live Job Progress & Run History** — Stream stage logs in the dashboard and persist past audit/PR runs.

### Add After Validation (v1.x)

Features to add once the single-repo two-stage pipeline is proven reliable in real legacy repos.

- [ ] **Custom Team Playbook Editor** — Allow internal teams to upload Markdown/YAML migration guides for proprietary internal Python SDKs and shared company libraries.
- [ ] **Multi-Step Incremental Upgrade Campaigns** — Automated phased PRs (e.g., PR 1: Python 3.7→3.10 + characterization tests; PR 2: Pydantic v1→v2; PR 3: Python 3.12) for massive monoliths where a single PR is too large to review.
- [ ] **Scheduled Re-Audit & Drift Alerts** — Periodic background re-scans of connected repos when new CVEs or major Python EOL milestones occur.
- [ ] **Poetry / PDM / uv Lockfile Re-Locking inside Sandbox** — Full clean lockfile regeneration using native package managers inside Docker rather than only editing top-level specifiers.

### Future Consideration (v2+)

Features to defer until Python modernization PMF is firmly established.

- [ ] **Fleet-Wide Organization Heatmap Dashboard** — Moderne-style cross-repo dependency/Python-version matrix across dozens of repositories.
- [ ] **GitLab / Bitbucket / Gitea Provider Support** — Expand beyond GitHub OAuth/PRs to other self-hosted Git forges.
- [ ] **Additional Language Verticals** — Node/TypeScript or Go modernization modules reusing the two-stage approval and Docker sandbox architecture.

## Feature Prioritization Matrix

| Feature | User Value | Implementation Cost | Priority |
|---------|------------|---------------------|----------|
| GitHub OAuth / PAT Repo Connection | HIGH | LOW | P1 |
| Python Manifest & Target Version Discovery | HIGH | MEDIUM | P1 |
| Dependency, CVE & Python Runtime Audit | HIGH | MEDIUM | P1 |
| AST Call-Site Mapping for Breaking SDKs | HIGH | MEDIUM | P1 |
| Hybrid Docs Lookup + Curated Playbooks | HIGH | HIGH | P1 |
| Stage 1 Audit Report & Interactive Plan Approval | HIGH | MEDIUM | P1 |
| Deterministic Syntax/Codemod + LLM Migration | HIGH | HIGH | P1 |
| Isolated Docker Sandbox Verification | HIGH | HIGH | P1 |
| Zero-Test Characterization Test Generation | HIGH | HIGH | P1 |
| PR Delivery with Test Evidence & Citations | HIGH | LOW | P1 |
| Live Streaming Logs & Run History | MEDIUM | MEDIUM | P1 |
| Selective Plan Item Toggling | MEDIUM | MEDIUM | P2 |
| Bounded Self-Healing Docker Build Loop | MEDIUM | HIGH | P2 |
| Custom Internal Library Playbooks | MEDIUM | LOW | P2 |
| Phased Multi-PR Upgrade Campaigns | MEDIUM | MEDIUM | P2 |
| Lockfile Re-Locking (`uv`/`poetry`) in Sandbox | MEDIUM | MEDIUM | P2 |
| Org-Wide Fleet Heatmap Dashboard | LOW | HIGH | P3 |
| GitLab / Bitbucket Forge Support | LOW | MEDIUM | P3 |

**Priority key:**
- P1: Must have for launch
- P2: Should have, add shortly after v1 validation
- P3: Nice to have, future consideration

## Competitor Feature Analysis

| Feature | Dependabot / Renovate | OpenRewrite / Moderne / Grit | OpenHands / Devin / Copilot Workspace | Crowbar Approach |
|---------|----------------------|-----------------------------|---------------------------------------|------------------|
| **Primary Scope** | Dependency manifest version bumps only | Enterprise AST/LST codemods & fleet migrations | General-purpose issue-to-PR coding agents | Purpose-built legacy Python repo modernization (runtime + deps + SDK calls) |
| **Breaking API/SDK Code Fixes** | None (PR fails CI; developer fixes code manually) | Strong via deterministic recipes (mainly Java/JS; limited Python long-tail) | Agentic trial-and-error; prone to API hallucination without doc grounding | Deterministic Python AST/codemods (`ruff`, `bump-pydantic`) + doc-grounded LLM edits |
| **Human-in-the-Loop Plan Gate** | Renovate has a passive GitHub Issue dashboard; Dependabot opens PRs directly | Moderne executes recipes across repos; Grit runs CLI/CI checks | Copilot Workspace has editable spec/plan; Devin/OpenHands use interactive chat/terminal | Dedicated Stage 1 Audit & Plan Approval UI strictly gating Stage 2 code writes |
| **Documentation Grounding** | Embeds changelog/release notes in PR body | Hand-authored recipes encode migration knowledge | Web browsing / ad-hoc search during session | Hybrid: curated high-churn Python playbooks + live PyPI/official docs search with citations |
| **Handling Repos with Zero Tests** | Cannot verify; marks CI unknown/missing | Relies on existing project test suite | May write ad-hoc tests or skip testing | Explicit baseline characterization/smoke test generation before upgrade + honest status labeling |
| **Execution Isolation** | Runs in SaaS/GitHub Actions | Moderne SaaS or local build runner | Cloud VM / user-hosted Docker sandbox | Self-hosted isolated Docker container per run; zero host execution |
| **Self-Hosted Simplicity** | Renovate OSS is self-hostable (config-heavy `renovate.json`); Dependabot is GitHub-hosted | Moderne is enterprise SaaS; Grit CLI is local | OpenHands is self-hostable (general agent setup); Devin/Copilot are cloud SaaS | Single-team self-hosted web dashboard + Docker runner tuned for Python upgrades |

## Sources

- **Automated Dependency Tools:** Renovate & Dependabot feature comparisons (PR grouping, Renovate Dependency Dashboard, merge confidence badges, changelog/release note embedding).
- **Code Modernization & Codemod Platforms:** OpenRewrite / Moderne DevCenter (LST-backed recipes, fleet heatmaps), Grit.io (GritQL structural matching + AI agents), Amazon Q Developer Transform (interactive transformation plans, selective transformation, iterative build-fix loop).
- **AI Software Engineering Agents:** GitHub Copilot Workspace (issue-to-plan approval before code generation), OpenHands & Devin (containerized sandbox verification, terminal/test self-repair loops, automated PR generation).
- **Python Modernization & Audit Ecosystem:** `ruff` (integrated `pyupgrade` `UP` rules + formatting), `vermin` (minimum Python version syntax/module scanning), `pip-audit` (PyPI/OSV vulnerability auditing), `deptry` (unused/missing/transitive dependency detection), `LibCST` & `bump-pydantic` (lossless CST codemods for breaking library migrations), `pytest` / `syrupy` / `vcrpy` (characterization & snapshot testing patterns for legacy Python codebases).

---
*Feature research for: Crowbar (AI-Powered Legacy Python Modernization Agent & Dashboard)*
*Researched: 2026-12-15*
