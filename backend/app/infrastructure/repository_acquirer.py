from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.infrastructure.models.repository import Repository


class RepositoryAcquisitionError(RuntimeError):
    """Raised when Git cannot create a usable repository snapshot."""


class RepositorySnapshotAlreadyExists(RepositoryAcquisitionError):
    """Raised when a repository already has an acquired snapshot."""


@dataclass(frozen=True)
class RepositorySnapshot:
    """The local Git snapshot acquired for a repository."""

    path: Path
    commit_sha: str
    branch: str


class GitRepositoryManager:
    """Acquire isolated local Git snapshots for registered repositories."""

    def __init__(
        self,
        *,
        storage_path: Path,
        clone_timeout_seconds: int,
    ) -> None:
        self._storage_path = storage_path
        self._clone_timeout_seconds = clone_timeout_seconds

    def acquire(self, repository: Repository) -> RepositorySnapshot:
        """Clone a repository and atomically publish its local snapshot."""

        self._storage_path.mkdir(parents=True, exist_ok=True)

        snapshot_path = self._storage_path / str(repository.id)

        if snapshot_path.exists() or snapshot_path.is_symlink():
            raise RepositorySnapshotAlreadyExists(
                "Repository snapshot already exists."
            )

        temporary_path = Path(
            tempfile.mkdtemp(
                dir=self._storage_path,
                prefix=f"{repository.id}-",
            )
        )

        try:
            self._clone(repository, temporary_path)
            commit_sha = self._git_output(
                "-C",
                str(temporary_path),
                "rev-parse",
                "HEAD",
            )
            branch = self._git_output(
                "-C",
                str(temporary_path),
                "branch",
                "--show-current",
            )
            temporary_path.replace(snapshot_path)

        except Exception:
            shutil.rmtree(temporary_path, ignore_errors=True)
            raise

        return RepositorySnapshot(
            path=snapshot_path,
            commit_sha=commit_sha,
            branch=branch,
        )

    def _clone(self, repository: Repository, destination: Path) -> None:
        command = ["git", "clone", "--quiet"]

        if repository.branch:
            command.extend(
                ["--branch", repository.branch, "--single-branch"]
            )

        command.extend([repository.url, str(destination)])
        self._run_git(*command)

    def _git_output(self, *arguments: str) -> str:
        return self._run_git("git", *arguments).stdout.strip()

    def _run_git(self, *command: str) -> subprocess.CompletedProcess[str]:
        environment = os.environ.copy()
        environment["GIT_TERMINAL_PROMPT"] = "0"

        try:
            return subprocess.run(
                command,
                check=True,
                capture_output=True,
                text=True,
                timeout=self._clone_timeout_seconds,
                env=environment,
            )

        except subprocess.TimeoutExpired as exc:
            raise RepositoryAcquisitionError(
                "Repository acquisition timed out."
            ) from exc

        except subprocess.CalledProcessError as exc:
            raise RepositoryAcquisitionError(
                "Git could not acquire the repository snapshot."
            ) from exc

        except OSError as exc:
            raise RepositoryAcquisitionError(
                "Git is not available to acquire the repository snapshot."
            ) from exc
