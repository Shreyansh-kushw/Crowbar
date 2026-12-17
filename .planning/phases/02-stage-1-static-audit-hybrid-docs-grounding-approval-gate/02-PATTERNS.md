# Phase 2: Stage 1 Static Audit, Hybrid Docs Grounding & Approval Gate - Pattern Map

**Mapped:** 2026-12-17
**Files analyzed:** 47 (22 new backend, 13 new/updated tests, 7 new frontend, 5 modified config/infra)
**Analogs found:** 41 / 47
**Tracked-source verification:** every analog path below was confirmed with `git ls-files` (all are tracked source; `backend/src/crowbar/audit/**` and `web/src/lib/plan-selection.ts` do not yet exist and are new-file paths).

## File Classification

### Backend — new `crowbar.audit` package

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|---|---|---|---|---|
| `backend/src/crowbar/audit/__init__.py` | config (package init) | n/a | `backend/src/crowbar/services/__init__.py` | role-match |
| `backend/src/crowbar/audit/contracts.py` | model | transform | `backend/src/crowbar/api/repos.py` (Pydantic response models, lines 33-88) | role-match |
| `backend/src/crowbar/audit/scope.py` | utility | file-I/O + subprocess | `backend/src/crowbar/services/git_ops.py` (`_run_git`, `_build_minimal_git_env`) | exact (subprocess + path guard) |
| `backend/src/crowbar/audit/manifests.py` | service | file-I/O (parse) | `backend/src/crowbar/orchestrator/graph.py` (`_scan_workspace_inventory`) + `git_ops.py` pure parsers | role-match |
| `backend/src/crowbar/audit/runtime_infer.py` | service | transform | `backend/src/crowbar/services/git_ops.py` (pure validators/parsers) | role-match |
| `backend/src/crowbar/audit/syntax_scan.py` | service | subprocess + transform | `backend/src/crowbar/services/git_ops.py` (`_run_git`) | role-match |
| `backend/src/crowbar/audit/callsites.py` | service | transform (AST) | none close — see No Analog Found | none |
| `backend/src/crowbar/audit/dependencies.py` | service | request-response + subprocess | `backend/src/crowbar/services/github_client.py` + `git_ops._run_git` | role-match |
| `backend/src/crowbar/audit/plan.py` | service | transform (pure) | `backend/src/crowbar/orchestrator/fsm.py` (pure data module style) | partial |
| `backend/src/crowbar/audit/grounding.py` | service | request-response (orchestration) | `backend/src/crowbar/services/github_client.py` | partial |
| `backend/src/crowbar/audit/docs_adapters.py` | provider | request-response | `backend/src/crowbar/services/github_client.py` | role-match |
| `backend/src/crowbar/audit/playbooks/loader.py` | utility | file-I/O (parse) | none close — see No Analog Found | none |
| `backend/src/crowbar/audit/playbooks/*.md` (7 files) | config (data) | n/a | none — content data files | none |

### Backend — orchestration, persistence, API, config (new + modified)

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|---|---|---|---|---|
| `backend/src/crowbar/api/audit.py` (new router: audit/plan/approval/replan/cancel) | controller | request-response | `backend/src/crowbar/api/runs.py` + `api/repos.py` | exact (role+flow) |
| `backend/src/crowbar/orchestrator/graph.py` (modify: `build_stage1_graph`, `audit_node`/`plan_node`/`approval_gate_node`) | service (graph) | event-driven | itself (`build_phase1_graph`, lines 68-226) | exact (self) |
| `backend/src/crowbar/orchestrator/tasks.py` (modify: `run_commands` detect + `Command(resume=...)`) | service (worker) | event-driven | itself (lines 41-147) | exact (self) |
| `backend/src/crowbar/orchestrator/broker.py` (modify: exclude `PREPARING_SANDBOX`) | service (reconciler) | batch | itself (lines 39-106) | exact (self) |
| `backend/src/crowbar/db/models.py` (modify: `AuditReport`, `PlanRevision`, `RunApproval`, `DocCache`, `RunCommand`) | model | CRUD | itself (`Run`, `RunEvent`, lines 124-216) | exact (self) |
| `backend/alembic/versions/0002_stage1_audit_plan_approval.py` | migration | CRUD (DDL) | `backend/alembic/versions/0001_initial_schema.py` | exact |
| `backend/src/crowbar/config.py` (modify: `CONTEXT7_*`, `TAVILY_*`, timeouts/TTLs) | config | n/a | itself (lines 21-127) | exact (self) |
| `backend/src/crowbar/main.py` (modify: include audit router) | config | request-response | itself (lines 80-83) | exact (self) |
| `backend/pyproject.toml` + `backend/uv.lock` (modify: runtime deps, move `ruff`) | config | n/a | itself (lines 6-30) | exact (self) |
| `.env.example`, `compose.yaml` (modify: optional Context7/Tavily env) | config | n/a | themselves | exact (self) |

### Tests — new + modified

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|---|---|---|---|---|
| `backend/tests/helpers/audit_fixtures.py` | test (fixtures) | file-I/O | `backend/tests/conftest.py` (`temp_git_repo`, lines 56-99) | exact |
| `backend/tests/test_audit_manifests.py` | test | unit | `backend/tests/test_state_machine_and_recovery.py` | role-match |
| `backend/tests/test_runtime_inference.py` | test | unit | `backend/tests/test_state_machine_and_recovery.py` | role-match |
| `backend/tests/test_syntax_and_stdlib.py` | test | unit + subprocess | `backend/tests/test_state_machine_and_recovery.py` (fake store) | role-match |
| `backend/tests/test_dependency_audit.py` | test | unit (mocked HTTP/subprocess) | `backend/tests/test_auth_and_connections.py` (ASGI client + fakes) | role-match |
| `backend/tests/test_callsites.py` | test | unit | `backend/tests/test_state_machine_and_recovery.py` | role-match |
| `backend/tests/test_docs_adapters.py` | test | unit (`httpx.MockTransport`) | `backend/tests/test_auth_and_connections.py` | role-match |
| `backend/tests/test_playbooks.py` | test | unit | `backend/tests/test_state_machine_and_recovery.py` | role-match |
| `backend/tests/test_grounding_priority.py` | test | unit (fake adapters) | `backend/tests/test_state_machine_and_recovery.py` (`_RecoveryStore` fakes) | role-match |
| `backend/tests/test_plan_builder.py` | test | unit | `backend/tests/test_state_machine_and_recovery.py` | role-match |
| `backend/tests/test_approval_gate.py` | test | unit + in-memory graph | `backend/tests/test_state_machine_and_recovery.py` (`MemorySaver`, lines 481-566) | exact |
| `backend/tests/test_plan_api.py` | test | API (ASGI) | `backend/tests/test_auth_and_connections.py` + `conftest.async_client` | role-match |
| `backend/tests/test_state_machine_and_recovery.py` (modify: Phase 2 assertions + parked exclusion) | test | unit | itself (lines 607-742) | exact (self) |

### Frontend — new components/lib + modified page/hook

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|---|---|---|---|---|
| `web/src/app/runs/[id]/page.tsx` (modify: two-tab shell) | component (page) | request-response + SSE | itself (lines 22-143) | exact (self) |
| `web/src/components/audit/AuditPlanTab.tsx` | component | request-response | `web/src/app/repositories/[id]/page.tsx` (query+mutation page body) | role-match |
| `web/src/components/audit/TierSection.tsx` | component | transform (presentational) | `web/src/components/LogTerminal.tsx` (header + filter controls) | role-match |
| `web/src/components/audit/PlanItemCard.tsx` | component | transform (presentational) | `web/src/components/StageStepper.tsx` (badge/status styling) | partial |
| `web/src/components/audit/CitationList.tsx` | component | transform (presentational) | `web/src/components/LogTerminal.tsx` (row rendering) | partial |
| `web/src/components/audit/ConfirmModal.tsx` (blocker ack / re-plan / 409 reload) | component | event-driven (modal) | `web/src/components/ConnectRepoDrawer.tsx` (overlay + form + mutation + error) | exact (role) |
| `web/src/lib/plan-selection.ts` | utility | transform (pure) | `web/src/lib/bff-security.ts` (pure TS, no React, node-testable) | exact (role) |
| `web/src/hooks/useRunEvents.ts` (modify: `EVENT_NAMES`) | hook | event-driven (SSE) | itself (lines 20-29, 98-104) | exact (self) |
| `web/src/components/StageStepper.tsx` (modify: Phase 2 active stages) | component | transform | itself (lines 5-20, 29-101) | exact (self) |
| `web/tests/plan-selection.test.ts` | test | unit | `web/tests/bff.test.ts` | exact |

---

## Pattern Assignments

### `backend/src/crowbar/audit/contracts.py` (model, transform)

**Analog:** `backend/src/crowbar/api/repos.py`

**Model style — `BaseModel` + `Field` bounds, enums reused from `db.models`** (lines 33-88):
```python
class CreateRepositoryRequest(BaseModel):
    repo_url: str = Field(min_length=3, max_length=512)
    default_branch: str = Field(default="main", min_length=1, max_length=128)
    is_private: bool = Field(default=False)
    github_connection_id: uuid.UUID | None = Field(default=None)


class RunSummaryResponse(BaseModel):
    id: uuid.UUID
    repository_id: uuid.UUID
    branch: str
    status: RunState          # reuse the StrEnum directly, not a str copy
    phase_scope: str
    ...
```

**Rules for this file:**
- Define `Severity` (`Blocker | High | Medium | Low`), `Tier`, `GroundingStatus`, `FindingKind`, `CitationSource` as `StrEnum` in `contracts.py` (mirror `RunState` in `db/models.py:35-51`).
- `AuditReport`, `Finding`, `PlanSnapshot`, `PlanItem`, `Citation`, `AcknowledgedBlocker`, `LookupFailure` as `BaseModel` with `Field(...)` bounds exactly like the analog.
- No DB imports here; `db/models.py` imports contracts (or keeps JSON column typing generic) to avoid cycles.

**Imports pattern** (`api/repos.py:3-28`): `from __future__ import annotations`, stdlib, third-party, then `from crowbar.…` absolute imports.

---

### `backend/src/crowbar/audit/scope.py` (utility, file-I/O + subprocess)

**Analog:** `backend/src/crowbar/services/git_ops.py`

**Subprocess invocation — arg list, no shell, minimal env, scrubbed output** (lines 156-182):
```python
async def _run_git(
    args: list[str],
    *,
    env: dict[str, str],
    scrubber: SecretScrubber,
    allow_local_protocol: bool = False,
) -> str:
    if allow_local_protocol:
        env = {**env, "GIT_ALLOW_PROTOCOL": "https:file:local"}

    proc = await asyncio.create_subprocess_exec(
        "git", "-c", "credential.helper=", *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env=env,
    )
    stdout_bytes, stderr_bytes = await proc.communicate()
    stdout_text = scrubber.scrub(stdout_bytes.decode("utf-8", errors="replace"))
    stderr_text = scrubber.scrub(stderr_bytes.decode("utf-8", errors="replace"))
    if proc.returncode != 0:
        detail = stderr_text.strip() or stdout_text.strip() or f"exit code {proc.returncode}"
        raise RuntimeError(f"git command failed: {detail}")
    return stdout_text
```

**Minimal allowlisted env builder** (lines 122-138) — copy this shape for `git ls-files -s -z` and for the `ruff`/`vermin`/`pip-audit` runners:
```python
def _build_minimal_git_env(askpass_path: Path | None, token: str | None) -> dict[str, str]:
    env: dict[str, str] = {
        "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_CONFIG_NOSYSTEM": "1",
        ...
    }
```

**Path/input validation style** (lines 38-99): small pure `validate_*` / `parse_*` functions that raise `ValueError` with a precise message; every filesystem path normalized and checked before use. `scope.py` must add the RESEARCH §Pattern 2 guards: `mode == "120000"` symlink skip, `resolved.is_relative_to(root)`, `MAX_BYTES`, `SKIP_DIRS`, `--` terminator on all argv, `timeout=` on subprocess calls.

---

### `backend/src/crowbar/audit/manifests.py` / `runtime_infer.py` (service, parse/transform)

**Analogs:** `backend/src/crowbar/orchestrator/graph.py` (`_scan_workspace_inventory`) and `git_ops.py` pure parsers.

**Read-only scan shape — no writes, returns a JSON-serializable dict** (`graph.py:44-65`):
```python
def _scan_workspace_inventory(repo_dir: Path) -> dict[str, Any]:
    """Perform a 100% static, read-only Phase 1 file & manifest presence scan."""
    manifests_found: list[str] = []
    ...
    return {
        "phase_scope": "foundation",
        "manifests_detected": sorted(manifests_found),
        "python_file_count": python_files,
        "total_file_count": total_files,
    }
```

**Manifest filename constant to extend recursively** (`graph.py:21-28`) — reuse the values, drop the root-only `"/" not in rel` restriction:
```python
_MANIFEST_FILENAMES = (
    "requirements.txt", "pyproject.toml", "poetry.lock",
    "setup.py", "setup.cfg", ".python-version",
)
```

**Rules:** every parser is a pure `parse_*(path) -> (parsed, unknown_findings)` returning relative POSIX paths; `tomllib`/`configparser`/`ast.parse` only (never `exec`/`import`); `packaging` `Requirement`/`SpecifierSet`/`canonicalize_name` for normalization and D-04 grouping. Dynamic/VCS/malformed entries become explicit `unknown` findings with `path` + 1-based `line` (D-06).

---

### `backend/src/crowbar/audit/syntax_scan.py` (service, subprocess)

**Analog:** `backend/src/crowbar/services/git_ops.py` `_run_git` (quoted above) for subprocess discipline.

**Additional requirement:** the runner must pass `ruff check --isolated --no-cache --no-fix --select UP --target-version py{target} --output-format json -- <paths>` and `vermin --no-config-file --no-tips -p 4 -vv -- <paths>`, parse JSON/text into findings with 1-based `line`, and map exit code 1 to "findings exist", not failure (RESEARCH §Code Examples 4). Unknown/parse failures become findings, never exceptions that abort the audit.

---

### `backend/src/crowbar/audit/dependencies.py` + `docs_adapters.py` (service/provider, request-response)

**Analog:** `backend/src/crowbar/services/github_client.py`

**External-client class wrapper — scrubber injected, exceptions normalized, secrets registered** (lines 39-58):
```python
class GitHubService:
    """Wrapper around githubkit isolating token handling and error scrubbing."""

    def __init__(self, scrubber: SecretScrubber | None = None) -> None:
        self._scrubber = scrubber or SecretScrubber()

    async def verify_pat(self, token: str) -> GitHubIdentity:
        self._scrubber.register_secret(token)
        try:
            async with GitHub(TokenAuthStrategy(token)) as gh:
                resp = await gh.rest.users.async_get_authenticated()
                ...
                return GitHubIdentity(login=user.login, scopes=scopes)
        except GitHubException as exc:
            raise ValueError(
                f"GitHub token verification failed: {self._scrubber.scrub(str(exc))}"
            ) from exc
```

**Error normalization → upstream mapping** (`api/repos.py:230-236`): service raises `ValueError`, route converts to HTTP status with scrubbed detail. `docs_adapters` should instead return a structured `LookupFailure(reason, timestamp)` (never raise) so grounding degrades to "ungrounded" per D-18/D-19.

**Rules:** `httpx.AsyncClient` with explicit `timeout=`, fixed allowlisted URLs (`pypi.org`, `mcp.context7.com`, Tavily API), env-gated adapter construction, PostgreSQL `doc_cache` read/write keyed `(source, package, version, query-hash)` with TTL/ETag, `asyncio.to_thread` for the synchronous `tavily-python` client, `asyncio.wait_for` around the Context7 MCP call.

---

### `backend/src/crowbar/audit/plan.py` (service, pure transform)

**Analog:** `backend/src/crowbar/orchestrator/fsm.py` (pure module-level constants + small pure helpers; `ALLOWED_TRANSITIONS`, `validate_transition` at lines 27-89).

**Pattern to follow:** module-level frozen constants (`TIER_ORDER`, `SEVERITY_RANK`), one pure entry point `build_plan(audit_report, target_python, grounding, revision_number) -> PlanSnapshot`, no DB/network I/O, deterministic ordering and UUIDv5 item IDs, `sha256(json.dumps(..., sort_keys=True, separators=(",", ":"), ensure_ascii=False))` for `content_hash` (RESEARCH §Code Examples 10). This file is intentionally a pure function so `test_plan_builder.py` can assert identical hashes for identical inputs.

---

### `backend/src/crowbar/api/audit.py` (controller, request-response)

**Analogs:** `backend/src/crowbar/api/runs.py` (router prefix + deps + 404) and `backend/src/crowbar/api/repos.py` (Pydantic bodies + `HTTPException` 409/422).

**Router + dependency injection pattern** (`runs.py:30`, `80-90`):
```python
router = APIRouter(prefix="/api/v1/runs", tags=["runs"])

@router.get("/{run_id}", response_model=RunSummaryResponse)
async def get_run(
    run_id: uuid.UUID,
    _: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> RunSummaryResponse:
    run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one_or_none()
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found")
    return _run_to_response(run)
```

**Mutation + conflict pattern** (`repos.py:196-203`): commit, catch `IntegrityError`, `rollback()`, raise `409`:
```python
    session.add(repo)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Repository '{repo.full_name}' is already connected",
        ) from exc
```

**Enqueue-after-commit pattern** (`repos.py:350-354`) — copy for approve/replan:
```python
    enqueuer = getattr(request.app.state, "enqueue_run", None)
    if enqueuer is not None:
        await enqueuer(str(run.id))
    else:
        await execute_run_task.kiq(str(run.id))
```

**Rules:** all routes mount on the existing `/api/v1/runs` prefix (new `APIRouter` with same prefix is fine — include it in `main.py`); `get_current_user` on every route; approve/replan/cancel validate state under `transition_run_state`'s row lock; 409 on revision/hash mismatch; `Literal["3.10","3.11","3.12","3.13","3.14"]` for target presets; response models in this module or `contracts.py`.

---

### `backend/src/crowbar/orchestrator/graph.py` (modify — service/graph, event-driven)

**Analog:** itself, `build_phase1_graph` (lines 68-226).

**Graph node contract to copy** — node opens its own session from `session_factory`, transitions state under FSM helper, emits event, returns a partial state dict:
```python
    async def inventory_audit_node(state: Phase1RunGraphState) -> dict[str, Any]:
        run_uuid = uuid.UUID(state["run_id"])
        async with session_factory() as session:
            run = (await session.execute(select(Run).where(Run.id == run_uuid))).scalar_one()
            if run.status == RunState.CLONING:
                await transition_run_state(session, run_uuid, RunState.AUDITING, heartbeat_at=datetime.now(UTC))
            else:
                run.heartbeat_at = datetime.now(UTC)
                await session.commit()

            await emit_run_event(
                session, valkey, scrubber, run_uuid,
                event_type="stage_changed", stage=RunState.AUDITING.value,
                level="info", message="Scanning cloned workspace read-only for Python manifests and files",
            )
        ...
        return {"inventory_summary": inventory}
```

**Graph assembly + compile** (lines 220-226):
```python
    builder = StateGraph(Phase1RunGraphState)
    builder.add_node("clone_node", clone_node)
    builder.add_node("inventory_audit_node", inventory_audit_node)
    builder.add_edge(START, "clone_node")
    builder.add_edge("clone_node", "inventory_audit_node")
    builder.add_edge("inventory_audit_node", END)
    return builder.compile(checkpointer=checkpointer)
```

**Rules:** keep the dependency-injected factory signature (`*, checkpointer, session_factory, valkey, scrubber, workspace_manager, clone_fn`) and add the audit/plan/docs deps the same way. Replace `inventory_audit_node` with `audit_node`; add `plan_node` and `approval_gate_node` as separate nodes; the gate node must call `interrupt(...)` on its first executable line with **zero** side effects before it (RESEARCH §Pattern 1 / Pitfall 3).

---

### `backend/src/crowbar/orchestrator/tasks.py` (modify — service/worker, event-driven)

**Analog:** itself (lines 41-147).

**Resume branch to extend** (lines 102-116) — currently only `None` resume:
```python
    try:
        existing_checkpoint = await checkpointer.aget_tuple(config) if checkpointer else None
        if resumed and existing_checkpoint is not None:
            await graph.ainvoke(None, config=config)
        else:
            await graph.ainvoke(
                {"run_id": str(run_uuid), "repo_url": repo_url, "branch": branch,
                 "token": token, "allow_local_test_path": allow_local_test_path},
                config=config,
            )
```

**Rules:** before `ainvoke`, read `run_commands` for a `pending` row; if present, mark consumed under `FOR UPDATE` and call `graph.ainvoke(Command(resume=payload), config=config)`; keep the legacy `None` branch when no command but a pre-interrupt checkpoint exists. Failure handling (lines 117-143: scrub → transition `FAILED` → terminal event → re-raise) is reused unchanged. `execute_run_task(run_id)` signature stays one-arg (lines 150-167) so all enqueue call sites keep working.

---

### `backend/src/crowbar/orchestrator/broker.py` (modify — service/reconciler, batch)

**Analog:** itself (lines 39-106).

**Exact line to change** (lines 52-54) — add `PREPARING_SANDBOX` to the exclusion set:
```python
    in_flight_states = tuple(
        state for state in ACTIVE_RUN_STATES
        if state not in {RunState.QUEUED, RunState.AWAITING_APPROVAL}
    )
```
→ `... not in {RunState.QUEUED, RunState.AWAITING_APPROVAL, RunState.PREPARING_SANDBOX}`.

Event-emission style (`run_resumed`/`run_requeued`, lines 73-101) and `with_for_update(skip_locked=True)` (line 64) stay as-is.

---

### `backend/src/crowbar/db/models.py` (modify — model, CRUD)

**Analog:** itself — `Run`/`RunEvent` (lines 124-216) and `_JSONType` (line 28).

**Table conventions to copy exactly** (lines 183-216):
```python
_JSONType = JSON().with_variant(JSONB(), "postgresql")

class RunEvent(Base):
    __tablename__ = "run_events"
    __table_args__ = (
        UniqueConstraint("run_id", "seq", name="uq_run_events_run_id_seq"),
        Index("ix_run_events_run_id_seq", "run_id", "seq"),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("runs.id", ondelete="CASCADE"), nullable=False
    )
    payload_json: Mapped[dict[str, Any] | None] = mapped_column(_JSONType, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
```

**New models:** `AuditReport`, `PlanRevision`, `RunApproval`, `DocCache`, `RunCommand` — UUID PK with `default=uuid.uuid4`, `run_id` FK `ondelete="CASCADE"`, `_JSONType` for `report_json`/`plan_json`/`snapshot_json`/`payload_json`/`approved_item_ids`/`acknowledged_blockers`, `DateTime(timezone=True)` timestamps, named `UniqueConstraint`s (`uq_plan_revisions_run_revision`, `uq_run_approvals_plan_revision`, `uq_audit_reports_run_hash`) and a `(run_id, status, created_at)` index on `run_commands` (RESEARCH §Pattern 5). **No new `runs` columns** — avoids touching `fsm._MUTABLE_RUN_FIELDS` (`fsm.py:61-72`).

---

### `backend/alembic/versions/0002_stage1_audit_plan_approval.py` (migration)

**Analog:** `backend/alembic/versions/0001_initial_schema.py`

**Header + local JSON type pattern** (lines 8-43):
```python
from __future__ import annotations
from collections.abc import Sequence
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_stage1_audit_plan_approval"
down_revision: str | Sequence[str] | None = "0001_initial_schema"

def upgrade() -> None:
    json_type = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")
    op.create_table("audit_reports", sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False), ...)
```

**Rules:** copy the `op.create_table` + `op.create_index` + `UniqueConstraint` idiom (lines 45-180) and a full `downgrade()` that drops indexes before tables (lines 183-191). Do not touch LangGraph checkpoint tables (`alembic/env.py` excludes them).

---

### `backend/src/crowbar/config.py` (modify — config)

**Analog:** itself (lines 21-127).

**Settings field pattern** (lines 30-47) — add optional fields with safe defaults so `_validate_required_secrets` (lines 49-74) is unaffected:
```python
    crowbar_workspace_dir: Path = Field(default=Path("/var/lib/crowbar/workspaces"))
    crowbar_workspace_ttl_hours: int = Field(default=72, ge=1)

    github_oauth_client_id: str = Field(default="")
```
New: `context7_enabled: bool = Field(default=False)`, `context7_mcp_url: str = Field(default="https://mcp.context7.com/mcp")`, `context7_api_key: str = Field(default="")`, `tavily_enabled: bool = Field(default=False)`, `tavily_api_key: str = Field(default="")`, `doc_lookup_timeout_s`, `doc_cache_ttl_*`. Never log key values.

---

### `backend/src/crowbar/main.py` (modify — config)

**Analog:** itself (lines 21-24, 80-83).
```python
from crowbar.api.runs import router as runs_router
...
app.include_router(auth_router)
app.include_router(connections_router)
app.include_router(repos_router)
app.include_router(runs_router)
```
Add `from crowbar.api.audit import router as audit_router` + `app.include_router(audit_router)`.

---

### `backend/tests/helpers/audit_fixtures.py` (test fixtures)

**Analog:** `backend/tests/conftest.py` `temp_git_repo` (lines 56-99).

**Fixture builder pattern — real git repo on `tmp_path`, seeded files, returns paths**:
```python
@pytest.fixture
def temp_git_repo(tmp_path: Path) -> dict[str, str | Path]:
    work_dir = tmp_path / "seed_work"
    work_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-b", "main", str(work_dir)], check=True, capture_output=True)
    ...
    (work_dir / "requirements.txt").write_text("requests==2.25.0\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(work_dir), "add", "."], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(work_dir), "commit", "-m", "Initial commit"], check=True, capture_output=True)
    return {"bare_path": bare_dir, "work_path": work_dir, "branch": "main", "head_sha": sha}
```
Build the canary repo here: `setup.py` with `raise SystemExit` + dynamic `install_requires`, prompt-injection README, `tests/test_boom.py` writing `pwned.marker` — asserted absent after audit (RESEARCH §Code Examples 14).

---

### `backend/tests/test_approval_gate.py` + all backend tests

**Analog:** `backend/tests/test_state_machine_and_recovery.py`

**In-memory graph + fake store harness** (lines 481-566):
```python
async def test_phase1_pipeline_completes_and_scrubs_failures(tmp_path: Path, test_settings: Settings) -> None:
    from langgraph.checkpoint.memory import MemorySaver
    from crowbar.orchestrator.tasks import run_execution_pipeline
    ...
    store = _RecoveryStore()
    ...
    await run_execution_pipeline(
        str(run.id),
        session_factory=_session_factory,  # type: ignore[arg-type]
        checkpointer=MemorySaver(),
        valkey=None,
        vault=vault,
        scrubber=scrubber,
        workspace_manager=ws,
        clone_fn=_fake_clone,
        heartbeat_interval_seconds=60.0,
    )
    assert run.status == RunState.COMPLETED
```

**Fake session class shape** (`_RecoveryStore`/`_RecoverySession`, lines 382-478): `__aenter__`/`__aexit__`, `add`, `flush`, `commit`, `refresh`, and an `execute(stmt)` that string-matches `str(stmt)` — extend this for `audit_reports`/`plan_revisions`/`run_approvals`/`run_commands` SELECTs.

**Update required** (`test_reconcile_orphaned_runs_requeues_partial_and_resumes_checkpoint`, lines 607-742): it builds `build_phase1_graph` with `interrupt_before=["inventory_audit_node"]` and asserts `RunState.COMPLETED`; Phase 2 must assert resume reaches `AWAITING_APPROVAL`, and add a parked `PREPARING_SANDBOX` run that stays parked with no enqueue/event.

**`test_plan_api.py` analog:** `conftest.async_client` (`conftest.py:102-113`) + `test_auth_and_connections.py` (ASGI + `dependency_overrides[get_settings]`) for 401/409/422 assertions.

---

### `web/src/app/runs/[id]/page.tsx` (modify — page, request-response + SSE)

**Analog:** itself (lines 22-143).

**Polling query + terminal stop condition** (lines 26-42):
```tsx
  const runQuery = useQuery<RunSummaryItem>({
    queryKey: ["run", runId],
    queryFn: () => bffFetch<RunSummaryItem>(`runs/${runId}`),
    enabled: Boolean(runId),
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      if (status === "COMPLETED" || status === "COMPLETED_WITH_TEST_WARNINGS" ||
          status === "FAILED" || status === "CANCELLED") return false;
      return 4000;
    },
  });
```

**Existing body to wrap in the "Overview & Logs" tab** (lines 136-138):
```tsx
          <StageStepper status={effectiveStatus} />
          <LogTerminal events={events} connectionState={connectionState} />
```

**Rules:** add local/`?tab=audit` tab state, an attention badge when `effectiveStatus === "AWAITING_APPROVAL"` and no approval, and render `<AuditPlanTab runId={runId} status={effectiveStatus} />` in the second tab. Keep `AppShell` + `statusBadgeClass` import from `@/app/repositories/[id]/page`.

---

### `web/src/components/audit/AuditPlanTab.tsx` (component, request-response)

**Analog:** `web/src/app/repositories/[id]/page.tsx` (query + mutation + error banner, lines 81-113, 180-184).

```tsx
  const repoQuery = useQuery<RepositoryItem>({
    queryKey: ["repository", repoId],
    queryFn: () => bffFetch<RepositoryItem>(`repos/${repoId}`),
    enabled: Boolean(repoId),
  });

  const triggerMutation = useMutation({
    mutationFn: () =>
      bffFetch<RunSummaryItem>(`repos/${repoId}/runs`, {
        method: "POST",
        body: JSON.stringify(branchOverride.trim() ? { branch: branchOverride.trim() } : {}),
      }),
    onSuccess: (created) => { setTriggerError(null); router.push(`/runs/${created.id}`); },
    onError: (err: unknown) => {
      setTriggerError(err instanceof ApiError ? err.message : "Failed to trigger run");
    },
  });

  {triggerError && (
    <div className="rounded-lg border border-danger/40 bg-danger/10 px-4 py-3 text-xs text-danger">
      {triggerError}
    </div>
  )}
```

**Rules:** `bffFetch<AuditPlanResponse>(\`runs/${runId}/audit\`)` with `refetchInterval` while `PLANNING`/`AWAITING_APPROVAL`; approval/replan/cancel via `useMutation` + `bffFetch(..., { method: "POST", body: JSON.stringify(...) })`; `ApiError.status === 409` triggers the reload/confirm modal; all interactive selection state comes from `plan-selection.ts` (never recompute the hash client-side).

---

### `web/src/components/audit/TierSection.tsx`, `PlanItemCard.tsx`, `CitationList.tsx` (presentational)

**Analogs:** `web/src/components/LogTerminal.tsx` (header bar + filter controls + row list, lines 61-162) and `web/src/components/StageStepper.tsx` (status badge/class ternary, lines 46-83).

**Filter chip / select pattern** (`LogTerminal.tsx:86-96`) and **level → token color map** (`LogTerminal.tsx:10-14`):
```tsx
const LEVEL_STYLES: Record<string, string> = {
  info: "text-foreground",
  warn: "text-warning",
  error: "text-danger",
};
```

**Status badge ternary** (`StageStepper.tsx:55-63`): `border-danger/50 bg-danger/10 text-danger` / `border-success/40 bg-success/10 text-success` / `border-accent/50 bg-accent/10 text-accent` / `border-border bg-surface-elevated text-muted` — map `Blocker/High/Medium/Low` onto `danger`/`warning`/`accent`/`muted`.

**Rules:** `<details>`/`<summary>` or controlled collapse; render `file:line` in `font-mono`; citation links `target="_blank" rel="noopener noreferrer"` and only `http(s)`; plain text rendering (no `dangerouslySetInnerHTML`); informational tier has no toggles.

---

### `web/src/components/audit/ConfirmModal.tsx` (component, event-driven)

**Analog:** `web/src/components/ConnectRepoDrawer.tsx`

**Overlay + mutation + inline error** (lines 88-106, 244-258):
```tsx
  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/60 backdrop-blur-xs">
      <div className="w-full max-w-lg bg-surface border-l border-border h-full flex flex-col shadow-2xl">
        <div className="px-6 py-4 border-b border-border flex items-center justify-between">
          ...
          <button type="button" onClick={onClose} aria-label="Close drawer" ...>
            <X className="h-4 w-4" />
          </button>
        </div>
        ...
        {submitError && (
          <div className="rounded-lg border border-danger/40 bg-danger/10 px-3 py-2 text-xs text-danger">
            {submitError}
          </div>
        )}
        <button type="submit" disabled={connectMutation.isPending}
          className="w-full py-2.5 px-4 rounded-lg bg-accent text-accent-foreground text-sm font-medium hover:opacity-95 disabled:opacity-50">
          {connectMutation.isPending ? "Connecting..." : "Connect Repository"}
        </button>
```

**Rules:** use a centered modal variant of this overlay for blocker acknowledgement, re-plan target picker (radio presets 3.10–3.14), and 409 reload; `disabled={mutation.isPending}`; `ApiError` → inline danger banner.

---

### `web/src/lib/plan-selection.ts` (utility, pure transform)

**Analog:** `web/src/lib/bff-security.ts`

**Pure module style — exported consts, exported pure functions, no React, no I/O** (lines 1-43):
```ts
import { timingSafeEqual } from "node:crypto";

export const SESSION_COOKIE_NAME = "crowbar_session";

export interface CookieOptions { httpOnly: boolean; sameSite: "lax"; secure: boolean; path: string; maxAge: number; }

function timingSafeStringEqual(a: string | null | undefined, b: string | null | undefined): boolean {
  if (!a || !b) return false;
  ...
}

export function verifyCsrfTokens(headerToken, cookieToken): boolean {
  return timingSafeStringEqual(headerToken, cookieToken);
}
```

**Rules:** export `initialSelection`, `toggleItem` (cascade off + override), `visibleItems` (severity/category/query), `approvalPreflight` (`{canSubmit, needsAck, missingAckIds, selectedCount}`); no `"use client"`, no React import, no `fetch` — this is what makes `web/tests/plan-selection.test.ts` runnable under `node --test` (RESEARCH §Code Examples 13).

---

### `web/tests/plan-selection.test.ts` (test)

**Analog:** `web/tests/bff.test.ts`

```ts
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { buildCsrfCookieOptions, verifyCsrfTokens } from "../src/lib/bff-security.ts";

describe("BFF security helpers", () => {
  it("verifyCsrfTokens accepts matching non-empty tokens", () => {
    const token = "a".repeat(64);
    assert.equal(verifyCsrfTokens(token, token), true);
  });
});
```
Import from `../src/lib/plan-selection.ts` (explicit `.ts` extension) and cover cascade-off, override re-enable, default reset, filter determinism, and `approvalPreflight` ack gating.

---

### `web/src/hooks/useRunEvents.ts` + `web/src/components/StageStepper.tsx` (modify)

**Analog:** themselves.

`EVENT_NAMES` closed allowlist (`useRunEvents.ts:20-29`) and listener wiring (lines 98-104) — any new server `event_type` must be added here or silently dropped:
```ts
const EVENT_NAMES = ["stage_changed", "clone_completed", "run_completed", "run_failed",
  "run_resumed", "run_requeued", "log", "message"] as const;
...
for (const eventName of EVENT_NAMES) {
  if (eventName === "message") es.onmessage = handleIncoming;
  else es.addEventListener(eventName, handleIncoming as EventListener);
}
```
`StageStepper` `UPCOMING_STAGES` (lines 12-20) — move `PLANNING`/`AWAITING_APPROVAL` out of "upcoming" into the active `PHASE1_STAGES` array (lines 5-10) and relabel (`AUDITING` → "Static Audit", add "Upgrade Plan", "Human Approval").

---

## Shared Patterns

### Authentication / authorization
**Source:** `backend/src/crowbar/api/deps.py:84-111`
**Apply to:** every new route in `api/audit.py`
```python
async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
    settings: Annotated[Settings, Depends(get_settings_dep)],
) -> AuthenticatedUser:
    ...
    if settings.crowbar_dev_bypass_auth:
        return AuthenticatedUser(subject="dev-local", auth_mode="dev_bypass")
    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
```
Use `AuthenticatedUser.subject` as `run_approvals.approver`.

### FSM state transitions (never write `run.status` directly)
**Source:** `backend/src/crowbar/orchestrator/fsm.py:92-126`
**Apply to:** `audit_node`, `plan_node`, approve/replan/cancel endpoints
```python
async def transition_run_state(session, run_id, target_state, *, commit: bool = True, **updates) -> Run:
    unsupported = set(updates.keys()) - _MUTABLE_RUN_FIELDS
    if unsupported:
        raise ValueError(f"Unsupported Run update field(s): {', '.join(sorted(unsupported))}")
    stmt = select(Run).where(Run.id == run_id).with_for_update()
    ...
    validate_transition(run.status, target_state)
```
Legal edges already exist: `AUDITING→PLANNING→AWAITING_APPROVAL→PREPARING_SANDBOX`, `AWAITING_APPROVAL→PLANNING|CANCELLED` (lines 30-38).

### Telemetry / secret scrubbing
**Source:** `backend/src/crowbar/services/telemetry.py:21-34`
**Apply to:** all audit/plan/parked/cancel events
```python
async def emit_run_event(session, valkey, scrubber, run_id, *, event_type, stage, level,
                         message, payload=None, is_terminal=False) -> dict[str, Any]:
    clean_message = scrubber.scrub(message)
    clean_payload = scrubber.scrub_dict(payload) if payload is not None else None
```
Reuse `event_type="stage_changed"` (+ `payload={"parked": True}`) so the existing SSE allowlist needs no change. `SecretScrubber.register_secret`/`scrub`/`scrub_dict` from `security/scrubber.py:37-86`.

### Validation → HTTP error mapping
**Source:** `backend/src/crowbar/api/repos.py:155-169, 196-203, 230-236`
**Apply to:** approval/replan request bodies, target presets, item-ID subsets
```python
    try:
        owner, name, canonical_url = parse_github_repo_input(body.repo_url)
        safe_branch = validate_branch_name(body.default_branch)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
```

### Frontend BFF access + CSRF
**Source:** `web/src/lib/api-client.ts:29-60`
**Apply to:** all new frontend fetches
```ts
export async function bffFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  ...
  if (MUTATING_METHODS.has(method)) {
    const csrfToken = readCookie(CSRF_COOKIE_NAME);
    if (csrfToken) headers.set(CSRF_HEADER_NAME, csrfToken);
  }
  const normalizedPath = path.startsWith("/api/") ? path : `/api/proxy/${path.replace(/^\/+/, "")}`;
```
No new Next.js route file needed — `web/src/app/api/proxy/[...path]/route.ts:41-45` maps any `/api/v1/...` path through with Bearer + CSRF verification (lines 20-28).

### UI design tokens
**Source:** `web/src/components/LogTerminal.tsx:10-14`, `StageStepper.tsx:55-63`, `ConnectRepoDrawer.tsx:244-258`
**Apply to:** all `web/src/components/audit/*`
`border-border`, `bg-surface`, `bg-surface-elevated`, `text-muted`, `text-foreground`, `accent`, `danger`, `warning`, `success`; `lucide-react` icons; `rounded-xl border … bg-surface` card shell.

---

## No Analog Found

| File | Role | Data Flow | Reason / Substitute |
|---|---|---|---|
| `backend/src/crowbar/audit/callsites.py` | service | transform (AST) | No AST symbol-resolution code exists in the repo; use RESEARCH §Code Examples 5 (`ast.parse` + alias table + `qual()` + `lineno`) |
| `backend/src/crowbar/audit/playbooks/loader.py` | utility | file-I/O | No YAML-frontmatter loader anywhere; use RESEARCH §Code Examples 8 (`yaml.safe_load` on `---` split + `SpecifierSet` matching) |
| `backend/src/crowbar/audit/playbooks/*.md` (7 files) | config (data) | n/a | No Markdown data assets in repo; use D-17 package list + frontmatter schema in RESEARCH §Pattern 4/§Code Examples 8 |
| `backend/src/crowbar/audit/grounding.py` | service | request-response | No multi-source priority-chain orchestration exists; nearest style is `github_client.py`; use RESEARCH §Pattern 4 priority order |
| `backend/src/crowbar/audit/plan.py` | service | transform | No deterministic plan/hash builder exists; nearest module style is `fsm.py`; use RESEARCH §Pattern 3 + §Code Examples 10 |
| `backend/src/crowbar/audit/manifests.py` (parser internals) | service | file-I/O | Only the Phase 1 file *walker* exists (`graph._scan_workspace_inventory`), not parsers; use RESEARCH §Code Examples 2 |

---

## Metadata

**Analog search scope:** `backend/src/crowbar/{api,db,orchestrator,security,services}`, `backend/tests`, `backend/alembic/versions`, `web/src/{app,components,hooks,lib}`, `web/tests`, plus `backend/pyproject.toml`, `backend/Dockerfile`, `.env.example`, `compose.yaml`.
**Files scanned (read):** 24 tracked source/test files (full reads: `db/models.py`, `api/runs.py`, `api/repos.py`, `api/deps.py`, `main.py`, `orchestrator/{graph,fsm,tasks,broker}.py`, `services/{telemetry,github_client,git_ops,workspace}.py`, `security/scrubber.py`, `config.py`, `db/session.py`, `alembic/versions/0001_initial_schema.py`, `tests/{conftest,test_state_machine_and_recovery}.py` [targeted ranges], `web/src/app/runs/[id]/page.tsx`, `web/src/app/repositories/[id]/page.tsx`, `web/src/components/{StageStepper,LogTerminal,ConnectRepoDrawer}.tsx`, `web/src/lib/{api-client,bff-security}.ts`, `web/src/hooks/useRunEvents.ts`, `web/tests/bff.test.ts`, `web/src/app/api/proxy/[...path]/route.ts`, `pyproject.toml`, `.env.example`, `compose.yaml` [targeted]).
**Strongest analogs:** `api/repos.py` + `api/runs.py` (routes/models), `db/models.py` (new tables), `orchestrator/graph.py` + `tasks.py` (gate/resume), `services/git_ops.py` (subprocess isolation), `tests/test_state_machine_and_recovery.py` (fake-store + `MemorySaver` harness), `web/src/lib/bff-security.ts` + `web/tests/bff.test.ts` (pure testable frontend logic).
**Pattern extraction date:** 2026-12-17
