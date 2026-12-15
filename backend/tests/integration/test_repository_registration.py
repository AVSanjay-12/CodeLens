import os
import uuid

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
from app.domain.enums import IndexingJobStatus, IndexingJobType, RepositoryStatus
from app.infrastructure.models.indexing_job import IndexingJob
from app.infrastructure.models.repository import Repository
from app.infrastructure.models.user import User
from app.infrastructure.repository_store import RepositoryStore


pytestmark = pytest.mark.integration


def create_user(db_session: Session) -> User:
    """Create an owner for a repository-registration test."""

    user = User(email=f"{uuid.uuid4()}@example.test")
    db_session.add(user)
    db_session.flush()

    return user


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
