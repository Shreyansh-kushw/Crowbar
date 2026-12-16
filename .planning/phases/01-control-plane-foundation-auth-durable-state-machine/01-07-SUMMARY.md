---
phase: 01-control-plane-foundation-auth-durable-state-machine
plan: 07
subsystem: dashboard-ui-and-sse
tags: [nextjs, react-query, tailwind-v4, sse, event-source, ui]
requires:
  - phase: 01-04
    provides: FastAPI /api/v1/{connections,repos,runs} and EventSourceResponse SSE stream
  - phase: 01-06
    provides: bffFetch, BFF /api/proxy & SSE proxy, AppShell, /login, /health
provides:
  - Connections/PAT Vault UI (connections/page.tsx) displaying masked hints and scopes only
  - Repositories list + ConnectRepoDrawer (remote GitHub repo picker and manual URL/branch onboarding)
  - Repository detail page with Trigger Run (optional branch override) and paginated Run History table
  - Global Runs view (runs/page.tsx) and Run Detail page (runs/[id]/page.tsx) with StageStepper and live redacted SSE LogTerminal
  - useRunEvents EventSource hook with monotonic seq deduplication and reconnect state tracking
affects: [phase-02, phase-05]
tech-stack:
  added: []
  patterns: [eventsource-seq-dedup, escaped-react-text-log-rendering, paginated-run-history]
key-files:
  created:
    - web/src/app/connections/page.tsx
    - web/src/components/ConnectRepoDrawer.tsx
    - web/src/app/repositories/page.tsx
    - web/src/app/repositories/[id]/page.tsx
    - web/src/app/runs/page.tsx
    - web/src/hooks/useRunEvents.ts
    - web/src/components/StageStepper.tsx
    - web/src/components/LogTerminal.tsx
    - web/src/app/runs/[id]/page.tsx
  modified:
    - web/tsconfig.json
key-decisions:
  - "useRunEvents tracks highestSeq in a ref and subscribes to all named SSE events (`stage_changed`, `clone_completed`, `run_completed`, `run_failed`, `run_resumed`, `run_requeued`, `log`, `message`) so reconnects never duplicate lines."
  - "LogTerminal renders all repository names, stages, and scrubbed messages strictly as React text nodes without dangerouslySetInnerHTML."
patterns-established:
  - "StageStepper distinguishes active Phase 1 stages (`QUEUED`, `CLONING`, `AUDITING`, `COMPLETED`) from upcoming Phase 2–5 stages cleanly."
requirements-completed: [AUTH-01, PLAN-02]
duration: 15min
completed: 2026-12-16
---

# Phase 1 Plan 07: Dashboard Feature Views, SSE LogTerminal & Phase 1 Gate Summary

**Implemented Connections/PAT Vault, Repositories list + ConnectRepoDrawer, Repository detail + paginated Run History, Run detail (`StageStepper` + live redacted `LogTerminal`), and passed the Phase 1 automated verification gate.**

## Accomplishments
- Created `connections/page.tsx` for managing GitHub OAuth status and encrypted PATs (showing only `token_hint`, `github_login`, `scopes`, and `verified_at`, plus Re-verify and Delete actions).
- Created `ConnectRepoDrawer.tsx` and `repositories/page.tsx` supporting both authenticated GitHub repo picker (`/api/proxy/repos/github/{id}`) and manual public/private `owner/repo` URL + default branch onboarding.
- Created `repositories/[id]/page.tsx` and `runs/page.tsx` with Trigger Run (optional branch override) and paginated Run History table.
- Created `hooks/useRunEvents.ts`, `components/StageStepper.tsx`, `components/LogTerminal.tsx`, and `app/runs/[id]/page.tsx` for live redacted SSE streaming, `Restart-Resumed` badge display, auto-scroll, level filtering, and log copying.

## Verification
- `docker-compose -f compose.yaml config --quiet` -> **exited 0**
- `.\backend\.venv\Scripts\ruff.exe check src tests alembic` -> **All checks passed!**
- `.\backend\.venv\Scripts\python.exe -m pytest -v` -> **66 passed, 1 skipped** (`test_live_postgres_alembic_and_checkpointer_integration` skipped because `CROWBAR_TEST_DATABASE_URL` is unset in this environment)
- `.\web\node_modules\.bin\tsc.cmd --noEmit` -> **exited 0**
- `npm --prefix web run lint` -> **exited 0**
- `npm --prefix web test` (`node --test tests/bff.test.ts`) -> **8/8 passed**
- `npm --prefix web run build` (`next build`) -> **exited 0** (all routes compiled cleanly)

## Pending Human Check
- End-of-phase live Docker Compose browser check (`docker compose up --build` against live PostgreSQL + Valkey + worker restart) remains pending because the local Docker daemon is stopped in this environment.
