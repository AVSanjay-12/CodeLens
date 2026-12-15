import subprocess
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.infrastructure.repository_acquirer import (
    GitRepositoryManager,
    RepositoryAcquisitionError,
    RepositorySnapshotAlreadyExists,
)


def git(*arguments: str, cwd: Path) -> str:
    """Run Git for a local test repository and return its output."""

    result = subprocess.run(
        ["git", *arguments],
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
    )

    return result.stdout.strip()


def create_source_repository(tmp_path: Path) -> tuple[Path, str]:
    """Create a local Git repository with a committed main branch."""

    source_path = tmp_path / "source"
    source_path.mkdir()
    git("init", "--initial-branch", "main", cwd=source_path)
    git("config", "user.email", "test@example.com", cwd=source_path)
    git("config", "user.name", "CodeLens Test", cwd=source_path)
    (source_path / "README.md").write_text("main branch\n")
    git("add", "README.md", cwd=source_path)
    git("commit", "-m", "Initial commit", cwd=source_path)

    return source_path, git("rev-parse", "HEAD", cwd=source_path)


def repository(*, url: str, branch: str | None = None):
    """Return the minimal repository data needed by the acquirer."""

    return SimpleNamespace(id=uuid.uuid4(), url=url, branch=branch)


def test_acquire_clones_default_branch_into_an_isolated_snapshot(
    tmp_path: Path,
):
    source_path, commit_sha = create_source_repository(tmp_path)
    manager = GitRepositoryManager(
        storage_path=tmp_path / "snapshots",
        clone_timeout_seconds=10,
    )
    source_repository = repository(url=str(source_path))

    snapshot = manager.acquire(source_repository)

    assert snapshot.path == tmp_path / "snapshots" / str(source_repository.id)
    assert snapshot.path.is_dir()
    assert (snapshot.path / "README.md").read_text() == "main branch\n"
    assert snapshot.commit_sha == commit_sha
    assert snapshot.branch == "main"


def test_acquire_checks_out_the_requested_branch(tmp_path: Path):
    source_path, _ = create_source_repository(tmp_path)
    git("checkout", "-b", "release", cwd=source_path)
    (source_path / "RELEASE.md").write_text("release branch\n")
    git("add", "RELEASE.md", cwd=source_path)
    git("commit", "-m", "Release commit", cwd=source_path)
    release_commit = git("rev-parse", "HEAD", cwd=source_path)
    git("checkout", "main", cwd=source_path)
    manager = GitRepositoryManager(
        storage_path=tmp_path / "snapshots",
        clone_timeout_seconds=10,
    )

    snapshot = manager.acquire(
        repository(url=str(source_path), branch="release")
    )

    assert snapshot.branch == "release"
    assert snapshot.commit_sha == release_commit
    assert (snapshot.path / "RELEASE.md").read_text() == "release branch\n"


def test_acquire_keeps_repository_snapshots_isolated(tmp_path: Path):
    source_path, _ = create_source_repository(tmp_path)
    manager = GitRepositoryManager(
        storage_path=tmp_path / "snapshots",
        clone_timeout_seconds=10,
    )

    first_snapshot = manager.acquire(repository(url=str(source_path)))
    second_snapshot = manager.acquire(repository(url=str(source_path)))

    assert first_snapshot.path != second_snapshot.path
    assert first_snapshot.path.is_dir()
    assert second_snapshot.path.is_dir()


def test_acquire_cleans_up_when_requested_branch_does_not_exist(
    tmp_path: Path,
):
    source_path, _ = create_source_repository(tmp_path)
    storage_path = tmp_path / "snapshots"
    manager = GitRepositoryManager(
        storage_path=storage_path,
        clone_timeout_seconds=10,
    )
    source_repository = repository(url=str(source_path), branch="missing")

    with pytest.raises(RepositoryAcquisitionError):
        manager.acquire(source_repository)

    assert not (storage_path / str(source_repository.id)).exists()
    assert not list(storage_path.glob(f"{source_repository.id}-*"))


def test_acquire_refuses_to_overwrite_an_existing_snapshot(tmp_path: Path):
    source_path, _ = create_source_repository(tmp_path)
    storage_path = tmp_path / "snapshots"
    manager = GitRepositoryManager(
        storage_path=storage_path,
        clone_timeout_seconds=10,
    )
    source_repository = repository(url=str(source_path))

    manager.acquire(source_repository)

    with pytest.raises(RepositorySnapshotAlreadyExists):
        manager.acquire(source_repository)


def test_acquire_cleans_up_when_clone_times_out(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    storage_path = tmp_path / "snapshots"
    source_repository = repository(url="https://example.com/org/repo.git")

    def raise_timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd=args[0], timeout=kwargs["timeout"])

    monkeypatch.setattr(subprocess, "run", raise_timeout)
    manager = GitRepositoryManager(
        storage_path=storage_path,
        clone_timeout_seconds=10,
    )

    with pytest.raises(RepositoryAcquisitionError, match="timed out"):
        manager.acquire(source_repository)

    assert not (storage_path / str(source_repository.id)).exists()
    assert not list(storage_path.glob(f"{source_repository.id}-*"))


def test_acquire_disables_interactive_git_prompts_and_uses_timeout(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    observed_calls: list[tuple[tuple[str, ...], dict]] = []

    def fake_run(command, **kwargs):
        observed_calls.append((tuple(command), kwargs))

        if command[1] == "clone":
            (Path(command[-1]) / ".git").mkdir()

        if command[-2:] == ("branch", "--show-current"):
            stdout = "main\n"
        elif command[-2:] == ("rev-parse", "HEAD"):
            stdout = "abc123\n"
        else:
            stdout = ""

        return subprocess.CompletedProcess(command, 0, stdout=stdout, stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    manager = GitRepositoryManager(
        storage_path=tmp_path / "snapshots",
        clone_timeout_seconds=17,
    )

    snapshot = manager.acquire(repository(url="https://example.com/org/repo.git"))

    assert snapshot.commit_sha == "abc123"
    assert snapshot.branch == "main"
    assert all(call[1]["timeout"] == 17 for call in observed_calls)
    assert all(
        call[1]["env"]["GIT_TERMINAL_PROMPT"] == "0"
        for call in observed_calls
    )
