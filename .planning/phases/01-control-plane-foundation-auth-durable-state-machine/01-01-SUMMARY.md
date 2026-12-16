---
phase: 01-control-plane-foundation-auth-durable-state-machine
plan: 01
subsystem: infra-control-plane
tags: [docker-compose, uv, fastapi, pydantic-settings, health-tracer, python-3.14]
requires: []
provides:
  - 6-service self-hosted Docker Compose topology with isolated sandbox-control network
  - uv-managed Python 3.14 backend package and frozen lockfile (91 packages)
  - Fail-fast Pydantic v2 Settings with dual SQLAlchemy/psycopg DSNs
  - FastAPI /health and /api/v1/health readiness tracer endpoints
  - Wave 1 pytest harness and fixtures
affects: [01-02, 01-03, 01-04, 01-05, 01-06, 01-07]
tech-stack:
  added:
    - fastapi==0.168.1
    - pydantic==2.14.4
    - pydantic-settings==2.16.4
    - uvicorn==0.57.0
    - langgraph==1.3.3
    - langgraph-checkpoint-postgres==3.3.0
    - sqlalchemy==2.1.10
    - alembic==1.20.1
    - psycopg==3.3.10
    - psycopg-pool==3.3.4
    - taskiq==0.13.0
    - taskiq-redis==1.2.4
    - taskiq-fastapi==0.5.0
    - httpx==0.29.0
    - cryptography==51.0.1
    - pyjwt==2.15.1
    - githubkit==0.18.0
    - pytest==9.2.0
    - pytest-asyncio==1.5.0
    - ruff==0.17.7
  patterns:
    - Fail-fast startup secret validation with explicit dev_bypass fallback
    - Dual DSN separation (postgresql+psycopg:// vs postgresql://)
    - Isolated sandbox-control internal network for docker-socket-proxy
key-files:
  created:
    - compose.yaml
    - .env.example
    - backend/pyproject.toml
    - backend/uv.lock
    - backend/Dockerfile
    - backend/src/crowbar/__init__.py
    - backend/src/crowbar/config.py
    - backend/src/crowbar/main.py
    - backend/tests/conftest.py
    - backend/tests/test_health_tracer.py
  modified: []
decisions:
  - "Used ghcr.io/astral-sh/uv:0.10.2-python3.14-bookworm-slim in backend/Dockerfile to match installed uv 0.10.2 binary; omitted Wave 2 alembic COPY globs until alembic/ is added in 01-02."
  - "Kept all plan lower bounds in backend/pyproject.toml intact (no PyPI version adjustments required; uv lock resolved 91 packages cleanly)."
  - "Caught specific (psycopg.Error, OSError, TimeoutError) exceptions in readiness probes so /health and /api/v1/health degrade cleanly without blind except Exception."
metrics:
  duration: ~5m
  completed_date: "2026-12-16"
status: complete
actuals:
  tokens: 6140
  tasks: 3
  commits: 0
plan_head_before: ac761ddf7482051b741ffda080544cace78b9a38
plan_head_after: ac761ddf7482051b741ffda080544cace78b9a38
---

# Phase 01 Plan 01: Walking Skeleton Infrastructure & Health Tracer Summary

**Six-service self-hosted Docker Compose topology, `uv`-locked Python 3.14 control-plane package, fail-fast `Settings`, and `/health` + `/api/v1/health` readiness tracer endpoints.**

## Tasks Completed

| Task | Name | Status | Notes |
|------|------|--------|-------|
| 1 | Package Legitimacy Gate — Verify Phase 1 PyPI & npm registries | Approved | Explicit user approval before execution |
| 2 | Walking Skeleton 6-service Compose topology, `.env.example` & `uv` backend lockfile | Complete | Created `compose.yaml`, `.env.example`, `backend/pyproject.toml`, `backend/uv.lock`, `backend/Dockerfile` |
| 3 | Fail-fast config, FastAPI `/health` + `/api/v1/health` tracer & Wave 1 pytest harness | Complete | Created `crowbar/__init__.py`, `config.py`, `main.py`, `tests/conftest.py`, `tests/test_health_tracer.py` |

## Version Resolution & Dockerfile Notes

- All `>=` lower bounds in `backend/pyproject.toml` resolved on PyPI without modification (`uv lock --directory backend` resolved **91 packages**, `uv sync --directory backend --frozen` installed **89 packages** cleanly on CPython `3.14.8`).
- Key resolved versions: `fastapi==0.168.1`, `pydantic==2.14.4`, `pydantic-settings==2.16.4`, `uvicorn==0.57.0`, `langgraph==1.3.3`, `langgraph-checkpoint-postgres==3.3.0`, `sqlalchemy==2.1.10`, `alembic==1.20.1`, `psycopg==3.3.10`, `psycopg-pool==3.3.4`, `taskiq==0.13.0`, `taskiq-redis==1.2.4`, `taskiq-fastapi==0.5.0`, `httpx==0.29.0`, `cryptography==51.0.1`, `pyjwt==2.15.1`, `githubkit==0.18.0`, `pytest==9.2.0`, `pytest-asyncio==1.5.0`, `ruff==0.17.7`.
- `backend/Dockerfile` uses `ghcr.io/astral-sh/uv:0.10.2-python3.14-bookworm-slim` matching the host `uv 0.10.2` toolchain, and copies only `pyproject.toml`, `uv.lock`, and `src/` in Wave 1 (Wave 2 Plan `01-02` will add `alembic.ini` and `alembic/`).

## Verification Results

- **Compose validation:**
  - `docker compose config --quiet` inside the sandbox failed to load CLI plugins because `C:\Users\shrey\.docker\config.json` returned `Access is denied`.
  - `docker-compose config --quiet` (the Docker Compose v2 binary directly on PATH) succeeded with exit code `0`.
- **Backend test suite:**
  - `uv run --directory backend pytest ...` inside the sandbox failed with `Access is denied` when `uv` probed `C:\Users\shrey\Documents\pyproject.toml` above the workspace root.
  - `.\backend\.venv\Scripts\python.exe -m pytest backend\tests\test_health_tracer.py -v` passed **6/6 tests in 2.06s**:
    - `test_settings_fails_fast_when_secrets_missing` PASSED
    - `test_settings_dev_bypass_provides_fallback_with_warning` PASSED
    - `test_settings_dual_dsn_properties_and_auth_modes` PASSED
    - `test_health_tracer_endpoints_return_structured_json_without_secrets[/health]` PASSED
    - `test_health_tracer_endpoints_return_structured_json_without_secrets[/api/v1/health]` PASSED
    - `test_lifespan_fails_fast_without_secrets` PASSED
- **Linter:**
  - `.\backend\.venv\Scripts\ruff.exe check --config backend\pyproject.toml backend\src backend\tests` passed (`All checks passed!`).

## Git Status Note

- `git add compose.yaml` failed in the sandbox with `fatal: Unable to create 'C:/Users/shrey/Documents/Crowbar/.git/index.lock': Permission denied`. All Plan `01-01` artifacts are written cleanly to disk and currently remain uncommitted in the working tree (`commits: 0`, `HEAD` unchanged at `ac761ddf7482051b741ffda080544cace78b9a38`).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Used `uv:0.10.2-python3.14-bookworm-slim` and Wave-1-safe `COPY` in `backend/Dockerfile`**
- **Found during:** Task 2
- **Issue:** Host toolchain has `uv 0.10.2`, and `alembic/` does not exist until Plan `01-02`.
- **Fix:** Pinned `ghcr.io/astral-sh/uv:0.10.2-python3.14-bookworm-slim` and restricted `COPY` to `pyproject.toml`, `uv.lock`, and `src/`.
- **Files modified:** `backend/Dockerfile`

**2. [Rule 1 - Quality] Set explicit `asyncio_default_fixture_loop_scope = "function"` and `known-first-party = ["crowbar"]` in `backend/pyproject.toml`, and narrowed readiness probe exception handling**
- **Found during:** Task 3
- **Issue:** `pytest-asyncio` emitted a deprecation warning without `asyncio_default_fixture_loop_scope`, and `ruff check` flagged blind `except Exception` (`BLE001`) in `main.py` plus first-party import sorting (`I001`).
- **Fix:** Added `asyncio_default_fixture_loop_scope = "function"` and `[tool.ruff.lint.isort] known-first-party = ["crowbar"]` to `backend/pyproject.toml`, and narrowed health probes in `backend/src/crowbar/main.py` to `(psycopg.Error, OSError, TimeoutError)` and `(OSError, TimeoutError)`.
- **Files modified:** `backend/pyproject.toml`, `backend/src/crowbar/main.py`

## Known Stubs

None.

## Self-Check: PASSED

- Verified all 10 Plan `01-01` files exist on disk (`compose.yaml`, `.env.example`, `backend/pyproject.toml`, `backend/uv.lock`, `backend/Dockerfile`, `backend/src/crowbar/__init__.py`, `backend/src/crowbar/config.py`, `backend/src/crowbar/main.py`, `backend/tests/conftest.py`, `backend/tests/test_health_tracer.py`).
- Verified `docker-compose config --quiet`, `pytest` (6/6 passed), and `ruff check` all pass after final edits.
