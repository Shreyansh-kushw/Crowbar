"""Encrypted GitHub Connections vault endpoints."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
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
from crowbar.db.models import GitHubConnection
from crowbar.security.crypto import TokenVault, mask_token
from crowbar.security.scrubber import SecretScrubber
from crowbar.services.github_client import GitHubService

router = APIRouter(prefix="/api/v1/connections", tags=["connections"])


class CreateConnectionRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    token: str = Field(min_length=1)


class ConnectionResponse(BaseModel):
    id: uuid.UUID
    name: str
    auth_type: str
    github_login: str
    scopes: list[str]
    token_hint: str
    verified_at: datetime
    created_at: datetime


def _to_response(conn: GitHubConnection) -> ConnectionResponse:
    return ConnectionResponse(
        id=conn.id,
        name=conn.name,
        auth_type=conn.auth_type,
        github_login=conn.github_login,
        scopes=list(conn.scopes or []),
        token_hint=conn.token_hint,
        verified_at=conn.verified_at,
        created_at=conn.created_at,
    )


@router.get("", response_model=list[ConnectionResponse])
async def list_connections(
    _: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> list[ConnectionResponse]:
    """List saved GitHub connections returning masked hints only."""
    rows = (
        await session.execute(
            select(GitHubConnection).order_by(GitHubConnection.created_at.desc())
        )
    ).scalars().all()
    return [_to_response(row) for row in rows]


@router.post("", response_model=ConnectionResponse, status_code=status.HTTP_201_CREATED)
async def create_connection(
    body: CreateConnectionRequest,
    _: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db)],
    vault: Annotated[TokenVault, Depends(get_vault)],
    scrubber: Annotated[SecretScrubber, Depends(get_scrubber)],
    github: Annotated[GitHubService, Depends(get_github_service)],
) -> ConnectionResponse:
    """Verify a GitHub PAT via githubkit, encrypt it with MultiFernet, and store metadata."""
    raw_token = body.token.strip()
    scrubber.register_secret(raw_token)

    try:
        identity = await github.verify_pat(raw_token)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=scrubber.scrub(str(exc)),
        ) from exc

    conn = GitHubConnection(
        name=body.name.strip(),
        auth_type="pat",
        github_login=identity.login,
        scopes=identity.scopes,
        token_hint=mask_token(raw_token),
        encrypted_token=vault.encrypt(raw_token),
        verified_at=datetime.now(UTC),
    )
    session.add(conn)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Connection '{body.name.strip()}' already exists",
        ) from exc

    await session.refresh(conn)
    return _to_response(conn)


@router.post("/{connection_id}/verify", response_model=ConnectionResponse)
async def verify_connection(
    connection_id: uuid.UUID,
    _: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db)],
    vault: Annotated[TokenVault, Depends(get_vault)],
    scrubber: Annotated[SecretScrubber, Depends(get_scrubber)],
    github: Annotated[GitHubService, Depends(get_github_service)],
) -> ConnectionResponse:
    """Decrypt stored token in memory, re-verify against GitHub, and update scopes/timestamp."""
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
        identity = await github.verify_pat(raw_token)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=scrubber.scrub(str(exc)),
        ) from exc

    conn.github_login = identity.login
    conn.scopes = identity.scopes
    conn.verified_at = datetime.now(UTC)
    await session.commit()
    await session.refresh(conn)
    return _to_response(conn)


@router.delete("/{connection_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_connection(
    connection_id: uuid.UUID,
    _: Annotated[AuthenticatedUser, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> Response:
    """Delete an encrypted GitHub connection."""
    conn = (
        await session.execute(
            select(GitHubConnection).where(GitHubConnection.id == connection_id)
        )
    ).scalar_one_or_none()
    if conn is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connection not found")

    await session.delete(conn)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
