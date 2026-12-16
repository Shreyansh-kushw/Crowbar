---
phase: 01-control-plane-foundation-auth-durable-state-machine
plan: 05
subsystem: web-bff-auth
tags: [nextjs, react, tailwindcss, bff, csrf, oauth, node-test]
requires:
  - phase: 01-01
    provides: Compose web service environment and approved npm packages
provides:
  - Next.js 16.5.1 standalone scaffold with Tailwind CSS v4 (postcss.config.mjs) and ESLint flat config
  - Root / -> /repositories redirect in next.config.ts
  - Pure testable BFF security helpers (bff-security.ts) and Node test suite (web/tests/bff.test.ts)
  - BFF auth Route Handlers (/api/auth/login, /api/auth/logout, /api/auth/github/start, /api/auth/github/callback)
affects: [01-06, 01-07, phase-02, phase-05]
tech-stack:
  added: [next@16.5.1, react@19.3.1, tailwindcss@^4.3.5, "@tailwindcss/postcss@^4.3.5", "@tanstack/react-query@^5.108.7", lucide-react@^1.91.0]
  patterns: [nextjs-16-async-cookies-headers, double-submit-csrf-origin, timing-safe-oauth-state, httponly-session-cookie]
key-files:
  created:
    - web/package.json
    - web/package-lock.json
    - web/tsconfig.json
    - web/next.config.ts
    - web/postcss.config.mjs
    - web/eslint.config.mjs
    - web/Dockerfile
    - web/src/app/globals.css
    - web/src/lib/bff-security.ts
    - web/src/lib/bff.ts
    - web/tests/bff.test.ts
    - web/src/app/api/auth/login/route.ts
    - web/src/app/api/auth/logout/route.ts
    - web/src/app/api/auth/github/start/route.ts
    - web/src/app/api/auth/github/callback/route.ts
  modified: []
key-decisions:
  - "Extracted pure Node-compatible security helpers into bff-security.ts so node --test runs natively without Next.js runtime."
  - "Configured allowImportingTsExtensions in tsconfig.json so .ts imports work across both Node 24 native test runner and Next.js tsc."
patterns-established:
  - "Cookie Flags: crowbar_session is HttpOnly + SameSite=Lax with Secure driven by CROWBAR_COOKIE_SECURE."
  - "OAuth Login CSRF: /api/auth/github/start binds CSPRNG state into HttpOnly cookie verified via timingSafeEqual in /callback."
requirements-completed: [AUTH-01]
duration: 15min
completed: 2026-12-16
---

# Phase 1 Plan 05: Next.js 16 Scaffold & BFF Auth Core Summary

**Scaffolded the Next.js 16.5.1 + React 19.3.1 + Tailwind CSS v4 standalone frontend, implemented timing-safe CSRF/Origin/OAuth BFF security helpers (`bff-security.ts` + `bff.ts`), and wired `/api/auth/{login,logout,github/start,github/callback}`.**

## Accomplishments
- Installed 369 npm packages (`next@16.5.1`, `react@19.3.1`, `@tanstack/react-query`, `tailwindcss@^4.3.5`, `@tailwindcss/postcss`, `eslint-config-next`) and created `Dockerfile`, `postcss.config.mjs`, `eslint.config.mjs`, `next.config.ts` (`output: "standalone"`, `/` -> `/repositories` redirect), and `globals.css`.
- Implemented `bff-security.ts` + `bff.ts` covering `verifyCsrfTokens`, `verifyRequestOrigin`, `verifyOAuthState`, `buildSessionCookieOptions`, and `buildSseProxyHeaders`.
- Implemented all `/api/auth/*` Route Handlers keeping JWTs and GitHub tokens strictly server-side (`HttpOnly` cookies).

## Verification
- `npm --prefix web test` (`node --test tests/bff.test.ts`) -> **8/8 passed**
- `.\web\node_modules\.bin\tsc.cmd --noEmit` -> **passed (exit 0)**
- `npm --prefix web run lint` -> **passed (exit 0)**
