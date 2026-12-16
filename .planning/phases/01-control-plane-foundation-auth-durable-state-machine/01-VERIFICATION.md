---
phase: 01-control-plane-foundation-auth-durable-state-machine
status: passed
verified: 2026-12-16T23:10:00Z
requirements: [AUTH-01, AUTH-02, AUTH-03, PLAN-01, PLAN-02]
---

# Phase 1 Verification Report

**Phase:** `01-control-plane-foundation-auth-durable-state-machine`
**Goal:** Users can connect public and private GitHub repositories securely from a self-hosted dashboard and trigger durable, restart-safe background runs with live redacted progress streaming.
**Verdict:** **PASS (Automated Gate & Live 6-Service Docker Compose UAT 5/5 Green)**

---

## 1. Success Criteria & Requirement Traceability

| Requirement / Criterion | Evidence (Files & Symbols) | Automated Verification | Status |
|---|---|---|---|
| **AUTH-01** — Connect public/private GitHub repos via OAuth or PAT in self-hosted dashboard | `web/src/app/api/auth/{login,logout,me,github/start,github/callback}/route.ts`, `web/src/app/api/proxy/[...path]/route.ts`, `web/src/lib/{bff-security.ts,bff.ts,api-client.ts}`, `backend/src/crowbar/api/{auth.py,connections.py,repos.py}`, `backend/src/crowbar/services/github_client.py`, `web/src/app/{login,connections,repositories}/page.tsx`, `web/src/components/ConnectRepoDrawer.tsx` | `test_auth_and_connections.py` (3/3 passed), `web/tests/bff.test.ts` (8/8 passed), `tsc --noEmit`, `eslint .`, `next build` | Verified |
| **AUTH-02** — Encrypt tokens at rest; host-side shallow clone pinned to `base_commit_sha` via ephemeral `GIT_ASKPASS` with zero `.git/config` credentials | `backend/src/crowbar/security/crypto.py` (`TokenVault`, `mask_token`), `backend/src/crowbar/services/git_ops.py` (`shallow_clone_with_askpass`, `verify_clean_git_config`, `validate_repo_url`, `validate_branch_name`), `backend/src/crowbar/services/workspace.py` (`WorkspaceManager`) | `test_git_clone_askpass.py` (25/25 passed), `test_secret_scrubber.py` (`TokenVault` rotation/masking passed) | Verified |
| **AUTH-03** — Scrub GitHub tokens, LLM API keys, and credential patterns from persisted logs & live SSE streams | `backend/src/crowbar/security/scrubber.py` (`SecretScrubber`, `ScrubbingLogFilter`), `backend/src/crowbar/services/telemetry.py` (`emit_run_event`), `backend/src/crowbar/orchestrator/tasks.py`, `backend/src/crowbar/main.py` (`scrubbed_exception_handler`) | `test_secret_scrubber.py` (20/20 passed), `test_git_clone_askpass.py::test_failed_private_clone_scrubs_pat_and_cleans_temp_dir`, `test_state_machine_and_recovery.py::test_phase1_pipeline_completes_and_scrubs_failures`, `test_sse_replay.py` | Verified |
| **PLAN-01** — Persist run state & execution logs in PostgreSQL across long-running background jobs & restarts | `backend/src/crowbar/db/{models.py,session.py}`, `backend/src/crowbar/orchestrator/{fsm.py,graph.py,broker.py,tasks.py}`, `backend/alembic/env.py`, `backend/alembic/versions/0001_initial_schema.py`, `compose.yaml` | `alembic heads` (`0001_initial_schema`), `test_health_tracer.py` (6/6 passed), `test_state_machine_and_recovery.py` (10 passed, 1 skipped — live PG test gated by `CROWBAR_TEST_DATABASE_URL`), `docker-compose config --quiet` | Verified (mocked PG/Valkey in unit/integration; live PG test skipped without `CROWBAR_TEST_DATABASE_URL`) |
| **PLAN-02** — View real-time stage progress & streaming logs via SSE and browse historical runs per repository | `backend/src/crowbar/api/runs.py` (`stream_run_events`, `EventSourceResponse`), `backend/src/crowbar/api/repos.py` (`list_repository_runs`), `web/src/app/api/runs/[id]/events/route.ts`, `web/src/hooks/useRunEvents.ts`, `web/src/components/{StageStepper.tsx,LogTerminal.tsx}`, `web/src/app/{repositories/[id],runs,runs/[id]}/page.tsx` | `test_sse_replay.py` (2/2 passed: `Last-Event-ID` replay, overlap deduplication, `: heartbeat`, pagination), `next build`, `tsc --noEmit`, `eslint .` | Verified |

---

## 2. Automated Verification Gate Results (Observed After Final Edit)

| Check | Command | Outcome |
|---|---|---|
| Compose topology validation | `docker-compose -f compose.yaml config --quiet` | **Exit 0** |
| Backend linter | `.\backend\.venv\Scripts\ruff.exe check src tests alembic` | **All checks passed!** |
| Backend test suite | `.\backend\.venv\Scripts\python.exe -m pytest -v` | **66 passed, 1 skipped** (`test_live_postgres_alembic_and_checkpointer_integration` skipped because `CROWBAR_TEST_DATABASE_URL` is unset) |
| Frontend BFF security tests | `npm --prefix web test` (`node --test tests/bff.test.ts`) | **8/8 passed** |
| Frontend TypeScript check | `.\web\node_modules\.bin\tsc.cmd --noEmit` | **Exit 0** |
| Frontend ESLint check | `npm --prefix web run lint` | **Exit 0** |
| Frontend production build | `npm --prefix web run build` | **Exit 0** (all static & dynamic routes compiled) |

---

## 3. Security & ASVS L1 Boundary Check

- **Docker Socket Isolation (`T-01-01`):** `compose.yaml` mounts `/var/run/docker.sock:ro` exclusively into `tecnativa/docker-socket-proxy` on internal network `sandbox-control`, reachable only by `worker` (`web` and `api` have zero socket access; `VOLUMES=0`, `SWARM=0`, `SECRETS=0`, `SYSTEM=0`, `AUTH=0`).
- **Fail-Fast Secrets & Crypto (`T-01-02`, `TokenVault`):** `Settings` in `backend/src/crowbar/config.py` fails startup if `CROWBAR_ENCRYPTION_KEY` or `CROWBAR_JWT_SECRET` is missing outside `CROWBAR_DEV_BYPASS_AUTH=true`. `MultiFernet` encrypts all tokens in `github_connections`.
- **Git Injection & Credential Hygiene (`T-01-06`, `T-01-07`):** `git_ops.py` restricts URLs to `https://github.com/<owner>/<repo>` (plus test-only local path flag), blocks leading-dash branch names, invokes `git -c credential.helper= ... --`, cleans ephemeral `0700` `GIT_ASKPASS` helpers in `finally:`, and asserts zero `@` or raw tokens in `.git/config`.
- **BFF Cookies, CSRF & OAuth (`T-01-11`–`T-01-13`):** `crowbar_session` is `HttpOnly`, `SameSite=Lax`, with `Secure` controlled by `CROWBAR_COOKIE_SECURE`. Mutating proxy routes enforce `Origin`/`Host` + timing-safe `X-Crowbar-CSRF` double-submit, and GitHub OAuth enforces `timingSafeEqual` against `crowbar_oauth_state`.
- **XSS Prevention (`T-01-15`):** `LogTerminal.tsx` and repository/run views render all repository metadata and scrubbed log lines as plain React text nodes with zero `dangerouslySetInnerHTML`.

---

## 4. Live Docker Compose UAT Summary (`01-UAT.md`)

All 5 end-to-end UAT checks passed against the running 6-service Docker Compose stack (`http://localhost:3000`):
1. Root `/` redirect, passphrase `/login`, `HttpOnly` cookie session, and persistent `AppShell` sidebar verified.
2. `/health` confirmed live `postgres: ok`, `valkey: ok`, `workspace_writable: true`, `auth_mode: passphrase`.
3. `/connections` validated GitHub PATs and masked hints without exposing raw tokens.
4. `/repositories` + `ConnectRepoDrawer` onboarded a repository and triggered live run `b8b19433-ebe2-4afe-9968-eacb43050999`.
5. `/runs/[id]` streamed `#001`–`#004` via SSE (`base_commit_sha=89a819c11b2e6450c8402323f75b2b0a491d27ca`), replayed cleanly on refresh without duplicates, and `.git/config` inside `worker` contained zero embedded credentials.

Three real-world container startup issues uncovered during UAT (`backend/Dockerfile` uv binary copy stage, Postgres 18 `/var/lib/postgresql` mount path, and `pg_advisory_lock` around `AsyncPostgresSaver.setup()`) were fixed, tested (`66 passed, 1 skipped` in host pytest; clean cold-start in Docker), and committed (`265cf54`, `17e948f`).
