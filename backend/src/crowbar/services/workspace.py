"""Ephemeral run workspace directory manager and TTL pruner."""

from __future__ import annotations

import shutil
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path


class WorkspaceManager:
    """Manage `${CROWBAR_WORKSPACE_DIR}/runs/{run_id}/repo` directories safely."""

    def __init__(self, base_dir: Path, ttl_hours: int = 72) -> None:
        self._base_dir = base_dir
        self._ttl_hours = ttl_hours

    @property
    def runs_dir(self) -> Path:
        return self._base_dir / "runs"

    def run_root(self, run_id: uuid.UUID | str) -> Path:
        """Return the root workspace directory for a run."""
        return self.runs_dir / str(run_id)

    def repo_dir(self, run_id: uuid.UUID | str) -> Path:
        """Return the cloned repository directory for a run."""
        return self.run_root(run_id) / "repo"

    def prepare_clean_repo_dir(self, run_id: uuid.UUID | str) -> Path:
        """Remove any leftover partial clone for `run_id` and return a fresh destination path."""
        root = self.run_root(run_id)
        repo = self.repo_dir(run_id)
        if repo.exists():
            shutil.rmtree(repo, ignore_errors=True)
        root.mkdir(parents=True, exist_ok=True)
        return repo

    def delete_run_workspace(self, run_id: uuid.UUID | str) -> bool:
        """Deterministically delete a run's workspace directory if present."""
        root = self.run_root(run_id)
        if not root.exists():
            return False
        shutil.rmtree(root, ignore_errors=False)
        return True

    def prune_expired_workspaces(self, now: datetime | None = None) -> list[str]:
        """Delete workspace directories whose mtime is older than `ttl_hours`."""
        if not self.runs_dir.exists():
            return []

        reference = now or datetime.now(UTC)
        cutoff = reference - timedelta(hours=self._ttl_hours)
        pruned: list[str] = []

        for entry in self.runs_dir.iterdir():
            if not entry.is_dir():
                continue
            mtime = datetime.fromtimestamp(entry.stat().st_mtime, tz=UTC)
            if mtime < cutoff:
                shutil.rmtree(entry, ignore_errors=False)
                pruned.append(entry.name)

        return pruned
