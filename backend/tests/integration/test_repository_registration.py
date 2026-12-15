import os
import subprocess
import uuid
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

if not os.environ.get("TEST_DATABASE_URL"):
    pytest.skip(
        "Set TEST_DATABASE_URL to run integration tests.",
        allow_module_level=True,
    )

from app.application.repository_service import (
    OwnerNotFound,
    RepositoryNotFound,
    RepositoryService,
)
from app.application.indexing_job_service import IndexingJobService
from app.domain.enums import IndexingJobStatus, IndexingJobType, RepositoryStatus
from app.infrastructure.models.indexing_job import IndexingJob
from app.infrastructure.models.repository import Repository
from app.infrastructure.models.user import User
from app.infrastructure.repository_acquirer import (
    GitRepositoryManager,
    RepositoryAcquisitionError,
)
from app.infrastructure.repository_store import RepositoryStore


pytestmark = pytest.mark.integration


def create_user(db_session: Session) -> User:
    """Create an owner for a repository-registration test."""

    user = User(email=f"{uuid.uuid4()}@example.test")
    db_session.add(user)
    db_session.flush()

    return user


def git(*arguments: str, cwd: Path) -> str:
    """Run Git while preparing a local integration-test repository."""

    result = subprocess.run(
        ["git", *arguments],
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
    )

    return result.stdout.strip()


def create_git_repository(tmp_path: Path) -> tuple[Path, str]:
    """Create a committed local Git repository for acquisition tests."""

    source_path = tmp_path / "source"
    source_path.mkdir()
    git("init", "--initial-branch", "main", cwd=source_path)
    git("config", "user.email", "test@example.com", cwd=source_path)
    git("config", "user.name", "CodeLens Test", cwd=source_path)
    (source_path / "README.md").write_text("repository snapshot\n")
    git("add", "README.md", cwd=source_path)
    git("commit", "-m", "Initial commit", cwd=source_path)

    return source_path, git("rev-parse", "HEAD", cwd=source_path)


def create_initial_indexing_job(
    db_session: Session,
    *,
    owner_id: uuid.UUID,
    url: str,
    branch: str | None,
) -> tuple[Repository, IndexingJob]:
    """Create records directly for a local-Git indexing integration test."""

    repository = Repository(
        owner_id=owner_id,
        name="local-test-repository",
        url=url,
        branch=branch,
        status=RepositoryStatus.PENDING,
    )
    db_session.add(repository)
    db_session.flush()

    indexing_job = IndexingJob(
        repository_id=repository.id,
        type=IndexingJobType.INITIAL,
        status=IndexingJobStatus.PENDING,
        progress=0,
        files_processed=0,
        files_total=0,
    )
    db_session.add(indexing_job)
    db_session.flush()

    return repository, indexing_job


def test_register_repository_persists_related_records(db_session: Session):
    owner = create_user(db_session)
    service = RepositoryService(db_session, RepositoryStore(db_session))

    registration = service.register_repository(
        owner_id=owner.id,
        name="openai-python",
        url="https://github.com/openai/openai-python.git",
        branch="main",
    )

    db_session.expire_all()
    repository = db_session.get(Repository, registration.repository.id)
    indexing_job = db_session.get(IndexingJob, registration.indexing_job.id)

    assert repository is not None
    assert repository.owner_id == owner.id
    assert repository.name == "openai-python"
    assert repository.url == "https://github.com/openai/openai-python.git"
    assert repository.branch == "main"
    assert repository.status is RepositoryStatus.PENDING
    assert indexing_job is not None
    assert indexing_job.repository_id == repository.id
    assert indexing_job.type is IndexingJobType.INITIAL
    assert indexing_job.status is IndexingJobStatus.PENDING


def test_register_repository_with_unknown_owner_persists_nothing(
    db_session: Session,
):
    service = RepositoryService(db_session, RepositoryStore(db_session))

    with pytest.raises(OwnerNotFound):
        service.register_repository(
            owner_id=uuid.uuid4(),
            name="openai-python",
            url="https://github.com/openai/openai-python.git",
        )

    repository_count = db_session.scalar(
        select(func.count()).select_from(Repository)
    )
    indexing_job_count = db_session.scalar(
        select(func.count()).select_from(IndexingJob)
    )

    assert repository_count == 0
    assert indexing_job_count == 0


def test_repository_operations_are_owner_scoped(db_session: Session):
    owner = create_user(db_session)
    other_owner = create_user(db_session)
    service = RepositoryService(db_session, RepositoryStore(db_session))
    registration = service.register_repository(
        owner_id=owner.id,
        name="openai-python",
        url="https://github.com/openai/openai-python.git",
    )

    repositories = service.list_repositories(owner_id=owner.id)
    repository = service.get_repository(
        owner_id=owner.id,
        repository_id=registration.repository.id,
    )
    index_status = service.get_index_status(
        owner_id=owner.id,
        repository_id=registration.repository.id,
    )

    assert [item.id for item in repositories] == [registration.repository.id]
    assert repository.id == registration.repository.id
    assert index_status.repository.id == registration.repository.id
    assert index_status.indexing_job is not None
    assert index_status.indexing_job.id == registration.indexing_job.id

    with pytest.raises(RepositoryNotFound):
        service.get_repository(
            owner_id=other_owner.id,
            repository_id=registration.repository.id,
        )


def test_delete_repository_removes_its_indexing_jobs(db_session: Session):
    owner = create_user(db_session)
    service = RepositoryService(db_session, RepositoryStore(db_session))
    registration = service.register_repository(
        owner_id=owner.id,
        name="openai-python",
        url="https://github.com/openai/openai-python.git",
    )

    service.delete_repository(
        owner_id=owner.id,
        repository_id=registration.repository.id,
    )
    db_session.expire_all()

    repository = db_session.get(Repository, registration.repository.id)
    indexing_job_count = db_session.scalar(
        select(func.count())
        .select_from(IndexingJob)
        .where(IndexingJob.repository_id == registration.repository.id)
    )

    assert repository is None
    assert indexing_job_count == 0


def test_initial_indexing_job_acquires_snapshot_and_records_commit(
    db_session: Session,
    tmp_path: Path,
):
    owner = create_user(db_session)
    source_path, commit_sha = create_git_repository(tmp_path)
    repository, indexing_job = create_initial_indexing_job(
        db_session,
        owner_id=owner.id,
        url=str(source_path),
        branch="main",
    )
    manager = GitRepositoryManager(
        storage_path=tmp_path / "snapshots",
        clone_timeout_seconds=10,
    )
    service = IndexingJobService(
        db_session,
        RepositoryStore(db_session),
        manager,
    )

    result = service.process_initial_job(indexing_job.id)
    db_session.expire_all()
    stored_repository = db_session.get(Repository, repository.id)
    stored_job = db_session.get(IndexingJob, indexing_job.id)

    assert result.snapshot.commit_sha == commit_sha
    assert (result.snapshot.path / "README.md").read_text() == (
        "repository snapshot\n"
    )
    assert stored_repository is not None
    assert stored_repository.status is RepositoryStatus.READY
    assert stored_repository.last_indexed_commit == commit_sha
    assert stored_job is not None
    assert stored_job.status is IndexingJobStatus.COMPLETED
    assert stored_job.progress == 100
    assert stored_job.started_at is not None
    assert stored_job.completed_at is not None


def test_initial_indexing_job_records_acquisition_failure(
    db_session: Session,
    tmp_path: Path,
):
    owner = create_user(db_session)
    source_path, _ = create_git_repository(tmp_path)
    repository, indexing_job = create_initial_indexing_job(
        db_session,
        owner_id=owner.id,
        url=str(source_path),
        branch="missing",
    )
    manager = GitRepositoryManager(
        storage_path=tmp_path / "snapshots",
        clone_timeout_seconds=10,
    )
    service = IndexingJobService(
        db_session,
        RepositoryStore(db_session),
        manager,
    )

    with pytest.raises(RepositoryAcquisitionError):
        service.process_initial_job(indexing_job.id)

    db_session.expire_all()
    stored_repository = db_session.get(Repository, repository.id)
    stored_job = db_session.get(IndexingJob, indexing_job.id)

    assert stored_repository is not None
    assert stored_repository.status is RepositoryStatus.FAILED
    assert stored_job is not None
    assert stored_job.status is IndexingJobStatus.FAILED
    assert stored_job.error == "Git could not acquire the repository snapshot."


def test_pending_initial_job_claim_skips_a_job_locked_by_another_worker(
    integration_engine,
):
    """Verify PostgreSQL row locking prevents duplicate worker claims."""

    seed_session = Session(integration_engine)
    first_worker_session = None
    second_worker_session = None
    owner_id = None
    repository_id = None

    try:
        owner = User(email=f"{uuid.uuid4()}@example.test")
        seed_session.add(owner)
        seed_session.flush()
        owner_id = owner.id
        repository = Repository(
            owner_id=owner.id,
            name="claim-test-repository",
            url="https://github.com/openai/openai-python.git",
            status=RepositoryStatus.PENDING,
        )
        seed_session.add(repository)
        seed_session.flush()
        repository_id = repository.id
        indexing_job = IndexingJob(
            repository_id=repository.id,
            type=IndexingJobType.INITIAL,
            status=IndexingJobStatus.PENDING,
            progress=0,
            files_processed=0,
            files_total=0,
        )
        seed_session.add(indexing_job)
        seed_session.commit()

        first_worker_session = Session(integration_engine)
        second_worker_session = Session(integration_engine)
        first_store = RepositoryStore(first_worker_session)
        second_store = RepositoryStore(second_worker_session)

        first_claim = first_store.claim_next_pending_initial_indexing_job()
        second_claim = second_store.claim_next_pending_initial_indexing_job()

        assert first_claim is not None
        assert first_claim.id == indexing_job.id
        assert second_claim is None

    finally:
        if second_worker_session is not None:
            second_worker_session.rollback()
            second_worker_session.close()

        if first_worker_session is not None:
            first_worker_session.rollback()
            first_worker_session.close()

        seed_session.close()

        if owner_id is not None and repository_id is not None:
            cleanup_session = Session(integration_engine)

            try:
                repository = cleanup_session.get(Repository, repository_id)
                owner = cleanup_session.get(User, owner_id)

                if repository is not None:
                    cleanup_session.delete(repository)

                if owner is not None:
                    cleanup_session.delete(owner)

                cleanup_session.commit()

            finally:
                cleanup_session.close()
