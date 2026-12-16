"""FastAPI dependency providers for DB sessions, Valkey, crypto vault, scrubber, and auth."""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Annotated, Any

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from crowbar.config import Settings, get_settings
from crowbar.security.crypto import TokenVault
from crowbar.security.jwt_auth import verify_session_jwt
from crowbar.security.scrubber import SecretScrubber
from crowbar.services.github_client import GitHubService

_bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True, slots=True)
class AuthenticatedUser:
    """Authenticated dashboard operator identity extracted from JWT or dev bypass."""

    subject: str
    auth_mode: str


def get_settings_dep(
    settings: Annotated[Settings, Depends(get_settings)],
) -> Settings:
    """Expose overridable Settings dependency."""
    return settings


def get_vault(
    settings: Annotated[Settings, Depends(get_settings_dep)],
) -> TokenVault:
    """Return TokenVault initialized from effective encryption key."""
    return TokenVault(settings.effective_encryption_key)


def get_scrubber(request: Request) -> SecretScrubber:
    """Return process-wide SecretScrubber stored on app.state (or create fallback)."""
    scrubber = getattr(request.app.state, "scrubber", None)
    if scrubber is None:
        scrubber = SecretScrubber()
        request.app.state.scrubber = scrubber
    return scrubber


def get_github_service(
    scrubber: Annotated[SecretScrubber, Depends(get_scrubber)],
) -> GitHubService:
    """Return GitHubService wired with the active SecretScrubber."""
    return GitHubService(scrubber=scrubber)


def get_valkey(request: Request) -> Any:
    """Return async Valkey/Redis client from app.state."""
    client = getattr(request.app.state, "valkey", None)
    if client is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Valkey client is not initialized",
        )
    return client


async def get_db(request: Request) -> AsyncIterator[AsyncSession]:
    """Yield an AsyncSession from app.state.session_factory."""
    session_factory = getattr(request.app.state, "session_factory", None)
    if session_factory is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database session factory is not initialized",
        )
    async with session_factory() as session:
        yield session


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
    settings: Annotated[Settings, Depends(get_settings_dep)],
) -> AuthenticatedUser:
    """Verify Bearer PyJWT on protected routes unless CROWBAR_DEV_BYPASS_AUTH=true."""
    if credentials is not None and credentials.credentials:
        try:
            claims = verify_session_jwt(
                credentials.credentials,
                settings.effective_jwt_secret,
            )
            return AuthenticatedUser(
                subject=str(claims["sub"]),
                auth_mode=str(claims["auth_mode"]),
            )
        except jwt.InvalidTokenError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired session token",
            ) from exc

    if settings.crowbar_dev_bypass_auth:
        return AuthenticatedUser(subject="dev-local", auth_mode="dev_bypass")

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required",
    )
