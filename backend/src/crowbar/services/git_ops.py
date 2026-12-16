"""Input-validated, credential-isolated host-side git operations via ephemeral GIT_ASKPASS."""

from __future__ import annotations

import asyncio
import contextlib
import os
import re
import shutil
import stat
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from crowbar.security.scrubber import SecretScrubber

_GITHUB_HTTPS_RE = re.compile(
    r"^https://github\.com/(?P<owner>[A-Za-z0-9_.-]+)/(?P<repo>[A-Za-z0-9_.-]+?)(?:\.git)?$"
)
_OWNER_REPO_SHORTHAND_RE = re.compile(
    r"^(?P<owner>[A-Za-z0-9_.-]+)/(?P<repo>[A-Za-z0-9_.-]+?)(?:\.git)?$"
)
_SAFE_BRANCH_RE = re.compile(r"^(?!-)(?!.*\.\.)(?!.*//)[A-Za-z0-9._/-]+$")
_FORBIDDEN_BRANCH_CHARS = frozenset({" ", "\t", "\r", "\n", "~", "^", ":", "\\", "?", "*", "["})


@dataclass(frozen=True, slots=True)
class CloneResult:
    """Immutable metadata captured immediately after a shallow clone."""

    base_commit_sha: str
    branch: str
    file_count: int
    python_file_count: int


def parse_github_repo_input(raw_input: str) -> tuple[str, str, str]:
    """Parse `owner/repo` or `https://github.com/owner/repo(.git)` into canonical pieces."""
    candidate = raw_input.strip()
    if "@" in candidate:
        raise ValueError("Repository URL must not contain embedded credentials ('@')")

    match = _GITHUB_HTTPS_RE.fullmatch(candidate)
    if match is None:
        match = _OWNER_REPO_SHORTHAND_RE.fullmatch(candidate)
    if match is None:
        raise ValueError(
            "Repository must be a valid GitHub HTTPS URL or owner/repo identifier"
        )

    owner = match.group("owner")
    repo = match.group("repo")
    if owner in {".", ".."} or repo in {".", ".."}:
        raise ValueError("Invalid repository owner or name")

    canonical_url = f"https://github.com/{owner}/{repo}.git"
    return owner, repo, canonical_url


def validate_repo_url(repo_url: str, *, allow_local_test_path: bool = False) -> str:
    """Validate repository URL strictly against GitHub HTTPS (or local test bare repo path)."""
    cleaned = repo_url.strip()
    if not cleaned:
        raise ValueError("Repository URL must not be empty")
    if cleaned.startswith("-"):
        raise ValueError("Repository URL must not start with '-'")
    if "@" in cleaned:
        raise ValueError("Repository URL must not contain embedded userinfo ('@')")

    lowered = cleaned.lower()
    if lowered.startswith(("file://", "ssh://", "ext::", "git://", "http://")):
        raise ValueError(f"Unsupported or insecure git transport protocol in URL: {cleaned}")

    if _GITHUB_HTTPS_RE.fullmatch(cleaned):
        return cleaned

    if allow_local_test_path:
        path = Path(cleaned)
        if path.exists() and path.is_dir():
            return str(path)

    raise ValueError(
        "Repository URL must match https://github.com/<owner>/<repo>(.git)?"
    )


def validate_branch_name(branch: str) -> str:
    """Validate git branch/ref name, blocking leading-dash git option injection."""
    cleaned = branch.strip()
    if not cleaned:
        raise ValueError("Branch name must not be empty")
    if cleaned.startswith(("-", "/")) or cleaned.endswith(("/", ".lock", ".")):
        raise ValueError(f"Invalid git branch name: {cleaned}")
    if any(ch in _FORBIDDEN_BRANCH_CHARS or ord(ch) < 32 for ch in cleaned):
        raise ValueError(f"Branch name contains forbidden characters: {cleaned}")
    if not _SAFE_BRANCH_RE.fullmatch(cleaned):
        raise ValueError(f"Invalid git branch name: {cleaned}")
    return cleaned


def verify_clean_git_config(repo_dir: Path, token: str | None = None) -> None:
    """Assert `.git/config` contains zero embedded credentials or raw tokens."""
    git_config_path = repo_dir / ".git" / "config"
    if not git_config_path.is_file():
        raise RuntimeError(f"Cloned repository missing .git/config at {repo_dir}")

    content = git_config_path.read_text(encoding="utf-8", errors="replace")
    if token and token in content:
        raise RuntimeError("Credential leak detected: raw token found in .git/config")

    for line in content.splitlines():
        stripped = line.strip()
        if stripped.lower().startswith("url") and "=" in stripped:
            _, url_val = stripped.split("=", 1)
            if "@" in url_val:
                raise RuntimeError(
                    "Credential leak detected: remote URL in .git/config contains '@'"
                )


def _build_minimal_git_env(askpass_path: Path | None, token: str | None) -> dict[str, str]:
    """Construct a minimal allowlisted environment for git subprocesses."""
    env: dict[str, str] = {
        "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_ALLOW_PROTOCOL": "https:file" if sys.platform == "win32" else "https",
    }
    for key in ("HOME", "USERPROFILE", "TMP", "TEMP", "SYSTEMROOT", "COMSPEC", "WINDIR"):
        val = os.environ.get(key)
        if val:
            env[key] = val

    if askpass_path is not None and token:
        env["GIT_ASKPASS"] = str(askpass_path)
        env["CROWBAR_GIT_TOKEN"] = token
    return env


def _create_askpass_helper(tmp_dir: Path) -> Path:
    """Create a platform-specific ephemeral GIT_ASKPASS script."""
    if sys.platform == "win32":
        script_path = tmp_dir / "askpass.cmd"
        script_path.write_text("@echo off\r\necho(%CROWBAR_GIT_TOKEN%\r\n", encoding="ascii")
        os.chmod(script_path, stat.S_IRUSR | stat.S_IWUSR | stat.S_IXUSR)
        return script_path

    script_path = tmp_dir / "askpass.sh"
    with script_path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write('#!/bin/sh\nprintf "%s\\n" "$CROWBAR_GIT_TOKEN"\n')
    os.chmod(script_path, 0o700)
    return script_path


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
        "git",
        "-c",
        "credential.helper=",
        *args,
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


@contextlib.contextmanager
def _askpass_context(
    token: str | None,
    scrubber: SecretScrubber,
):
    if token:
        scrubber.register_secret(token)
    tmp_dir = Path(tempfile.mkdtemp(prefix="crowbar-askpass-"))
    try:
        askpass_path = _create_askpass_helper(tmp_dir) if token else None
        yield _build_minimal_git_env(askpass_path, token)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


async def preflight_ls_remote(
    repo_url: str,
    branch: str,
    token: str | None,
    scrubber: SecretScrubber,
    *,
    allow_local_test_path: bool = False,
) -> str | None:
    """Validate remote repository/branch reachability using ephemeral GIT_ASKPASS."""
    safe_url = validate_repo_url(repo_url, allow_local_test_path=allow_local_test_path)
    safe_branch = validate_branch_name(branch)
    with _askpass_context(token, scrubber) as env:
        out = await _run_git(
            ["ls-remote", "--heads", "--", safe_url, safe_branch],
            env=env,
            scrubber=scrubber,
            allow_local_protocol=allow_local_test_path,
        )
    for line in out.splitlines():
        parts = line.split()
        if parts:
            return parts[0]
    return None


async def shallow_clone_with_askpass(
    repo_url: str,
    branch: str,
    dest_dir: Path,
    token: str | None = None,
    scrubber: SecretScrubber | None = None,
    *,
    allow_local_test_path: bool = False,
) -> CloneResult:
    """Perform a host-side shallow clone pinned to `base_commit_sha` without .git/config secrets."""
    active_scrubber = scrubber or SecretScrubber()
    safe_url = validate_repo_url(repo_url, allow_local_test_path=allow_local_test_path)
    safe_branch = validate_branch_name(branch)

    dest_dir.parent.mkdir(parents=True, exist_ok=True)

    with _askpass_context(token, active_scrubber) as env:
        await _run_git(
            [
                "clone",
                "--depth",
                "1",
                "--branch",
                safe_branch,
                "--single-branch",
                "--",
                safe_url,
                str(dest_dir),
            ],
            env=env,
            scrubber=active_scrubber,
            allow_local_protocol=allow_local_test_path,
        )
        verify_clean_git_config(dest_dir, token=token)
        head_sha = (
            await _run_git(
                ["-C", str(dest_dir), "rev-parse", "HEAD"],
                env=env,
                scrubber=active_scrubber,
                allow_local_protocol=allow_local_test_path,
            )
        ).strip()

    file_count = 0
    python_file_count = 0
    for item in dest_dir.rglob("*"):
        if ".git" in item.parts:
            continue
        if item.is_file():
            file_count += 1
            if item.suffix == ".py":
                python_file_count += 1

    return CloneResult(
        base_commit_sha=head_sha,
        branch=safe_branch,
        file_count=file_count,
        python_file_count=python_file_count,
    )
