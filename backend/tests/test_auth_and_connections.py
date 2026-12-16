"""API integration tests for auth, encrypted GitHub connections vault, and repo validation."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
from httpx import ASGITransport
from sqlalchemy.exc import IntegrityError

from crowbar.api.deps import get_db, get_github_service, get_settings_dep
from crowbar.config import Settings
from crowbar.db.models import GitHubConnection, Repository
from crowbar.main import app
from crowbar.security.crypto import TokenVault
from crowbar.services.github_client import GitHubIdentity, GitHubRepoSummary


class _InMemoryResult:
    def __init__(self, items: list[Any]) -> None:
        self._items = items

    def scalars(self) -> _InMemoryResult:
        return self

    def all(self) -> list[Any]:
        return list(self._items)

    def one_or_none(self) -> Any:
        return self._items[0] if self._items else None

    def scalar_one_or_none(self) -> Any:
        return self._items[0] if self._items else None

    def scalar_one(self) -> Any:
        return self._items[0]


class _InMemoryStore:
    def __init__(self) -> None:
        self.connections: dict[uuid.UUID, GitHubConnection] = {}
        self.repositories: dict[uuid.UUID, Repository] = {}


class _InMemorySession:
    def __init__(self, store: _InMemoryStore) -> None:
        self._store = store
        self._pending: list[Any] = []
        self._deleted: list[Any] = []

    def add(self, obj: Any) -> None:
        if getattr(obj, "id", None) is None:
            obj.id = uuid.uuid4()
        now = datetime.now(UTC)
        if getattr(obj, "created_at", None) is None:
            obj.created_at = now
        if isinstance(obj, GitHubConnection) and getattr(obj, "verified_at", None) is None:
            obj.verified_at = now
        self._pending.append(obj)

    async def delete(self, obj: Any) -> None:
        self._deleted.append(obj)

    async def commit(self) -> None:
        for obj in self._pending:
            if isinstance(obj, GitHubConnection):
                if any(
                    c.name == obj.name and c.id != obj.id
                    for c in self._store.connections.values()
                ):
                    raise IntegrityError("duplicate name", None, Exception("unique"))
                self._store.connections[obj.id] = obj
            elif isinstance(obj, Repository):
                if any(
                    r.full_name == obj.full_name and r.id != obj.id
                    for r in self._store.repositories.values()
                ):
                    raise IntegrityError("duplicate repo", None, Exception("unique"))
                self._store.repositories[obj.id] = obj
        self._pending.clear()

        for obj in self._deleted:
            if isinstance(obj, GitHubConnection):
                self._store.connections.pop(obj.id, None)
            elif isinstance(obj, Repository):
                self._store.repositories.pop(obj.id, None)
        self._deleted.clear()

    async def rollback(self) -> None:
        self._pending.clear()
        self._deleted.clear()

    async def refresh(self, obj: Any) -> None:
        return None

    async def execute(self, stmt: Any) -> _InMemoryResult:
        sql_text = str(stmt)
        params = stmt.compile().params

        if "FROM github_connections" in sql_text and "FROM repositories" not in sql_text:
            conns = list(self._store.connections.values())
            if "WHERE github_connections.id" in sql_text:
                target_id = next(iter(params.values()))
                conns = [c for c in conns if c.id == target_id]
            elif "WHERE github_connections.name" in sql_text:
                target_name = next(iter(params.values()))
                conns = [c for c in conns if c.name == target_name]
            else:
                conns.sort(key=lambda c: c.created_at, reverse=True)
            return _InMemoryResult(conns)

        if "FROM repositories" in sql_text:
            repos = list(self._store.repositories.values())
            if "WHERE repositories.id" in sql_text:
                target_id = next(iter(params.values()))
                repos = [r for r in repos if r.id == target_id]
                rows = [
                    (
                        r,
                        self._store.connections[r.github_connection_id].token_hint
                        if r.github_connection_id in self._store.connections
                        else None,
                    )
                    for r in repos
                ]
                return _InMemoryResult(rows)

            repos.sort(key=lambda r: r.created_at, reverse=True)
            rows = [
                (
                    r,
                    self._store.connections[r.github_connection_id].token_hint
                    if r.github_connection_id in self._store.connections
                    else None,
                )
                for r in repos
            ]
            return _InMemoryResult(rows)

        return _InMemoryResult([])


class _FakeGitHubService:
    async def verify_pat(self, token: str) -> GitHubIdentity:
        if token == "invalid":
            raise ValueError("Bad credentials")
        return GitHubIdentity(login="octocat", scopes=["repo", "read:user"])

    async def exchange_oauth_code(
        self,
        *,
        client_id: str,
        client_secret: str,
        code: str,
        redirect_uri: str | None = None,
    ) -> tuple[str, GitHubIdentity]:
        return "gho_OAuthAccessSecretToken1234567890", GitHubIdentity(
            login="octocat",
            scopes=["repo", "read:user"],
        )

    async def list_repositories(
        self,
        token: str,
        *,
        per_page: int = 50,
    ) -> list[GitHubRepoSummary]:
        return [
            GitHubRepoSummary(
                full_name="acme/legacy-py",
                owner="acme",
                name="legacy-py",
                repo_url="https://github.com/acme/legacy-py.git",
                default_branch="main",
                is_private=True,
            )
        ]


@pytest.fixture
def memory_store() -> _InMemoryStore:
    return _InMemoryStore()


@pytest.fixture
async def api_client(
    test_settings: Settings,
    memory_store: _InMemoryStore,
) -> AsyncIterator[httpx.AsyncClient]:
    oauth_settings = test_settings.model_copy(
        update={
            "github_oauth_client_id": "Iv1.testclient",
            "github_oauth_client_secret": "oauth-client-secret",
        }
    )

    async def _override_db() -> AsyncIterator[_InMemorySession]:
        yield _InMemorySession(memory_store)

    app.dependency_overrides[get_settings_dep] = lambda: oauth_settings
    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_github_service] = lambda: _FakeGitHubService()
    try:
        async with httpx.AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            yield client
    finally:
        app.dependency_overrides.clear()


async def test_passphrase_auth_and_protected_route_gating(api_client: httpx.AsyncClient) -> None:
    unauth = await api_client.get("/api/v1/connections")
    assert unauth.status_code == 401

    bad = await api_client.post("/api/v1/auth/passphrase", json={"passphrase": "wrong"})
    assert bad.status_code == 401

    good = await api_client.post(
        "/api/v1/auth/passphrase",
        json={"passphrase": "test-admin-passphrase"},
    )
    assert good.status_code == 200
    jwt_token = good.json()["access_token"]

    me = await api_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {jwt_token}"},
    )
    assert me.status_code == 200
    assert me.json()["authenticated"] is True
    assert me.json()["oauth_configured"] is True


async def test_oauth_exchange_and_pat_connections_never_expose_raw_tokens(
    api_client: httpx.AsyncClient,
    memory_store: _InMemoryStore,
    test_settings: Settings,
) -> None:
    oauth_resp = await api_client.post(
        "/api/v1/auth/oauth/github",
        json={"code": "oauth-code-123"},
    )
    assert oauth_resp.status_code == 200
    assert "gho_OAuthAccessSecretToken1234567890" not in oauth_resp.text
    jwt_token = oauth_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {jwt_token}"}

    raw_pat = "ghp_SecretVaultTokenValue9876543210"
    create_resp = await api_client.post(
        "/api/v1/connections",
        headers=headers,
        json={"name": "team-pat", "token": raw_pat},
    )
    assert create_resp.status_code == 201
    assert raw_pat not in create_resp.text
    conn_data = create_resp.json()
    assert conn_data["token_hint"] == "ghp_...3210"
    assert conn_data["github_login"] == "octocat"

    # Stored ciphertext decrypts to the raw PAT via TokenVault, never stored in plaintext.
    stored = memory_store.connections[uuid.UUID(conn_data["id"])]
    assert raw_pat not in stored.encrypted_token
    vault = TokenVault(test_settings.effective_encryption_key)
    assert vault.decrypt(stored.encrypted_token) == raw_pat

    list_resp = await api_client.get("/api/v1/connections", headers=headers)
    assert list_resp.status_code == 200
    assert raw_pat not in list_resp.text
    assert "gho_OAuthAccessSecretToken1234567890" not in list_resp.text

    verify_resp = await api_client.post(
        f"/api/v1/connections/{conn_data['id']}/verify",
        headers=headers,
    )
    assert verify_resp.status_code == 200
    assert raw_pat not in verify_resp.text

    remote_repos = await api_client.get(
        f"/api/v1/repos/github/{conn_data['id']}",
        headers=headers,
    )
    assert remote_repos.status_code == 200
    assert remote_repos.json()[0]["full_name"] == "acme/legacy-py"

    del_resp = await api_client.delete(
        f"/api/v1/connections/{conn_data['id']}",
        headers=headers,
    )
    assert del_resp.status_code == 204


async def test_private_repo_requires_connection_and_blocks_bad_urls(
    api_client: httpx.AsyncClient,
) -> None:
    login = await api_client.post(
        "/api/v1/auth/passphrase",
        json={"passphrase": "test-admin-passphrase"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    missing_conn = await api_client.post(
        "/api/v1/repos",
        headers=headers,
        json={
            "repo_url": "acme/private-app",
            "default_branch": "main",
            "is_private": True,
        },
    )
    assert missing_conn.status_code == 422

    bad_branch = await api_client.post(
        "/api/v1/repos",
        headers=headers,
        json={
            "repo_url": "acme/public-app",
            "default_branch": "--upload-pack=evil",
            "is_private": False,
        },
    )
    assert bad_branch.status_code == 422

    public_repo = await api_client.post(
        "/api/v1/repos",
        headers=headers,
        json={
            "repo_url": "acme/public-app",
            "default_branch": "main",
            "is_private": False,
        },
    )
    assert public_repo.status_code == 201
    assert public_repo.json()["repo_url"] == "https://github.com/acme/public-app.git"
