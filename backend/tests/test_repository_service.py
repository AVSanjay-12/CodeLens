import uuid
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.application.repository_service import (
    OwnerNotFound,
    RepositoryNotFound,
    RepositoryService,
)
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


def test_list_repositories_returns_only_the_owner_records():
    owner_id = uuid.uuid4()
    repositories = [SimpleNamespace(id=uuid.uuid4())]
    db = Mock()
    store = Mock()
    store.get_user_by_id.return_value = SimpleNamespace()
    store.list_repositories_for_owner.return_value = repositories
    service = RepositoryService(db, store)

    result = service.list_repositories(owner_id=owner_id)

    assert result == repositories
    store.list_repositories_for_owner.assert_called_once_with(owner_id=owner_id)


def test_get_repository_rejects_a_missing_owner_scoped_repository():
    db = Mock()
    store = Mock()
    store.get_user_by_id.return_value = SimpleNamespace()
    store.get_repository_for_owner.return_value = None
    service = RepositoryService(db, store)

    with pytest.raises(RepositoryNotFound):
        service.get_repository(
            owner_id=uuid.uuid4(),
            repository_id=uuid.uuid4(),
        )


def test_delete_repository_deletes_and_commits():
    owner_id = uuid.uuid4()
    repository = SimpleNamespace(id=uuid.uuid4())
    db = Mock()
    store = Mock()
    store.get_user_by_id.return_value = SimpleNamespace()
    store.get_repository_for_owner.return_value = repository
    service = RepositoryService(db, store)

    service.delete_repository(
        owner_id=owner_id,
        repository_id=repository.id,
    )

    store.delete_repository.assert_called_once_with(repository)
    db.commit.assert_called_once_with()
    db.rollback.assert_not_called()


def test_get_index_status_returns_the_latest_indexing_job():
    owner_id = uuid.uuid4()
    repository = SimpleNamespace(id=uuid.uuid4())
    indexing_job = SimpleNamespace(id=uuid.uuid4())
    db = Mock()
    store = Mock()
    store.get_user_by_id.return_value = SimpleNamespace()
    store.get_repository_for_owner.return_value = repository
    store.get_latest_indexing_job_for_repository.return_value = indexing_job
    service = RepositoryService(db, store)

    result = service.get_index_status(
        owner_id=owner_id,
        repository_id=repository.id,
    )

    assert result.repository is repository
    assert result.indexing_job is indexing_job
    store.get_latest_indexing_job_for_repository.assert_called_once_with(
        repository_id=repository.id,
    )
