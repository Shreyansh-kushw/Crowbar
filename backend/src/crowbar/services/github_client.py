"""Typed async GitHub REST client wrapper using githubkit."""

from __future__ import annotations

from dataclasses import dataclass

from githubkit import GitHub, OAuthWebAuthStrategy, TokenAuthStrategy
from githubkit.exception import GitHubException

from crowbar.security.scrubber import SecretScrubber


@dataclass(frozen=True, slots=True)
class GitHubIdentity:
    """Verified GitHub account identity and granted OAuth/PAT scopes."""

    login: str
    scopes: list[str]


@dataclass(frozen=True, slots=True)
class GitHubRepoSummary:
    """Repository entry returned when listing accessible GitHub repositories."""

    full_name: str
    owner: str
    name: str
    repo_url: str
    default_branch: str
    is_private: bool


def _parse_scopes(raw_header: str | None) -> list[str]:
    if not raw_header:
        return []
    return [part.strip() for part in raw_header.split(",") if part.strip()]


class GitHubService:
    """Wrapper around githubkit isolating token handling and error scrubbing."""

    def __init__(self, scrubber: SecretScrubber | None = None) -> None:
        self._scrubber = scrubber or SecretScrubber()

    async def verify_pat(self, token: str) -> GitHubIdentity:
        """Verify a GitHub PAT and return the authenticated login and scopes."""
        self._scrubber.register_secret(token)
        try:
            async with GitHub(TokenAuthStrategy(token)) as gh:
                resp = await gh.rest.users.async_get_authenticated()
                user = resp.parsed_data
                scopes = _parse_scopes(resp.headers.get("x-oauth-scopes"))
                return GitHubIdentity(login=user.login, scopes=scopes)
        except GitHubException as exc:
            raise ValueError(
                f"GitHub token verification failed: {self._scrubber.scrub(str(exc))}"
            ) from exc

    async def exchange_oauth_code(
        self,
        *,
        client_id: str,
        client_secret: str,
        code: str,
        redirect_uri: str | None = None,
    ) -> tuple[str, GitHubIdentity]:
        """Exchange a GitHub OAuth authorization code for an access token and identity."""
        strategy = OAuthWebAuthStrategy(
            client_id=client_id,
            client_secret=client_secret,
            code=code,
            redirect_uri=redirect_uri,
        )
        try:
            async with GitHub(strategy) as gh:
                token_auth = await strategy.async_exchange_token(gh)
                access_token = token_auth.token
            self._scrubber.register_secret(access_token)
            identity = await self.verify_pat(access_token)
            return access_token, identity
        except GitHubException as exc:
            raise ValueError(
                f"GitHub OAuth exchange failed: {self._scrubber.scrub(str(exc))}"
            ) from exc

    async def list_repositories(
        self,
        token: str,
        *,
        per_page: int = 50,
    ) -> list[GitHubRepoSummary]:
        """List repositories accessible to the authenticated GitHub token."""
        self._scrubber.register_secret(token)
        try:
            async with GitHub(TokenAuthStrategy(token)) as gh:
                resp = await gh.rest.repos.async_list_for_authenticated_user(
                    sort="updated",
                    direction="desc",
                    per_page=per_page,
                )
                items: list[GitHubRepoSummary] = []
                for repo in resp.parsed_data:
                    owner = repo.owner.login if repo.owner else repo.full_name.split("/")[0]
                    clone_url = repo.clone_url or f"https://github.com/{repo.full_name}.git"
                    items.append(
                        GitHubRepoSummary(
                            full_name=repo.full_name,
                            owner=owner,
                            name=repo.name,
                            repo_url=clone_url,
                            default_branch=repo.default_branch or "main",
                            is_private=bool(repo.private),
                        )
                    )
                return items
        except GitHubException as exc:
            raise ValueError(
                f"Failed to list GitHub repositories: {self._scrubber.scrub(str(exc))}"
            ) from exc
