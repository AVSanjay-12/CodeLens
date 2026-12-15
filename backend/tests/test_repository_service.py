import uuid
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.application.repository_service import OwnerNotFound, RepositoryService
from app.domain.enums import IndexingJobStatus, IndexingJobType, RepositoryStatus
from app.domain.repository_url import InvalidRepositoryUrl


def test_register_repository_creates_pending_records_and_commits():
    owner_id = uuid.uuid4()
    repository = SimpleNamespace(
        id=uuid.uuid4(),
        status=RepositoryStatus.PENDING,
    )
    indexing_job = SimpleNamespace(status=IndexingJobStatus.PENDING)
    db = Mock()
    store = Mock()
    store.get_user_by_id.return_value = SimpleNamespace()
    store.create_repository.return_value = repository
    store.create_indexing_job.return_value = indexing_job
    service = RepositoryService(db, store)

    result = service.register_repository(
        owner_id=owner_id,
        name="openai-python",
        url="https://github.com/openai/openai-python.git",
        branch="main",
    )

    assert result.repository is repository
    assert result.indexing_job is indexing_job
    assert repository.status is RepositoryStatus.PENDING
    assert indexing_job.status is IndexingJobStatus.PENDING
    store.create_repository.assert_called_once_with(
        owner_id=owner_id,
        name="openai-python",
        url="https://github.com/openai/openai-python.git",
        branch="main",
    )
    store.create_indexing_job.assert_called_once_with(
        repository_id=repository.id,
        job_type=IndexingJobType.INITIAL,
    )
    db.commit.assert_called_once_with()
    db.rollback.assert_not_called()


def test_register_repository_rejects_invalid_url_before_writing():
    db = Mock()
    store = Mock()
    service = RepositoryService(db, store)

    with pytest.raises(InvalidRepositoryUrl):
        service.register_repository(
            owner_id=uuid.uuid4(),
            name="openai-python",
            url="not a repository URL",
        )

    store.create_repository.assert_not_called()
    store.create_indexing_job.assert_not_called()
    db.commit.assert_not_called()
    db.rollback.assert_not_called()


def test_register_repository_rolls_back_when_persistence_fails():
    db = Mock()
    store = Mock()
    store.get_user_by_id.return_value = SimpleNamespace()
    store.create_repository.return_value = SimpleNamespace(id=uuid.uuid4())
    store.create_indexing_job.side_effect = RuntimeError("Database write failed")
    service = RepositoryService(db, store)

    with pytest.raises(RuntimeError, match="Database write failed"):
        service.register_repository(
            owner_id=uuid.uuid4(),
            name="openai-python",
            url="https://github.com/openai/openai-python.git",
        )

    db.commit.assert_not_called()
    db.rollback.assert_called_once_with()


def test_register_repository_rejects_unknown_owner_before_writing():
    db = Mock()
    store = Mock()
    store.get_user_by_id.return_value = None
    service = RepositoryService(db, store)

    with pytest.raises(OwnerNotFound, match="Repository owner does not exist"):
        service.register_repository(
            owner_id=uuid.uuid4(),
            name="openai-python",
            url="https://github.com/openai/openai-python.git",
        )

    store.create_repository.assert_not_called()
    store.create_indexing_job.assert_not_called()
    db.commit.assert_not_called()
    db.rollback.assert_not_called()
