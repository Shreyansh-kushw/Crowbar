# Requirements: Crowbar

**Defined:** 2026-12-15
**Core Value:** Safely turn bit-rotted legacy Python repositories into verified, up-to-date, reviewable GitHub Pull Requests without breaking behavior or hallucinating undocumented APIs.

## v1 Requirements

Requirements for initial release. Each maps to roadmap phases.

### GitHub Connection & Security

- [x] **AUTH-01**: User can connect public and private GitHub repositories via OAuth or Personal Access Token (PAT) in the self-hosted dashboard
- [x] **AUTH-02**: System encrypts stored GitHub tokens at rest and performs host-side shallow clones pinned to an immutable `base_commit_sha` via ephemeral `GIT_ASKPASS` without writing secrets into `.git/config`
- [x] **AUTH-03**: System scrubs GitHub tokens, LLM API keys, and credential patterns from all persisted logs and live SSE streams
- [ ] **AUTH-04**: System never passes host secrets, GitHub PATs, or LLM API keys into target-repo Docker sandbox containers

### Stage 1 Static Discovery & Auditing

- [ ] **AUDIT-01**: System parses Python dependency manifests (`requirements.txt`, `pyproject.toml`, `poetry.lock`, `setup.py`, `setup.cfg`) using 100% static analysis without executing `setup.py` or arbitrary repository code
- [ ] **AUDIT-02**: System infers current and target Python runtime versions from repo configuration (`requires-python`, `.python-version`, `Dockerfile`, CI config) and flags deprecated syntax and stdlib usages (e.g., Python 3.7/3.8 → 3.12+)
- [ ] **AUDIT-03**: System flags outdated PyPI packages, yanked releases, known CVEs (`pip-audit`), and PEP 517/C-extension build hazards
- [ ] **AUDIT-04**: System maps breaking third-party SDK and framework API usages to exact file paths and line numbers using AST/CST symbol analysis

### Hybrid Documentation Grounding

- [ ] **DOCS-01**: System queries PyPI JSON/PEP 691 metadata for target package versions and release notes
- [ ] **DOCS-02**: System loads curated Markdown migration playbooks for high-churn Python libraries (e.g., Pydantic v1→v2, SQLAlchemy 1.4→2.0, Django/FastAPI, OpenAI/boto3)
- [ ] **DOCS-03**: System retrieves live official documentation via Context7 MCP and web search fallback, attaching version-pinned doc citations to upgrade plan items and PR summaries

### Dashboard, Approval Gate & Live Progress

- [x] **PLAN-01**: System persists run state, audit findings, upgrade plans, and execution logs in PostgreSQL across long-running background jobs and server restarts
- [x] **PLAN-02**: User can view real-time stage progress and streaming execution logs via Server-Sent Events (SSE) and browse historical runs per repository
- [ ] **PLAN-03**: System pauses execution at a durable `AWAITING_APPROVAL` gate after Stage 1 and never modifies repository code or launches target execution prior to approval
- [ ] **PLAN-04**: User can inspect the structured Stage 1 audit report (severities, current vs target versions, affected call sites, doc citations) and selectively toggle individual dependency or migration items on/off before approving
- [ ] **PLAN-05**: User can inspect proposed changes in a human-readable side-by-side diff and audit viewer inside the dashboard

### Isolated Docker Sandbox & Characterization Testing

- [ ] **SBOX-01**: System executes legacy and target Python environments inside isolated ephemeral Docker containers provisioned with `uv` (e.g., Python 3.7/3.8 legacy and 3.12+ target) behind a restricted Docker boundary with dropped capabilities and CPU/RAM/PID limits
- [ ] **SBOX-02**: System separates dependency wheel installation from test execution so all test runs execute with `network_mode="none"`
- [ ] **SBOX-03**: System runs existing `pytest`/`unittest` suites inside the sandbox and captures deterministic raw exit codes and JUnit XML pass/fail/skip counts
- [ ] **SBOX-04**: When a repository has no tests or zero runnable coverage, system generates non-invasive characterization/smoke tests and executes them against the *unmodified* legacy code in a legacy Python container before any migration edits
- [ ] **SBOX-05**: System quarantines generated characterization tests in a dedicated labeled directory and flags behavioral divergences between baseline and upgraded sandbox runs

### Stage 2 Hybrid Migration Engine

- [ ] **MIGR-01**: System executes Stage 2 migrations inside a clean ephemeral git worktree with atomic per-layer commits for deterministic rollback and retry
- [ ] **MIGR-02**: System applies deterministic syntax and formatting upgrades (`ruff` `UP` rules, `ruff format`) and lossless `libcst` structural codemods before invoking LLM edits
- [ ] **MIGR-03**: System performs doc-grounded LLM migrations scoped to affected AST chunks and splices edits via `libcst`, validating symbols against target dependencies with `basedpyright`
- [ ] **MIGR-04**: System enforces read-only test boundaries during source migration so the agent cannot weaken, skip, or delete existing test assertions to manufacture passing runs

### Verification Integrity & GitHub PR Delivery

- [ ] **PR-01**: System executes a clean final verification run in a `network_mode="none"` target-Python Docker container after all Stage 2 edits complete
- [ ] **PR-02**: System runs an automated test-integrity diff check verifying existing test assertion counts and surfacing any skipped/deleted tests
- [ ] **PR-03**: System creates a deterministic isolated branch (`crowbar/modernize-<run_id>`) and opens a GitHub Pull Request containing the modernized code, audit summary, and version-pinned doc citations
- [ ] **PR-04**: System populates PR test verification badges (`VERIFIED`, `PARTIAL`, `FAILED`) and result tables strictly from immutable database `SandboxExecution` records without masking failures

## v2 Requirements

Deferred to future release. Tracked but not in current roadmap.

### Automation & Packaging

- **MIGR-V2-01**: Bounded self-healing Docker build & test repair loop (auto-diagnosing missing OS headers / PEP 517 pip flags up to a capped retry count)
- **MIGR-V2-02**: Full clean lockfile regeneration (`uv`/`poetry`/`pdm`) inside the Docker sandbox

### Playbooks & Governance

- **DOCS-V2-01**: Custom internal library playbook editor allowing teams to upload Markdown/YAML migration guides for proprietary SDKs
- **PLAN-V2-01**: Multi-step incremental phased PR campaigns splitting large monolith upgrades into sequential PRs
- **AUDIT-V2-01**: Scheduled background re-audits and CVE/Python-EOL drift alerts for connected repositories

## Out of Scope

Explicitly excluded. Documented to prevent scope creep.

| Feature | Reason |
|---------|--------|
| Non-Python ecosystems (Node/TS, Java, Go) | Python-first in v1 keeps AST/CST codemods, playbooks, and Docker runtime matrix deep and reliable |
| Autonomous direct-to-main auto-merge | Violates Crowbar's mandatory two-stage human approval and PR review safety model |
| Multi-tenant SaaS billing, org SSO, or RBAC | Crowbar v1 is a single-team, self-hosted internal developer tool |
| Fleet-wide simultaneous bulk PR storms | Creates Renovate-style PR review fatigue and risks correlated breakages |
| Full in-browser IDE / arbitrary code editor | Stage 1 plan toggling in the dashboard + GitHub PR line-level review avoids rebuilding VS Code |
| Silent test assertion rewriting to force green runs | Masks real behavioral regressions and breaks verification integrity |
| Arbitrary external HTTP/REST schema negotiation | Out of scope without OpenAPI contracts or live external service credentials |

## Traceability

Which phases cover which requirements. Updated during roadmap creation.

| Requirement | Phase | Status |
|-------------|-------|--------|
| AUTH-01 | Phase 1 | Complete |
| AUTH-02 | Phase 1 | Complete |
| AUTH-03 | Phase 1 | Complete |
| AUTH-04 | Phase 3 | Pending |
| AUDIT-01 | Phase 2 | Pending |
| AUDIT-02 | Phase 2 | Pending |
| AUDIT-03 | Phase 2 | Pending |
| AUDIT-04 | Phase 2 | Pending |
| DOCS-01 | Phase 2 | Pending |
| DOCS-02 | Phase 2 | Pending |
| DOCS-03 | Phase 2 | Pending |
| PLAN-01 | Phase 1 | Complete |
| PLAN-02 | Phase 1 | Complete |
| PLAN-03 | Phase 2 | Pending |
| PLAN-04 | Phase 2 | Pending |
| PLAN-05 | Phase 5 | Pending |
| SBOX-01 | Phase 3 | Pending |
| SBOX-02 | Phase 3 | Pending |
| SBOX-03 | Phase 3 | Pending |
| SBOX-04 | Phase 3 | Pending |
| SBOX-05 | Phase 3 | Pending |
| MIGR-01 | Phase 4 | Pending |
| MIGR-02 | Phase 4 | Pending |
| MIGR-03 | Phase 4 | Pending |
| MIGR-04 | Phase 4 | Pending |
| PR-01 | Phase 5 | Pending |
| PR-02 | Phase 5 | Pending |
| PR-03 | Phase 5 | Pending |
| PR-04 | Phase 5 | Pending |

**Coverage:**
- v1 requirements: 29 total
- Mapped to phases: 29
- Unmapped: 0

---
*Requirements defined: 2026-12-15*
*Last updated: 2026-12-15 after initial definition*
