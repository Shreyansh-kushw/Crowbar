<!-- GSD:project-start source:PROJECT.md -->

## Project

**Crowbar**

Crowbar is a self-hosted web dashboard and AI agent system for modernizing legacy Python repositories. A developer team connects a public or private GitHub repository, reviews an automated audit of outdated dependencies, deprecated Python runtime/syntax, and breaking SDK/API calls, approves the upgrade plan, and receives a tested GitHub Pull Request backed by live documentation and isolated Docker verification.

**Core Value:** Safely turn bit-rotted legacy Python repositories into verified, up-to-date, reviewable GitHub Pull Requests without breaking behavior or hallucinating undocumented APIs.

### Constraints

- **Safety & Isolation**: Untrusted or broken legacy code and tests must execute inside an isolated Docker sandbox, never directly on the host server.
- **Verification Integrity**: Test results reported to the user and attached to PRs must reflect real sandbox execution; failures must be surfaced transparently rather than masked.
- **Documentation Grounding**: Code and API upgrades must cite live PyPI/official docs or curated migration guides rather than relying solely on stale model memory.
- **Self-Hosted Simplicity**: Deployable for a single internal team without SaaS multi-tenancy overhead.

<!-- GSD:project-end -->

<!-- GSD:stack-start source:research/STACK.md -->

## Technology Stack

## Recommended Stack

### Core Technologies

| Technology | Version | Purpose | Why Recommended | Confidence |
|------------|---------|---------|-----------------|------------|
| **Python (Control Plane)** | `3.14.11` | Backend API, agent runtime, AST/codemod engine | Mature bugfix-maintenance series with universal C-extension wheel availability (`libcst`, `psycopg`, `pydantic-core`). Keeps Crowbar's host server stable while Docker sandboxes run any legacy/target Python (`3.7`–`3.15`). | HIGH |
| **FastAPI** | `0.168.0` | Async backend REST & SSE streaming API | Native Pydantic v2 validation, dependency injection, and built-in `fastapi.sse` (`EventSourceResponse`) for streaming real-time agent progress and Docker test logs without extra SSE middleware. | HIGH |
| **Next.js + React + TypeScript** | `16.5.1` / `19.3.1` | Self-hosted web dashboard & BFF proxy | App Router with `output: "standalone"` deploys cleanly in Docker Compose. Acts as a Backend-for-Frontend (BFF) so GitHub OAuth tokens/PATs stay in encrypted server sessions rather than browser `localStorage`. | HIGH |
| **LangGraph** | `1.3.2` | Durable multi-step agent orchestration & HITL | Native `interrupt()` and `Command(resume=...)` primitives map directly to Crowbar's two-stage approval gate (Audit/Plan → Human Approval → Migrate/Test/PR), surviving hours/days and container restarts. | HIGH |
| **Anthropic Python SDK** | `2.21.0` | Primary LLM provider for code & test reasoning | Top-tier accuracy for multi-file Python AST migrations, breaking-change reasoning, and characterization test generation; integrates with LangGraph via `langchain-anthropic` (`1.7.10`) or direct tool-calling nodes. | HIGH |
| **PostgreSQL + LangGraph PostgresSaver** | `18.7` / `3.2.1` | Primary database & durable agent checkpoints | Stores repository configs, audit reports, upgrade plans, sandbox test logs, and LangGraph checkpoint state in one ACID database. `18.7` balances modern performance with rock-solid driver/extension compatibility. | HIGH |
| **Valkey + Taskiq** | `9.2.2` / `0.13.0` | Async background job queue & event pub/sub | Pure-async Python worker queue (`taskiq-redis` + `taskiq-fastapi`) with Pydantic payload validation. Ideal for long-running `git clone`, Docker image builds, and sandbox test runs without Celery's sync legacy baggage. | HIGH |
| **uv** | `0.13.15` | Python toolchain & sandbox env provisioner | Single static Rust binary that resolves legacy lockfiles, installs exact Python interpreters (`3.7` through `3.15`) inside Docker sandboxes, and replaces `pip` + `pip-tools` + `pyenv` at 10–100x speed. | HIGH |
| **Docker SDK for Python (`docker`)** | `7.2.0` | Isolated sandbox container orchestration | Programmatic container lifecycle control (ephemeral test containers, `network_mode="none"`, CPU/RAM/PID cgroups, read-only rootfs, volume mounts) for safely executing untrusted legacy repos. | HIGH |

### Supporting Libraries

#### Python Static Analysis, Codemods & Dependency Auditing

| Library | Version | Purpose | When to Use | Confidence |
|---------|---------|---------|-------------|------------|
| **ruff** | `0.17.7` | Deterministic syntax & stdlib modernization | Always run first before any LLM edits. Automates safe Python 3.7/3.8 → 3.12+ idioms (`UP` pyupgrade, `FURB` refurb, `I` isort, `PTH` pathlib) deterministically in milliseconds. | HIGH |
| **libcst** | `1.9.0` | Lossless Concrete Syntax Tree codemods | Use for targeted third-party SDK/API rewrites (e.g., Pydantic v1→v2, SQLAlchemy 1.4→2.0) where comments, formatting, and whitespace must be preserved untouched. | HIGH |
| **ast-grep-py** | `0.51.4` | Structural AST search & pattern matching | Use during Stage 1 Audit to rapidly locate deprecated API call patterns across large repos and feed exact file/line context to the LLM without blowing up token budgets. | HIGH |
| **pip-audit** | `2.10.1` | PyPI vulnerability & CVE scanning | Use during Stage 1 Audit on `requirements.txt`, `pyproject.toml`, and resolved environments to flag known-vulnerable packages alongside outdated versions. | HIGH |
| **packaging** | `26.3` | PEP 440 version & marker evaluation | Use to parse dependency specifiers, evaluate environment markers (`python_version < "3.9"`), and calculate semver jump severity (patch/minor/major). | HIGH |
| **basedpyright** | `1.40.2` | Post-migration static symbol & type check | Run inside or against the upgraded environment before executing tests to catch removed stdlib symbols, renamed imports, and broken SDK signatures. | MEDIUM |

#### Live Documentation & Migration Grounding

| Library | Version | Purpose | When to Use | Confidence |
|---------|---------|---------|-------------|------------|
| **httpx** | `0.29.0` | Async HTTP client for PyPI & REST APIs | Always use for querying `https://pypi.org/pypi/<pkg>/json` (versions, `requires_python`, yanked flags, project URLs) and Context7 REST endpoints. | HIGH |
| **mcp** | `2.3.0` | Model Context Protocol client SDK | Use to connect Crowbar's doc-lookup subsystem to Context7's remote MCP server (`https://mcp.context7.com/mcp`) for `resolve-library-id` and `query-docs` tool calls. | HIGH |
| **tavily-python** | `0.8.5` | Web search fallback for long-tail docs | Use when a legacy PyPI package is missing from Context7 or curated playbooks, fetching official migration guides, GitHub release notes, and changelogs. | MEDIUM |

#### GitHub, Git, Persistence & Security

| Library | Version | Purpose | When to Use | Confidence |
|---------|---------|---------|-------------|------------|
| **githubkit** | `0.18.0` | Async typed GitHub REST & GraphQL client | Use for OAuth user verification, repo listing, branch protection inspection, and creating Pull Requests with rich markdown audit/test summaries. | HIGH |
| **gitpython** | `3.2.1` | Local Git repository & diff operations | Use in isolated workspace directories for branch creation, staging, committing, and generating unified diffs (`git diff`) for dashboard review. | HIGH |
| **SQLAlchemy + Alembic** | `2.1.10` / `1.20.1` | Async ORM & schema migrations | Use with **`psycopg` (`3.3.10`)** async engine for Crowbar's domain models (repositories, audit jobs, plan approvals, sandbox test artifacts). | HIGH |
| **cryptography + PyJWT** | `51.0.1` / `2.15.1` | Token encryption & session/app JWTs | Use `cryptography` (AES-GCM / Fernet) to encrypt stored GitHub PATs and OAuth tokens at rest in PostgreSQL; use `PyJWT` for dashboard sessions and GitHub App auth. | HIGH |

#### Frontend Dashboard UI & Diff Review

| Library | Version | Purpose | When to Use | Confidence |
|---------|---------|---------|-------------|------------|
| **Tailwind CSS + shadcn/ui** | `4.3.5` | Utility styling & accessible UI primitives | Use for rapid internal-tool UI delivery (approval modals, audit tables, status badges, drawer logs) with zero runtime CSS overhead. | HIGH |
| **@tanstack/react-query** | `5.108.7` | Server state & cache invalidation | Use for polling/syncing repository lists, audit reports, and plan approval mutations cleanly with optimistic updates. | HIGH |
| **react-diff-viewer-continued** | `4.4.0` | Side-by-side & unified code diff viewer | Use to display Stage 2 proposed/applied file diffs and syntax-highlighted patch previews directly in the approval & PR review UI. | MEDIUM |
| **lucide-react** | `1.91.0` | Consistent technical UI iconography | Standard icon set pairing natively with Tailwind CSS and shadcn/ui components. | HIGH |

### Development Tools

| Tool | Purpose | Notes |
|------|---------|-------|
| **Docker Compose (v2)** | Local dev & single-team self-hosted deployment | Orchestrates `web` (Next.js), `api` (FastAPI), `worker` (Taskiq + LangGraph), `postgres`, `valkey`, and `docker-socket-proxy` in one `compose.yaml`. |
| **tecnativa/docker-socket-proxy** | Least-privilege Docker daemon firewall | Exposes only container/image/network/exec APIs to `worker` while blocking swarm, secrets, and privileged host-escape endpoints. |
| **pytest** | Crowbar test suite & sandbox target runner | Version `9.2.0`; inside target sandboxes, pair with JUnit XML (`--junitxml`) so Crowbar parses real pass/fail/skip counts deterministically. |
| **OpenAI Python SDK** | Optional secondary LLM provider | Version `3.62.2` (with `langchain-openai` `1.8.10`) if teams want GPT-class models configurable alongside Anthropic Claude. |
| **ty** (Astral) | Experimental ultra-fast Python type checker | Version `0.0.87` (pre-1.0); monitor as a future replacement for `basedpyright`, not yet primary until 1.0 stability. |

## Installation

### Backend & Worker (`uv` + `pyproject.toml`)

# Initialize Python 3.14 project with uv

# Core API, Orchestration & Persistence

# AI & Live Docs Grounding

# Python Analysis, Codemods, GitHub & Sandboxing

# Dev & Testing

### Frontend Dashboard (`npm`)

# Supporting UI & State

### Self-Hosted Infrastructure Containers

# Core backing services in compose.yaml

# postgres:18.7-alpine

# valkey/valkey:9.2.2-alpine

# tecnativa/docker-socket-proxy:latest

## Alternatives Considered

| Recommended | Alternative | When to Use Alternative |
|-------------|-------------|-------------------------|
| **LangGraph (`1.3.2`)** | **PydanticAI (`1.107.12`)** | Use PydanticAI if you want ultra-lightweight typed agent steps without graph boilerplate and are willing to build your own PostgreSQL pause/resume state machine—or embed PydanticAI inside LangGraph nodes for structured extraction. |
| **LangGraph (`1.3.2`)** | **Claude Agent SDK (`0.2.193`)** | Use Claude Agent SDK if you want an out-of-the-box Claude Code-style autonomous file-editing loop and don't need multi-provider portability or PostgreSQL-backed multi-day HITL checkpoints. |
| **Next.js (`16.5.1`)** | **Vite (`8.4.3`) + React (`19.3.1`) SPA** | Use Vite SPA served directly by FastAPI/Caddy if you want to eliminate the Node.js runtime container entirely in self-hosted deployments and handle OAuth callbacks directly in FastAPI. |
| **Taskiq (`0.13.0`) + Valkey** | **Celery (`5.7.0`)** | Use Celery only if your ops team already operates RabbitMQ/Flower monitoring infrastructure and prefers battle-tested sync workers over native `asyncio`. |
| **githubkit (`0.18.0`)** | **PyGithub (`2.11.0`)** | Use PyGithub if your backend shifts to sync worker threads and you prefer its older object-oriented resource model over async Pydantic models. |
| **basedpyright (`1.40.2`)** | **ty (`0.0.87`)** | Switch to `ty` once it reaches 1.0 stability if type-checking speed becomes a bottleneck on massive monorepos. |

## What NOT to Use

| Avoid | Why | Use Instead |
|-------|-----|-------------|
| **Executing target repo code/tests on the host worker** | Legacy `setup.py` files run arbitrary Python at install time (`pip install`/`egg_info`), and broken or malicious repos can compromise host secrets, GitHub tokens, or filesystem state. | **Ephemeral Docker containers** via `docker` SDK (`7.2.0`) with `network_mode="none"` during test execution. |
| **Raw `/var/run/docker.sock` mounted directly into API/worker containers** | Direct Docker socket access is equivalent to root on the host; any SSRF or sandbox-escape bug grants full host takeover. | **`docker-socket-proxy`** (restricting API surface) or **Rootless Docker** daemon. |
| **Regex-only or pure LLM full-file rewrites for Python syntax upgrades** | Regex corrupts strings/comments and multi-line expressions; pure LLM rewrites waste tokens, hallucinate edits, and introduce subtle formatting noise across large diffs. | **Deterministic pipeline**: `ruff` (`UP` rules) + `libcst` codemods for mechanical syntax/API transforms, reserving LLMs for semantic migrations and test synthesis. |
| **Relying solely on LLM training weights for third-party API migrations** | Model weights go stale on fast-moving Python libraries (Pydantic, FastAPI, LangChain, boto3, SQLAlchemy), leading to hallucinated kwargs and removed methods. | **Hybrid doc grounding**: live PyPI JSON + Context7 (`mcp`) + `tavily-python` + curated local migration playbooks. |
| **Trusting LLM-reported test outcomes** | LLMs frequently paraphrase errors or falsely report passes when test runners fail silently or skip collection. | **Deterministic JUnit XML / exit-code parsing** from `pytest` executed inside the Docker sandbox. |
| **Storing GitHub OAuth tokens/PATs in browser `localStorage` or plaintext DB columns** | Exposes private organizational source code to XSS or database dump leaks. | **Encrypted DB storage** (`cryptography` AES-GCM/Fernet) + HttpOnly session cookies via BFF. |
| **`sse-starlette` (`3.7.1`)** | Unnecessary extra dependency when targeting modern FastAPI (`0.135.0+`). | **FastAPI native `fastapi.sse.EventSourceResponse`** built into `0.168.0`. |

## Stack Patterns by Variant

- Swap `tavily-python` web search for an internal docs mirror or local Markdown/Git playbook repository, and point `uv` (`UV_INDEX_URL`) inside Docker sandboxes to an internal Artifactory/DevPI PyPI cache.
- Configure `langchain-openai` or local OpenAI-compatible inference endpoints (vLLM) behind the LLM abstraction instead of public Anthropic APIs.
- Use multi-stage sandbox base images (`debian:bookworm-slim` + build-essential + `uv python install 3.7` / `3.8`) so `uv` can provision exact legacy interpreters side-by-side with target `3.12+` interpreters to compare baseline vs. migrated test runs.
- Run a baseline characterization pass in the legacy Python container first (generating `pytest` + `unittest.mock` smoke tests that capture current public function/endpoint behavior), verify those characterization tests pass *before* migration, and re-run them *after* migration in the upgraded Python `3.12+` container.

## Version Compatibility

| Package A | Compatible With | Notes |
|-----------|-----------------|-------|
| `fastapi==0.168.0` | `pydantic==2.14.4` | Requires Pydantic v2; native `fastapi.sse` requires FastAPI `>=0.135.0`. |
| `langgraph==1.3.2` | `langgraph-checkpoint-postgres==3.2.1` + `psycopg==3.3.10` | `AsyncPostgresSaver` requires `psycopg` v3 (not `psycopg2`). Run `await checkpointer.setup()` during DB migration/startup. |
| `sqlalchemy==2.1.10` | `alembic==1.20.1` + `psycopg==3.3.10` | Use `postgresql+psycopg://` async dialect URL so SQLAlchemy and LangGraph share the exact same `psycopg` v3 driver. |
| `tailwindcss==4.3.5` | `next==16.5.1` + `react==19.3.1` | Tailwind v4 uses CSS-first `@import "tailwindcss"` config (`@tailwindcss/postcss` / `@tailwindcss/vite`); ensure shadcn/ui components are initialized with Tailwind v4 + React 19 peer compatibility. |
| `uv==0.13.15` | Target Python `3.7`–`3.15` | Crowbar's host stays on Python `3.14.11`, while `uv` inside Docker sandboxes independently installs/runs any legacy or target Python interpreter. |

## Sources

- **PyPI & Official Package Registries** (verified via web search, 2026-12-15):
- **Official Framework Documentation** (verified via web search, 2026-12-15):

<!-- GSD:stack-end -->

<!-- GSD:conventions-start source:CONVENTIONS.md -->

## Conventions

Conventions not yet established. Will populate as patterns emerge during development.
<!-- GSD:conventions-end -->

<!-- GSD:architecture-start source:ARCHITECTURE.md -->

## Architecture

Architecture not yet mapped. Follow existing patterns found in the codebase.
<!-- GSD:architecture-end -->

<!-- GSD:skills-start source:skills/ -->

## Project Skills

No project skills found. Add skills to any of: `.agents/skills/`, `.agents/skills/`, `.cursor/skills/`, `.github/skills/`, or `.codex/skills/` with a `SKILL.md` index file.
<!-- GSD:skills-end -->

<!-- GSD:workflow-start source:GSD defaults -->

## GSD Workflow Enforcement

Before using Edit, Write, or other file-changing tools, start work through a GSD command so planning artifacts and execution context stay in sync.

Use these entry points:
- `/gsd-fast` for a trivial task inline, with no subagents and no PLAN.md
- `/gsd-quick` for small fixes, doc updates, and ad-hoc tasks
- `/gsd-debug` for investigation and bug fixing
- `/gsd-execute-phase` for planned phase work

Do not make direct repo edits outside a GSD workflow unless the user explicitly asks to bypass it.
<!-- GSD:workflow-end -->

<!-- GSD:profile-start -->

## Developer Profile

> Profile not yet configured. Run `/gsd-profile-user` to generate your developer profile.
> This section is managed by `generate-claude-profile` -- do not edit manually.
<!-- GSD:profile-end -->
