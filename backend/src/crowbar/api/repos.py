"""Repository onboarding, GitHub repo search, and run trigger/history endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from crowbar.api.deps import (
    AuthenticatedUser,
    get_current_user,
    get_db,
    get_github_service,
    get_scrubber,
    get_vault,
)
from crowbar.db.models import GitHubConnection, Repository, Run, RunState
from crowbar.orchestrator.tasks import execute_run_task
from crowbar.security.crypto import TokenVault
from crowbar.security.scrubber import SecretScrubber
from crowbar.services.git_ops import parse_github_repo_input, validate_branch_name
from crowbar.services.github_client import GitHubService

router = APIRouter(prefix="/api/v1/repos", tags=["repositories"])


class CreateRepositoryRequest(BaseModel):
    repo_url: str = Field(min_length=3, max_length=512)
    default_branch: str = Field(default="main", min_length=1, max_length=128)
    is_private: bool = Field(default=False)
    github_connection_id: uuid.UUID | None = Field(default=None)


class TriggerRunRequest(BaseModel):
    branch: str | None = Field(default=None, min_length=1, max_length=128)


class RepositoryResponse(BaseModel):
    id: uuid.UUID
    owner: str
    name: str
    full_name: str
    repo_url: str
    default_branch: str
    is_private: bool
    github_connection_id: uuid.UUID | None
    github_connection_hint: str | None = None
    created_at: datetime


class RemoteGitHubRepoItem(BaseModel):
    full_name: str
    owner: str
    name: str
    repo_url: str
    default_branch: str
    is_private: bool


class RunSummaryResponse(BaseModel):
    id: uuid.UUID
    repository_id: uuid.UUID
    branch: str
    status: RunState
    phase_scope: str
    base_commit_sha: str | None
    last_event_seq: int
    resumed_from_checkpoint: bool
    heartbeat_at: datetime | None
    clone_stats_json: dict[str, Any] | None
    inventory_summary_json: dict[str, Any] | None
    error_summary: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime


class PaginatedRunsResponse(BaseModel):
    items: list[RunSummaryResponse]
    total: int
    limit: int
    offset: int


def _repo_to_response(
    repo: Repository,
    connection_hint: str | None = None,
) -> RepositoryResponse:
    return RepositoryResponse(
        id=repo.id,
        owner=repo.owner,
        name=repo.name,
        full_name=repo.full_name,
        repo_url=repo.repo_url,
        default_branch=repo.default_branch,
        is_private=repo.is_private,
        github_connection_id=repo.github_connection_id,
        github_connection_hint=connection_hint,
        created_at=repo.created_at,
    )


def _run_to_response(run: Run) -> RunSummaryResponse:
    return RunSummaryResponse(
        id=run.id,
        repository_id=run.repository_id,
        branch=run.branch,
        status=run.status,
        phase_scope=run.phase_scope or "foundation",
        base_commit_sha=run.base_commit_sha,
        last_event_seq=run.last_event_seq or 0,
        resumed_from_checkpoint=bool(run.resumed_from_checkpoint),
        heartbeat_at=run.heartbeat_at,
        clone_stats_json=run.clone_stats_json,
        inventory_summary_json=run.inventory_summary_json,
        error_summary=run.error_summary,
        started_at=run.started_at,
        completed_at=run.completed_at,
        created_at=run.created_at,
    )


@router.get("", response_model=list[RepositoryResponse])
async def list_repositories(
    _: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> list[RepositoryResponse]:
    """List connected repositories with masked connection hint metadata."""
    rows = (
        await session.execute(
            select(Repository, GitHubConnection.token_hint)
            .outerjoin(
                GitHubConnection,
                Repository.github_connection_id == GitHubConnection.id,
            )
            .order_by(Repository.created_at.desc())
        )
    ).all()
    return [_repo_to_response(repo, hint) for repo, hint in rows]


@router.post("", response_model=RepositoryResponse, status_code=status.HTTP_201_CREATED)
async def create_repository(
    body: CreateRepositoryRequest,
    _: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> RepositoryResponse:
    """Connect a public or private GitHub repository after strict URL & branch validation."""
    try:
        owner, name, canonical_url = parse_github_repo_input(body.repo_url)
        safe_branch = validate_branch_name(body.default_branch)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    connection_hint: str | None = None
    if body.is_private and body.github_connection_id is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Private repositories require a valid github_connection_id",
        )

    if body.github_connection_id is not None:
        conn = (
            await session.execute(
                select(GitHubConnection).where(
                    GitHubConnection.id == body.github_connection_id
                )
            )
        ).scalar_one_or_none()
        if conn is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Referenced GitHub connection not found",
            )
        connection_hint = conn.token_hint

    repo = Repository(
        owner=owner,
        name=name,
        full_name=f"{owner}/{name}",
        repo_url=canonical_url,
        default_branch=safe_branch,
        is_private=body.is_private,
        github_connection_id=body.github_connection_id,
    )
    session.add(repo)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Repository '{repo.full_name}' is already connected",
        ) from exc

    await session.refresh(repo)
    return _repo_to_response(repo, connection_hint)


@router.get("/github/{connection_id}", response_model=list[RemoteGitHubRepoItem])
async def list_remote_github_repos(
    connection_id: uuid.UUID,
    _: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db)],
    vault: Annotated[TokenVault, Depends(get_vault)],
    scrubber: Annotated[SecretScrubber, Depends(get_scrubber)],
    github: Annotated[GitHubService, Depends(get_github_service)],
    q: str = Query(default="", max_length=100),
) -> list[RemoteGitHubRepoItem]:
    """List repositories accessible via an encrypted GitHub connection."""
    conn = (
        await session.execute(
            select(GitHubConnection).where(GitHubConnection.id == connection_id)
        )
    ).scalar_one_or_none()
    if conn is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connection not found")

    raw_token = vault.decrypt(conn.encrypted_token)
    scrubber.register_secret(raw_token)
    try:
        repos = await github.list_repositories(raw_token)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=scrubber.scrub(str(exc)),
        ) from exc

    needle = q.strip().lower()
    return [
        RemoteGitHubRepoItem(
            full_name=item.full_name,
            owner=item.owner,
            name=item.name,
            repo_url=item.repo_url,
            default_branch=item.default_branch,
            is_private=item.is_private,
        )
        for item in repos
        if not needle or needle in item.full_name.lower()
    ]


@router.get("/{repo_id}", response_model=RepositoryResponse)
async def get_repository(
    repo_id: uuid.UUID,
    _: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> RepositoryResponse:
    """Return a single connected repository."""
    row = (
        await session.execute(
            select(Repository, GitHubConnection.token_hint)
            .outerjoin(
                GitHubConnection,
                Repository.github_connection_id == GitHubConnection.id,
            )
            .where(Repository.id == repo_id)
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repository not found")
    repo, hint = row
    return _repo_to_response(repo, hint)


@router.get("/{repo_id}/runs", response_model=PaginatedRunsResponse)
async def list_repository_runs(
    repo_id: uuid.UUID,
    _: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db)],
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> PaginatedRunsResponse:
    """Return paginated historical runs for a repository ordered by newest first."""
    exists = (
        await session.execute(select(Repository.id).where(Repository.id == repo_id))
    ).scalar_one_or_none()
    if exists is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repository not found")

    total = (
        await session.execute(
            select(func.count(Run.id)).where(Run.repository_id == repo_id)
        )
    ).scalar_one()

    rows = (
        await session.execute(
            select(Run)
            .where(Run.repository_id == repo_id)
            .order_by(Run.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
    ).scalars().all()

    return PaginatedRunsResponse(
        items=[_run_to_response(row) for row in rows],
        total=int(total),
        limit=limit,
        offset=offset,
    )


@router.post("/{repo_id}/runs", response_model=RunSummaryResponse, status_code=status.HTTP_201_CREATED)
async def trigger_repository_run(
    repo_id: uuid.UUID,
    body: TriggerRunRequest,
    request: Request,
    _: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> RunSummaryResponse:
    """Persist a QUEUED run inside PostgreSQL first, then enqueue execution on Taskiq."""
    repo = (
        await session.execute(select(Repository).where(Repository.id == repo_id))
    ).scalar_one_or_none()
    if repo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repository not found")

    target_branch = repo.default_branch
    if body.branch is not None:
        try:
            target_branch = validate_branch_name(body.branch)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=str(exc),
            ) from exc

    run = Run(
        repository_id=repo.id,
        branch=target_branch,
        status=RunState.QUEUED,
        phase_scope="foundation",
    )
    session.add(run)
    await session.commit()
    await session.refresh(run)

    enqueuer = getattr(request.app.state, "enqueue_run", None)
    if enqueuer is not None:
        await enqueuer(str(run.id))
    else:
        await execute_run_task.kiq(str(run.id))

    return _run_to_response(run)
