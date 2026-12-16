"""Tests for fail-fast configuration and /health + /api/v1/health tracer endpoints."""

from __future__ import annotations

import logging

import httpx
import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError

from crowbar.config import Settings


def test_settings_fails_fast_when_secrets_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    """Settings must reject empty encryption key or JWT secret outside dev bypass."""
    monkeypatch.delenv("CROWBAR_ENCRYPTION_KEY", raising=False)
    monkeypatch.delenv("CROWBAR_JWT_SECRET", raising=False)
    monkeypatch.delenv("CROWBAR_DEV_BYPASS_AUTH", raising=False)

    with pytest.raises((ValidationError, ValueError)) as exc_info:
        Settings(_env_file=None)

    message = str(exc_info.value)
    assert "CROWBAR_ENCRYPTION_KEY" in message
    assert "CROWBAR_JWT_SECRET" in message


def test_settings_dev_bypass_provides_fallback_with_warning(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Explicit CROWBAR_DEV_BYPASS_AUTH=true warns and provides valid dev fallback keys."""
    with caplog.at_level(logging.WARNING):
        settings = Settings(_env_file=None, crowbar_dev_bypass_auth=True)

    assert settings.auth_mode == "dev_bypass"
    assert Fernet(settings.effective_encryption_key.encode("ascii"))
    assert len(settings.effective_jwt_secret) >= 32
    assert any("CROWBAR_DEV_BYPASS_AUTH=true" in rec.message for rec in caplog.records)


def test_settings_dual_dsn_properties_and_auth_modes(
    test_fernet_key: str,
    test_jwt_secret: str,
) -> None:
    """Settings separates SQLAlchemy +psycopg URI from libpq psycopg_conninfo."""
    s_passphrase = Settings(
        _env_file=None,
        database_url="postgresql+psycopg://crowbar:pw@db:5432/crowbar",
        crowbar_encryption_key=test_fernet_key,
        crowbar_jwt_secret=test_jwt_secret,
    )
    assert s_passphrase.sqlalchemy_database_uri == "postgresql+psycopg://crowbar:pw@db:5432/crowbar"
    assert s_passphrase.psycopg_conninfo == "postgresql://crowbar:pw@db:5432/crowbar"
    assert s_passphrase.auth_mode == "passphrase"

    s_oauth = Settings(
        _env_file=None,
        database_url="postgresql://crowbar:pw@db:5432/crowbar",
        crowbar_encryption_key=test_fernet_key,
        crowbar_jwt_secret=test_jwt_secret,
        github_oauth_client_id="Iv1.abc",
        github_oauth_client_secret="secret-xyz",
    )
    assert s_oauth.sqlalchemy_database_uri == "postgresql+psycopg://crowbar:pw@db:5432/crowbar"
    assert s_oauth.psycopg_conninfo == "postgresql://crowbar:pw@db:5432/crowbar"
    assert s_oauth.auth_mode == "oauth"


@pytest.mark.parametrize("endpoint", ["/health", "/api/v1/health"])
async def test_health_tracer_endpoints_return_structured_json_without_secrets(
    async_client: httpx.AsyncClient,
    test_settings: Settings,
    endpoint: str,
) -> None:
    """Both /health and /api/v1/health return structured status without leaking secrets."""
    response = await async_client.get(endpoint)
    assert response.status_code == 200

    payload = response.json()
    assert payload["status"] in {"ok", "degraded"}
    assert set(payload["checks"].keys()) == {"postgres", "valkey", "workspace_writable"}
    assert payload["checks"]["workspace_writable"] is True
    assert payload["auth_mode"] == "passphrase"
    assert payload["version"] == test_settings.crowbar_version

    serialized = response.text
    assert "supersecret" not in serialized
    assert test_settings.effective_encryption_key not in serialized
    assert test_settings.effective_jwt_secret not in serialized


async def test_lifespan_fails_fast_without_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    """FastAPI lifespan invokes get_settings() on startup and fails fast if secrets are missing."""
    from crowbar.config import get_settings
    from crowbar.main import app, lifespan

    monkeypatch.delenv("CROWBAR_ENCRYPTION_KEY", raising=False)
    monkeypatch.delenv("CROWBAR_JWT_SECRET", raising=False)
    monkeypatch.delenv("CROWBAR_DEV_BYPASS_AUTH", raising=False)
    get_settings.cache_clear()
    try:
        with pytest.raises((ValidationError, ValueError)):
            async with lifespan(app):
                pass
    finally:
        get_settings.cache_clear()
