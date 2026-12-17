"""Fail-fast configuration for the Crowbar control plane."""

from __future__ import annotations

import base64
import logging
from functools import lru_cache
from pathlib import Path

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from crowbar import __version__

logger = logging.getLogger(__name__)

_DEV_FALLBACK_FERNET_KEY = base64.urlsafe_b64encode(b"crowbar-dev-only-fernet-key-0001").decode("ascii")
_DEV_FALLBACK_JWT_SECRET = "crowbar-dev-only-insecure-jwt-secret-do-not-use-in-prod"


class Settings(BaseSettings):
    """Application settings loaded from environment variables or `.env`."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = Field(
        default="postgresql+psycopg://crowbar:crowbar@localhost:5432/crowbar",
    )
    valkey_url: str = Field(default="redis://localhost:6379/0")

    crowbar_encryption_key: str = Field(default="")
    crowbar_jwt_secret: str = Field(default="")
    crowbar_admin_passphrase: str = Field(default="")
    crowbar_dev_bypass_auth: bool = Field(default=False)
    crowbar_cookie_secure: bool = Field(default=False)

    crowbar_workspace_dir: Path = Field(default=Path("/var/lib/crowbar/workspaces"))
    crowbar_workspace_ttl_hours: int = Field(default=72, ge=1)

    github_oauth_client_id: str = Field(default="")
    github_oauth_client_secret: str = Field(default="")
    crowbar_public_url: str = Field(default="http://localhost:3000")
    crowbar_version: str = Field(default=__version__)

    # Optional documentation-grounding adapters (D-19). Both default to disabled so
    # the control plane starts with zero external doc-lookup credentials; keys are
    # never logged or echoed in validation errors.
    context7_enabled: bool = Field(default=False)
    context7_mcp_url: str = Field(default="https://mcp.context7.com/mcp")
    context7_api_key: str = Field(default="")
    context7_timeout_s: float = Field(default=15.0, gt=0)
    tavily_enabled: bool = Field(default=False)
    tavily_api_key: str = Field(default="")
    tavily_timeout_s: float = Field(default=15.0, gt=0)
    doc_lookup_timeout_s: float = Field(default=15.0, gt=0)
    doc_cache_ttl_seconds: int = Field(default=86400, ge=1)

    @model_validator(mode="after")
    def _validate_required_secrets(self) -> Settings:
        self.crowbar_encryption_key = self.crowbar_encryption_key.strip()
        self.crowbar_jwt_secret = self.crowbar_jwt_secret.strip()

        missing: list[str] = []
        if not self.crowbar_encryption_key:
            missing.append("CROWBAR_ENCRYPTION_KEY")
        if not self.crowbar_jwt_secret:
            missing.append("CROWBAR_JWT_SECRET")

        if missing and not self.crowbar_dev_bypass_auth:
            raise ValueError(
                "Missing required control-plane secret(s): "
                f"{', '.join(missing)}. Set them in the environment or explicitly "
                "enable CROWBAR_DEV_BYPASS_AUTH=true for local loopback development."
            )

        if missing and self.crowbar_dev_bypass_auth:
            logger.warning(
                "CROWBAR_DEV_BYPASS_AUTH=true is active with missing %s; "
                "using deterministic dev-only fallback secret(s). NEVER use in production.",
                ", ".join(missing),
            )

        return self

    @property
    def effective_encryption_key(self) -> str:
        """Return configured Fernet key(s) or explicit dev-bypass fallback."""
        if self.crowbar_encryption_key:
            return self.crowbar_encryption_key
        if self.crowbar_dev_bypass_auth:
            return _DEV_FALLBACK_FERNET_KEY
        raise ValueError("CROWBAR_ENCRYPTION_KEY is not configured")

    @property
    def effective_jwt_secret(self) -> str:
        """Return configured JWT secret or explicit dev-bypass fallback."""
        if self.crowbar_jwt_secret:
            return self.crowbar_jwt_secret
        if self.crowbar_dev_bypass_auth:
            return _DEV_FALLBACK_JWT_SECRET
        raise ValueError("CROWBAR_JWT_SECRET is not configured")

    @property
    def sqlalchemy_database_uri(self) -> str:
        """Return async SQLAlchemy DSN using the psycopg v3 dialect."""
        url = self.database_url.strip()
        if url.startswith("postgresql://"):
            return url.replace("postgresql://", "postgresql+psycopg://", 1)
        if url.startswith("postgres://"):
            return url.replace("postgres://", "postgresql+psycopg://", 1)
        return url

    @property
    def psycopg_conninfo(self) -> str:
        """Return libpq-compatible DSN for psycopg_pool / AsyncPostgresSaver."""
        url = self.database_url.strip()
        if url.startswith("postgresql+psycopg://"):
            return url.replace("postgresql+psycopg://", "postgresql://", 1)
        if url.startswith("postgres+psycopg://"):
            return url.replace("postgres+psycopg://", "postgresql://", 1)
        return url

    @property
    def auth_mode(self) -> str:
        """Return active dashboard authentication mode."""
        if self.github_oauth_client_id.strip() and self.github_oauth_client_secret.strip():
            return "oauth"
        if self.crowbar_dev_bypass_auth:
            return "dev_bypass"
        return "passphrase"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached control-plane settings, validating required secrets on first call."""
    return Settings()
