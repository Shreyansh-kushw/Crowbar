"""Authentication endpoints for passphrase, dev-bypass, and GitHub OAuth exchange."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated

import jwt
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from crowbar.api.deps import (
    get_db,
    get_github_service,
    get_scrubber,
    get_settings_dep,
    get_vault,
)
from crowbar.config import Settings
from crowbar.db.models import GitHubConnection
from crowbar.security.crypto import TokenVault, mask_token
from crowbar.security.jwt_auth import (
    issue_session_jwt,
    verify_admin_passphrase,
    verify_session_jwt,
)
from crowbar.security.scrubber import SecretScrubber
from crowbar.services.github_client import GitHubService

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
_optional_bearer = HTTPBearer(auto_error=False)


class PassphraseLoginRequest(BaseModel):
    passphrase: str = Field(default="")


class OAuthExchangeRequest(BaseModel):
    code: str = Field(min_length=1)
    redirect_uri: str | None = Field(default=None)


class SessionTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    auth_mode: str
    subject: str


class AuthMeResponse(BaseModel):
    authenticated: bool
    subject: str | None = None
    auth_mode: str
    oauth_configured: bool
    dev_bypass: bool


@router.post("/passphrase", response_model=SessionTokenResponse)
async def login_with_passphrase(
    body: PassphraseLoginRequest,
    settings: Annotated[Settings, Depends(get_settings_dep)],
) -> SessionTokenResponse:
    """Issue a signed PyJWT for passphrase or explicit dev-bypass login."""
    if settings.crowbar_dev_bypass_auth and not body.passphrase:
        token = issue_session_jwt(
            subject="dev-local",
            auth_mode="dev_bypass",
            secret=settings.effective_jwt_secret,
        )
        return SessionTokenResponse(
            access_token=token,
            auth_mode="dev_bypass",
            subject="dev-local",
        )

    if not settings.crowbar_admin_passphrase:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="CROWBAR_ADMIN_PASSPHRASE is not configured",
        )

    if not verify_admin_passphrase(body.passphrase, settings.crowbar_admin_passphrase):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid passphrase",
        )

    token = issue_session_jwt(
        subject="team-operator",
        auth_mode="passphrase",
        secret=settings.effective_jwt_secret,
    )
    return SessionTokenResponse(
        access_token=token,
        auth_mode="passphrase",
        subject="team-operator",
    )


@router.post("/oauth/github", response_model=SessionTokenResponse)
async def exchange_github_oauth(
    body: OAuthExchangeRequest,
    settings: Annotated[Settings, Depends(get_settings_dep)],
    session: Annotated[AsyncSession, Depends(get_db)],
    vault: Annotated[TokenVault, Depends(get_vault)],
    scrubber: Annotated[SecretScrubber, Depends(get_scrubber)],
    github: Annotated[GitHubService, Depends(get_github_service)],
) -> SessionTokenResponse:
    """Exchange OAuth code, encrypt token into github_connections, and return JWT only."""
    client_id = settings.github_oauth_client_id.strip()
    client_secret = settings.github_oauth_client_secret.strip()
    if not client_id or not client_secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="GitHub OAuth is not configured",
        )

    try:
        access_token, identity = await github.exchange_oauth_code(
            client_id=client_id,
            client_secret=client_secret,
            code=body.code,
            redirect_uri=body.redirect_uri,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=scrubber.scrub(str(exc)),
        ) from exc

    scrubber.register_secret(access_token)
    encrypted = vault.encrypt(access_token)
    hint = mask_token(access_token)
    conn_name = f"oauth:{identity.login}"

    existing = (
        await session.execute(
            select(GitHubConnection).where(GitHubConnection.name == conn_name)
        )
    ).scalar_one_or_none()
    now = datetime.now(UTC)
    if existing is None:
        session.add(
            GitHubConnection(
                name=conn_name,
                auth_type="oauth",
                github_login=identity.login,
                scopes=identity.scopes,
                token_hint=hint,
                encrypted_token=encrypted,
                verified_at=now,
            )
        )
    else:
        existing.github_login = identity.login
        existing.scopes = identity.scopes
        existing.token_hint = hint
        existing.encrypted_token = encrypted
        existing.verified_at = now
    await session.commit()

    jwt_token = issue_session_jwt(
        subject=f"github:{identity.login}",
        auth_mode="oauth",
        secret=settings.effective_jwt_secret,
    )
    return SessionTokenResponse(
        access_token=jwt_token,
        auth_mode="oauth",
        subject=f"github:{identity.login}",
    )


@router.get("/me", response_model=AuthMeResponse)
async def auth_me(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_optional_bearer)],
    settings: Annotated[Settings, Depends(get_settings_dep)],
) -> AuthMeResponse:
    """Return current session authentication status and configured login capabilities."""
    oauth_configured = bool(
        settings.github_oauth_client_id.strip() and settings.github_oauth_client_secret.strip()
    )
    if credentials is not None and credentials.credentials:
        try:
            claims = verify_session_jwt(
                credentials.credentials,
                settings.effective_jwt_secret,
            )
            return AuthMeResponse(
                authenticated=True,
                subject=str(claims["sub"]),
                auth_mode=str(claims["auth_mode"]),
                oauth_configured=oauth_configured,
                dev_bypass=settings.crowbar_dev_bypass_auth,
            )
        except jwt.InvalidTokenError:
            pass

    if settings.crowbar_dev_bypass_auth:
        return AuthMeResponse(
            authenticated=True,
            subject="dev-local",
            auth_mode="dev_bypass",
            oauth_configured=oauth_configured,
            dev_bypass=True,
        )

    return AuthMeResponse(
        authenticated=False,
        subject=None,
        auth_mode=settings.auth_mode,
        oauth_configured=oauth_configured,
        dev_bypass=False,
    )
