"""Wave 1 shared pytest fixtures (strictly Wave 1 modules only)."""

from __future__ import annotations

import subprocess
from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import pytest
from cryptography.fernet import Fernet
from httpx import ASGITransport

from crowbar.config import Settings, get_settings
from crowbar.main import app
from crowbar.security.scrubber import SecretScrubber


@pytest.fixture
def scrubber() -> SecretScrubber:
    """Return an isolated SecretScrubber instance for tests."""
    return SecretScrubber()


@pytest.fixture
def test_fernet_key() -> str:
    """Return a valid fresh Fernet key for encryption tests."""
    return Fernet.generate_key().decode("ascii")


@pytest.fixture
def test_jwt_secret() -> str:
    """Return a deterministic 256-bit hex secret for JWT tests."""
    return "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"


@pytest.fixture
def test_settings(
    tmp_path: Path,
    test_fernet_key: str,
    test_jwt_secret: str,
) -> Settings:
    """Return isolated control-plane Settings backed by a temporary workspace directory."""
    return Settings(
        _env_file=None,
        database_url="postgresql+psycopg://crowbar:supersecret@127.0.0.1:59999/crowbar",
        valkey_url="redis://127.0.0.1:59998/0",
        crowbar_encryption_key=test_fernet_key,
        crowbar_jwt_secret=test_jwt_secret,
        crowbar_admin_passphrase="test-admin-passphrase",
        crowbar_dev_bypass_auth=False,
        crowbar_workspace_dir=tmp_path / "workspaces",
    )


@pytest.fixture
def temp_git_repo(tmp_path: Path) -> dict[str, str | Path]:
    """Create a local bare git repo seeded with an initial commit for clone tests."""
    work_dir = tmp_path / "seed_work"
    bare_dir = tmp_path / "seed_bare.git"
    work_dir.mkdir(parents=True, exist_ok=True)

    subprocess.run(["git", "init", "-b", "main", str(work_dir)], check=True, capture_output=True)
    subprocess.run(
        ["git", "-C", str(work_dir), "config", "user.email", "test@crowbar.local"],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "-C", str(work_dir), "config", "user.name", "Crowbar Test"],
        check=True,
        capture_output=True,
    )
    (work_dir / "README.md").write_text("# Legacy Python Sample\n", encoding="utf-8")
    (work_dir / "requirements.txt").write_text("requests==2.25.0\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(work_dir), "add", "."], check=True, capture_output=True)
    subprocess.run(
        ["git", "-C", str(work_dir), "commit", "-m", "Initial commit"],
        check=True,
        capture_output=True,
    )
    sha = subprocess.run(
        ["git", "-C", str(work_dir), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()

    subprocess.run(
        ["git", "clone", "--bare", str(work_dir), str(bare_dir)],
        check=True,
        capture_output=True,
    )
    return {
        "bare_path": bare_dir,
        "work_path": work_dir,
        "branch": "main",
        "head_sha": sha,
    }


@pytest.fixture
async def async_client(test_settings: Settings) -> AsyncIterator[httpx.AsyncClient]:
    """Provide an ASGI test client with overridden Wave 1 Settings."""
    app.dependency_overrides[get_settings] = lambda: test_settings
    try:
        async with httpx.AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            yield client
    finally:
        app.dependency_overrides.clear()
