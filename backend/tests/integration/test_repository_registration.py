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

from app.application.repository_service import OwnerNotFound, RepositoryService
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
