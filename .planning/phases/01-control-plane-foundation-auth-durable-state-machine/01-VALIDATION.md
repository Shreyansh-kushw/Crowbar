---
phase: 1
slug: control-plane-foundation-auth-durable-state-machine
status: verified_automated
nyquist_compliant: true
wave_0_complete: true
created: 2026-12-15
---

# Phase 1 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Backend Framework** | `pytest >= 9.2.0` + `pytest-asyncio` + `httpx.AsyncClient` (`ASGITransport`) |
| **Frontend Test & Checks** | Node built-in test runner (`node --test tests/*.test.ts`), TypeScript (`npm --prefix web exec tsc -- --noEmit`), ESLint (`npm --prefix web run lint`), Next.js build (`npm --prefix web run build`) |
| **Config files** | `backend/pyproject.toml` (`[tool.pytest.ini_options]`, `asyncio_mode = "auto"`), `web/package.json`, `web/eslint.config.mjs`, `compose.yaml` |
| **Quick run command** | `uv run --directory backend pytest -q` |
| **Full suite command** | `uv run --directory backend pytest -v && npm --prefix web test && npm --prefix web exec tsc -- --noEmit && npm --prefix web run lint && npm --prefix web run build && docker compose config --quiet` |
| **Estimated runtime** | ~25 seconds (unit/ASGI + BFF/TSC/lint) / ~60 seconds including `next build` |

---

## Sampling Rate

- **After every task commit:** Run `uv run --directory backend pytest -q` (backend tasks) or `npm --prefix web test && npm --prefix web exec tsc -- --noEmit` (frontend tasks).
- **After every plan wave:** Run full backend suite + frontend `test` / `tsc` / `lint`.
- **Before `/gsd-verify-work`:** Full suite + `npm --prefix web run build` + `docker compose config --quiet` must be green.
- **Max feedback latency:** 60 seconds.

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------|-------------------|-------------|--------|
| 01-01-01 | 01-01 | 1 | PLAN-01 | T-01-SC | blocking-human | Human verification of PyPI/npm registries | N/A | ✅ green |
| 01-01-02 | 01-01 | 1 | PLAN-01 | T-01-01, T-01-03 | smoke | `docker-compose -f compose.yaml config --quiet` | ✅ | ✅ green |
| 01-01-03 | 01-01 | 1 | PLAN-01 | T-01-02 | unit + ASGI | `.\backend\.venv\Scripts\python.exe -m pytest backend\tests\test_health_tracer.py -v` | ✅ | ✅ green |
| 01-02-01..03 | 01-02 | 2 | PLAN-01 | T-01-04, T-01-05 | unit + integration | `Push-Location backend; .\.venv\Scripts\alembic.exe heads; .\.venv\Scripts\python.exe -m pytest tests\test_state_machine_and_recovery.py -v` | ✅ | ✅ green (live PG test skipped: no `CROWBAR_TEST_DATABASE_URL`) |
| 01-03-01 | 01-03 | 2 | AUTH-03 | T-01-07 | unit + regression | `.\backend\.venv\Scripts\python.exe -m pytest backend\tests\test_secret_scrubber.py -v` | ✅ | ✅ green |
| 01-03-02 | 01-03 | 2 | AUTH-02 | T-01-06, T-01-07 | integration | `.\backend\.venv\Scripts\python.exe -m pytest backend\tests\test_git_clone_askpass.py -v` | ✅ | ✅ green |
| 01-04-01 | 01-04 | 3 | AUTH-01 | T-01-08, T-01-09 | unit + API integration | `.\backend\.venv\Scripts\python.exe -m pytest backend\tests\test_auth_and_connections.py -v` | ✅ | ✅ green |
| 01-04-02 | 01-04 | 3 | AUTH-03, PLAN-02 | T-01-09, T-01-10 | integration | `.\backend\.venv\Scripts\python.exe -m pytest backend\tests\test_sse_replay.py -v` | ✅ | ✅ green |
| 01-04-03 | 01-04 | 3 | PLAN-01 | T-01-09, T-01-10 | integration | `.\backend\.venv\Scripts\python.exe -m pytest backend\tests\test_state_machine_and_recovery.py -v` | ✅ | ✅ green |
| 01-05-01..03 | 01-05 | 2 | AUTH-01 | T-01-11, T-01-12 | unit (`node --test`) + typecheck + lint | `npm --prefix web test; .\web\node_modules\.bin\tsc.cmd --noEmit; npm --prefix web run lint` | ✅ | ✅ green |
| 01-06-01..02 | 01-06 | 3 | AUTH-01, PLAN-02 | T-01-13, T-01-14 | typecheck + lint | `.\web\node_modules\.bin\tsc.cmd --noEmit; npm --prefix web run lint` | ✅ | ✅ green |
| 01-07-01..02 | 01-07 | 4 | AUTH-01, PLAN-02 | T-01-15, T-01-16 | full phase gate | `.\backend\.venv\Scripts\python.exe -m pytest -v; npm --prefix web test; .\web\node_modules\.bin\tsc.cmd --noEmit; npm --prefix web run lint; npm --prefix web run build; docker-compose config --quiet` | ✅ | ✅ green |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [x] `backend/pyproject.toml` + `backend/tests/conftest.py` — created in `01-01` (with `scrubber` fixture added in `01-03`)
- [x] `backend/tests/test_health_tracer.py` — created in `01-01` (`PLAN-01`)
- [x] `backend/tests/test_state_machine_and_recovery.py` — created in `01-02`, extended in `01-04` (`PLAN-01`)
- [x] `backend/tests/test_secret_scrubber.py` — created in `01-03` (`AUTH-03`)
- [x] `backend/tests/test_git_clone_askpass.py` — created in `01-03` (`AUTH-02`)
- [x] `backend/tests/test_auth_and_connections.py` — created in `01-04` (`AUTH-01`)
- [x] `backend/tests/test_sse_replay.py` — created in `01-04` (`PLAN-02`)
- [x] `web/tests/bff.test.ts` — created in `01-05` (`AUTH-01`, `PLAN-02`)

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Visual layout, sidebar navigation, OAuth browser redirect, and mid-run worker restart badge in live browser | AUTH-01, PLAN-02 | End-to-end live browser `EventSource` + Compose container restart UI check (`human_verify_mode: end-of-phase`) | Start `docker compose up --build`, log in at `http://localhost:3000/login`, connect a repo, trigger a run, restart `worker` mid-run, and confirm `Restart-Resumed` badge and deduplicated SSE logs in `LogTerminal`. |

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Feedback latency < 60s
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** automated suite green (pending live Docker Compose human UAT)
