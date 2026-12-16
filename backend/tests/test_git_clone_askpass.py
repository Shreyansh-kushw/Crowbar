"""Integration and security tests for GIT_ASKPASS shallow cloning and WorkspaceManager."""

from __future__ import annotations

import os
import tempfile
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from crowbar.security.scrubber import SecretScrubber
from crowbar.services.git_ops import (
    parse_github_repo_input,
    shallow_clone_with_askpass,
    validate_branch_name,
    validate_repo_url,
    verify_clean_git_config,
)
from crowbar.services.workspace import WorkspaceManager


@pytest.mark.parametrize(
    "bad_url",
    [
        "",
        "-upload-pack=evil",
        "file:///etc/passwd",
        "ssh://git@github.com/org/repo.git",
        "ext::sh -c id",
        "git://github.com/org/repo.git",
        "http://github.com/org/repo.git",
        "https://ghp_secret@github.com/org/repo.git",
        "https://x-access-token:tok@github.com/org/repo.git",
        "https://gitlab.com/org/repo.git",
    ],
)
def test_validate_repo_url_blocks_injection_and_credentials(bad_url: str) -> None:
    with pytest.raises(ValueError):
        validate_repo_url(bad_url)


def test_validate_repo_url_and_parse_accept_clean_github_inputs() -> None:
    assert validate_repo_url("https://github.com/acme/legacy-py") == (
        "https://github.com/acme/legacy-py"
    )
    assert validate_repo_url("https://github.com/acme/legacy-py.git") == (
        "https://github.com/acme/legacy-py.git"
    )
    owner, repo, canonical = parse_github_repo_input("acme/legacy-py")
    assert (owner, repo, canonical) == (
        "acme",
        "legacy-py",
        "https://github.com/acme/legacy-py.git",
    )


@pytest.mark.parametrize(
    "bad_branch",
    [
        "",
        "--upload-pack=evil",
        "-main",
        "main..dev",
        "feat//bad",
        "/leading",
        "trailing/",
        "branch.lock",
        "branch with space",
        "branch:ref",
    ],
)
def test_validate_branch_name_blocks_option_injection(bad_branch: str) -> None:
    with pytest.raises(ValueError):
        validate_branch_name(bad_branch)


async def test_shallow_clone_pins_sha_cleans_askpass_and_leaves_clean_git_config(
    temp_git_repo: dict[str, Any],
    tmp_path: Path,
    scrubber: SecretScrubber,
) -> None:
    dest_dir = tmp_path / "run_clone" / "repo"
    fake_pat = "ghp_ExampleCloneTokenSecret1234567890"
    before_temp_dirs = set(Path(tempfile.gettempdir()).glob("crowbar-askpass-*"))

    result = await shallow_clone_with_askpass(
        repo_url=str(temp_git_repo["bare_path"]),
        branch=str(temp_git_repo["branch"]),
        dest_dir=dest_dir,
        token=fake_pat,
        scrubber=scrubber,
        allow_local_test_path=True,
    )

    assert result.base_commit_sha == temp_git_repo["head_sha"]
    assert result.branch == "main"
    assert result.file_count >= 2

    git_config = (dest_dir / ".git" / "config").read_text(encoding="utf-8")
    assert fake_pat not in git_config
    assert "@" not in git_config
    verify_clean_git_config(dest_dir, token=fake_pat)

    after_temp_dirs = set(Path(tempfile.gettempdir()).glob("crowbar-askpass-*"))
    assert after_temp_dirs - before_temp_dirs == set()


async def test_failed_private_clone_scrubs_pat_and_cleans_temp_dir(
    tmp_path: Path,
    scrubber: SecretScrubber,
) -> None:
    fake_pat = "ghp_FailingPrivateCloneSecret987654321"
    missing_bare_dir = tmp_path / "nonexistent_repo.git"
    missing_bare_dir.mkdir()
    dest_dir = tmp_path / "failed_clone" / "repo"
    before_temp_dirs = set(Path(tempfile.gettempdir()).glob("crowbar-askpass-*"))

    with pytest.raises(RuntimeError) as exc_info:
        await shallow_clone_with_askpass(
            repo_url=str(missing_bare_dir),
            branch="main",
            dest_dir=dest_dir,
            token=fake_pat,
            scrubber=scrubber,
            allow_local_test_path=True,
        )

    assert fake_pat not in str(exc_info.value)
    after_temp_dirs = set(Path(tempfile.gettempdir()).glob("crowbar-askpass-*"))
    assert after_temp_dirs - before_temp_dirs == set()


def test_verify_clean_git_config_rejects_leaked_credentials(tmp_path: Path) -> None:
    repo = tmp_path / "leaked"
    (repo / ".git").mkdir(parents=True)
    (repo / ".git" / "config").write_text(
        '[remote "origin"]\n\turl = https://ghp_secret123@github.com/org/repo.git\n',
        encoding="utf-8",
    )
    with pytest.raises(RuntimeError, match="Credential leak"):
        verify_clean_git_config(repo, token="ghp_secret123")


def test_workspace_manager_clean_delete_and_ttl_prune(tmp_path: Path) -> None:
    manager = WorkspaceManager(tmp_path / "workspaces", ttl_hours=24)
    run_id = uuid.uuid4()

    repo = manager.prepare_clean_repo_dir(run_id)
    repo.mkdir(parents=True, exist_ok=True)
    (repo / "stale.txt").write_text("partial", encoding="utf-8")
    reprepared = manager.prepare_clean_repo_dir(run_id)
    assert reprepared == repo
    assert not (reprepared / "stale.txt").exists()

    old_run = uuid.uuid4()
    old_root = manager.run_root(old_run)
    old_root.mkdir(parents=True)
    old_ts = (datetime.now(UTC) - timedelta(hours=30)).timestamp()
    os.utime(old_root, (old_ts, old_ts))

    fresh_run = uuid.uuid4()
    fresh_root = manager.run_root(fresh_run)
    fresh_root.mkdir(parents=True)

    pruned = manager.prune_expired_workspaces()
    assert pruned == [str(old_run)]
    assert not old_root.exists()
    assert fresh_root.exists()

    assert manager.delete_run_workspace(fresh_run) is True
    assert not fresh_root.exists()
    assert manager.delete_run_workspace(fresh_run) is False
