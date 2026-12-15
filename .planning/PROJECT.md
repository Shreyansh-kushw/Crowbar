# Crowbar

## What This Is

Crowbar is a self-hosted web dashboard and AI agent system for modernizing legacy Python repositories. A developer team connects a public or private GitHub repository, reviews an automated audit of outdated dependencies, deprecated Python runtime/syntax, and breaking SDK/API calls, approves the upgrade plan, and receives a tested GitHub Pull Request backed by live documentation and isolated Docker verification.

## Core Value

Safely turn bit-rotted legacy Python repositories into verified, up-to-date, reviewable GitHub Pull Requests without breaking behavior or hallucinating undocumented APIs.

## Requirements

### Validated

(None yet — ship to validate)

### Active

- [ ] Connect public and private GitHub repositories via OAuth or Personal Access Token (PAT) from a self-hosted web dashboard
- [ ] Explore repository structure, dependency manifests (`requirements.txt`, `pyproject.toml`, `poetry.lock`, `setup.py`), Python version targets, and source AST/imports
- [ ] Flag outdated PyPI dependencies, deprecated Python runtime versions/syntax (e.g., Python 3.7/3.8 → 3.12+ idioms and stdlib changes), and breaking third-party SDK/API calls
- [ ] Ground upgrade plans and code transformations in hybrid documentation lookup (live PyPI/official docs/web search plus curated migration playbooks for major Python libraries)
- [ ] Present a structured audit report and upgrade plan in the dashboard for human approval before modifying code
- [ ] Apply dependency, Python syntax, and API/SDK migrations on an isolated branch after plan approval
- [ ] Execute existing test suites in an isolated Docker sandbox, and auto-generate characterization/smoke tests when a repository has no tests
- [ ] Open a GitHub Pull Request containing modernized code, audit summary, and Docker test verification results

### Out of Scope

- Non-Python ecosystems (Node/TypeScript, Java, Go, etc.) — Python-first in v1 to keep AST analysis, doc playbooks, and Docker sandboxing reliable
- Multi-tenant SaaS billing, org management, or hosted public cloud — v1 is a single-team self-hosted internal developer tool
- Fully autonomous direct-to-main merges — two-stage human approval and PR review are mandatory safety boundaries
- Arbitrary external REST endpoint schema negotiation — focus is Python dependencies, Python runtime/stdlib syntax, and Python SDK/library API migrations

## Context

- **Target users:** An internal engineering team maintaining legacy or bit-rotted Python services (old Python 3.7/3.8 codebases, stale dependency manifests, deprecated frameworks/SDKs).
- **Workflow model:** Two-stage human-in-the-loop execution — Stage 1 explores, audits, and proposes an upgrade plan; Stage 2 runs after explicit approval to transform code, verify in Docker, and open a PR.
- **Testing reality:** Legacy repositories frequently have broken local environments or zero automated tests, requiring isolated Docker execution and characterization/smoke test generation without faking passes.
- **Stack posture:** No fixed implementation stack yet; architecture, agent orchestration, sandboxing runtime, and LLM/tooling choices will be evaluated during domain research.

## Constraints

- **Safety & Isolation**: Untrusted or broken legacy code and tests must execute inside an isolated Docker sandbox, never directly on the host server.
- **Verification Integrity**: Test results reported to the user and attached to PRs must reflect real sandbox execution; failures must be surfaced transparently rather than masked.
- **Documentation Grounding**: Code and API upgrades must cite live PyPI/official docs or curated migration guides rather than relying solely on stale model memory.
- **Self-Hosted Simplicity**: Deployable for a single internal team without SaaS multi-tenancy overhead.

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Python-first v1 scope | Deep AST, stdlib, PyPI, and Docker sandbox support is more reliable when focused on one ecosystem first | — Pending |
| Two-stage approval workflow | Auditing and presenting an upgrade plan before editing prevents unwanted large-scale diffs | — Pending |
| Hybrid documentation strategy | Combines live PyPI/docs/web lookup for long-tail packages with curated guides for high-churn libraries | — Pending |
| Isolated Docker test runner + characterization test generation | Handles broken environments safely and establishes baseline behavior when legacy repos lack tests | — Pending |
| GitHub OAuth/PAT + PR delivery | Fits existing team code-review workflow for both public and private repos | — Pending |

## Evolution

This document evolves at phase transitions and milestone boundaries.

**After each phase transition** (via `/gsd-transition`):
1. Requirements invalidated? → Move to Out of Scope with reason
2. Requirements validated? → Move to Validated with phase reference
3. New requirements emerged? → Add to Active
4. Decisions to log? → Add to Key Decisions
5. "What This Is" still accurate? → Update if drifted

**After each milestone** (via `/gsd-complete-milestone`):
1. Full review of all sections
2. Core Value check — still the right priority?
3. Audit Out of Scope — reasons still valid?
4. Update Context with current state

---
*Last updated: 2026-12-15 after initialization*
