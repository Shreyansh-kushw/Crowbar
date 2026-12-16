---
phase: 01-control-plane-foundation-auth-durable-state-machine
plan: 06
subsystem: web-proxy-and-shell
tags: [nextjs, bff, sse-proxy, react-query, tailwind-v4, ui-shell]
requires:
  - phase: 01-05
    provides: Next.js 16 scaffold, Tailwind v4 CSS, bff-security.ts, and /api/auth/*
provides:
  - Browser bffFetch client injecting X-Crowbar-CSRF on mutating requests
  - BFF /api/auth/me, authenticated /api/proxy/[...path], and unbuffered /api/runs/[id]/events SSE proxy
  - Persistent AppShell sidebar navigation and React Query QueryProvider
  - /login (passphrase, optional GitHub OAuth, dev-bypass) and /health (wired via /api/proxy/health -> /api/v1/health)
affects: [01-07, phase-02, phase-05]
tech-stack:
  added: []
  patterns: [unbuffered-sse-proxy, server-side-bearer-injection, react-query-provider, appshell-sidebar]
key-files:
  created:
    - web/components.json
    - web/src/lib/api-client.ts
    - web/src/app/api/auth/me/route.ts
    - web/src/app/api/proxy/[...path]/route.ts
    - web/src/app/api/runs/[id]/events/route.ts
    - web/src/components/AppShell.tsx
    - web/src/app/layout.tsx
    - web/src/app/login/page.tsx
    - web/src/app/health/page.tsx
  modified: []
key-decisions:
  - "Exported QueryProvider from AppShell.tsx so layout.tsx remains a clean Server Component exporting metadata."
  - "Moved unauthenticated redirect handling into AppShell useEffect via Next.js router.push('/login') so bffFetch stays warning-free under eslint-config-next."
patterns-established:
  - "BFF Proxy Boundary: /api/proxy/[...path] reads HttpOnly crowbar_session and injects Authorization: Bearer server-side."
  - "SSE Anti-Buffering: /api/runs/[id]/events forwards Last-Event-ID and cancels upstream reader on request.signal abort."
requirements-completed: [AUTH-01, PLAN-02]
duration: 10min
completed: 2026-12-16
---

# Phase 1 Plan 06: BFF Proxy Routes & Dashboard Shell Summary

**Implemented `/api/auth/me`, `/api/proxy/[...path]`, unbuffered `/api/runs/[id]/events` SSE proxy, `bffFetch`, `AppShell` navigation sidebar, `/login`, and `/health`.**

## Accomplishments
- Created `web/src/lib/api-client.ts` (`bffFetch`, `ApiError`) and BFF Route Handlers `/api/auth/me`, `/api/proxy/[...path]` (enforcing `verifyCsrfAndOrigin` on mutating verbs), and `/api/runs/[id]/events` (`ReadableStream`, `Last-Event-ID`, `X-Accel-Buffering: no`).
- Created `web/components.json` (Tailwind v4), `AppShell.tsx` (`QueryProvider` + persistent sidebar + auth-mode badge + Sign Out), `layout.tsx`, `login/page.tsx`, and `health/page.tsx` (polling `/api/proxy/health`).

## Verification
- `.\web\node_modules\.bin\tsc.cmd --noEmit` -> **passed (exit 0)**
- `npm --prefix web run lint` -> **passed (0 errors, 0 warnings)**
- `npm --prefix web test` -> **8/8 passed**
