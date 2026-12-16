---
phase: "2"
slug: "stage-1-static-audit-hybrid-docs-grounding-approval-gate"
# status lifecycle: draft (seeded by plan-phase) → validated (set by validate-phase §6)
# audit-milestone §5.5 distinguishes NOT-VALIDATED (draft) from PARTIAL (validated + nyquist_compliant: false) (#2117)
status: draft
nyquist_compliant: false
wave_0_complete: false
created: "2026-12-17"
---

# Phase 2 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | Backend: pytest `9.2.0` + pytest-asyncio (`asyncio_mode = "auto"`); Frontend: Node test runner (`node --test tests/bff.test.ts`, Node 24.12.0) |
| **Config file** | `backend/pyproject.toml` (`[tool.pytest.ini_options]`, lines 39-42); web has no separate test config |
| **Quick run command** | Backend: `uv run --directory backend pytest -q <new_test_file> -x`; Frontend: `npm --prefix web test` |
| **Full suite command** | `uv run --directory backend pytest -q` + `npm --prefix web run lint && npm --prefix web test && cd web && npx tsc --noEmit && npm run build` |
| **Estimated runtime** | ~5-10 seconds backend (baseline 66 passed / 1 skipped in ~3.5s); web lint+test+typecheck+build adds ~1-2 min |

---

## Sampling Rate

- **After every task commit:** Run the targeted new test file (`uv run --directory backend pytest -q tests/test_<area>.py -x`; `npm --prefix web test` for UI logic changes)
- **After every plan wave:** Run `uv run --directory backend pytest -q` + `npm --prefix web run lint && npm --prefix web test && cd web && npx tsc --noEmit`
- **Before `/gsd-verify-work`:** Full suite must be green (existing 66 + new tests, web lint/test/typecheck/build)
- **Max feedback latency:** 30 seconds per task; ~120 seconds per wave

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| TBD | — | — | AUDIT-01..04, DOCS-01..03, PLAN-03, PLAN-04 | T-2-NN / — | Populated by planner per task | unit/API/UI | `{command}` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `backend/tests/test_audit_manifests.py` — covers AUDIT-01 (manifest parsers, grouping, conflicts, unknown findings, static non-execution)
- [ ] `backend/tests/test_runtime_inference.py` — covers AUDIT-02 (all D-01 signals/precedence)
- [ ] `backend/tests/test_syntax_and_stdlib.py` — covers AUDIT-02 (Ruff/vermin adapters + Python 3.12 removal AST checks, target recompute)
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
- [ ] `web/src/lib/plan-selection.ts` + `web/tests/plan-selection.test.ts` — cascade-off/override/defaults/preflight/filter logic
- [ ] New runtime dependencies in `backend/pyproject.toml` + `uv.lock` refresh (vermin, pip-audit, packaging, pyyaml, mcp, tavily-python, ruff moved to runtime)
- [ ] Migration `0002_...` + model tests/fixtures (offline SQL compilation or Compose UAT)

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Two-tab run detail UI, attention badge, tiered audit/plan review, toggle/cascade UX, read-only approved snapshot | PLAN-04 (D-20..D-22) | No React component test runner installed; behavior is visual/interactive | Open `/runs/[id]` for an `AWAITING_APPROVAL` run; verify tabs, badge, tier sections, toggles, cascade-off warning, blocker acknowledgement, 409 reload on stale revision, post-approval read-only snapshot |
| Live Compose migration + durable park/resume round-trip | PLAN-03 (D-12) | Docker daemon unavailable during research; requires the 6-service stack | Run the canary repo through audit → approval → confirm `PREPARING_SANDBOX` park survives a worker restart without re-enqueue |

*If none: "All phase behaviors have automated verification."*

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 30s per task
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
