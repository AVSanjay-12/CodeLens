import uuid
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.application.indexing_job_service import (
    IndexingJobNotFound,
    IndexingJobService,
    InvalidInitialIndexingJob,
    RepositoryForIndexingJobNotFound,
)
from app.domain.enums import (
    IndexingJobStatus,
    IndexingJobType,
    RepositoryStatus,
)
from app.infrastructure.repository_acquirer import RepositoryAcquisitionError


def pending_records(
    *,
    job_type: IndexingJobType = IndexingJobType.INITIAL,
    job_status: IndexingJobStatus = IndexingJobStatus.PENDING,
    repository_status: RepositoryStatus = RepositoryStatus.PENDING,
):
    repository = SimpleNamespace(
        id=uuid.uuid4(),
        status=repository_status,
        last_indexed_commit=None,
    )
    indexing_job = SimpleNamespace(
        id=uuid.uuid4(),
        repository_id=repository.id,
        type=job_type,
        status=job_status,
        progress=0,
        error=None,
        started_at=None,
        completed_at=None,
    )

    return repository, indexing_job


def configured_service(repository, indexing_job):
    db = Mock()
    store = Mock()
    manager = Mock()
    store.get_indexing_job_by_id.return_value = indexing_job
    store.get_repository_by_id.return_value = repository

    def update_repository_status(record, status):
        record.status = status
        return record

    def update_last_indexed_commit(record, commit):
        record.last_indexed_commit = commit
        return record

    def update_indexing_job(record, **changes):
        for field, value in changes.items():
            setattr(record, field, value)

        return record

    store.update_repository_status.side_effect = update_repository_status
    store.update_last_indexed_commit.side_effect = update_last_indexed_commit
    store.update_indexing_job.side_effect = update_indexing_job

    return IndexingJobService(db, store, manager), db, store, manager


def test_process_initial_job_acquires_snapshot_and_completes_lifecycle():
    repository, indexing_job = pending_records()
    service, db, store, manager = configured_service(repository, indexing_job)
    snapshot = SimpleNamespace(commit_sha="a" * 40)
    manager.acquire.return_value = snapshot

    result = service.process_initial_job(indexing_job.id)

    assert result.repository is repository
    assert result.indexing_job is indexing_job
    assert result.snapshot is snapshot
    assert repository.status is RepositoryStatus.READY
    assert repository.last_indexed_commit == "a" * 40
    assert indexing_job.status is IndexingJobStatus.COMPLETED
    assert indexing_job.progress == 100
    assert indexing_job.error is None
    assert indexing_job.started_at is not None
    assert indexing_job.completed_at is not None
    manager.acquire.assert_called_once_with(repository)
    assert db.commit.call_count == 2
    db.rollback.assert_not_called()


def test_process_initial_job_marks_records_failed_when_acquisition_fails():
    repository, indexing_job = pending_records()
    service, db, store, manager = configured_service(repository, indexing_job)
    manager.acquire.side_effect = RepositoryAcquisitionError("Clone failed.")

    with pytest.raises(RepositoryAcquisitionError, match="Clone failed"):
        service.process_initial_job(indexing_job.id)

    assert repository.status is RepositoryStatus.FAILED
    assert indexing_job.status is IndexingJobStatus.FAILED
    assert indexing_job.progress == 0
    assert indexing_job.error == "Clone failed."
    assert indexing_job.started_at is not None
    assert indexing_job.completed_at is not None
    assert db.commit.call_count == 2
    db.rollback.assert_not_called()


def test_process_initial_job_rejects_a_non_initial_job():
    repository, indexing_job = pending_records(job_type=IndexingJobType.REINDEX)
    service, db, store, manager = configured_service(repository, indexing_job)

    with pytest.raises(InvalidInitialIndexingJob, match="not an initial"):
        service.process_initial_job(indexing_job.id)

    store.get_repository_by_id.assert_not_called()
    manager.acquire.assert_not_called()
    db.commit.assert_not_called()


def test_process_initial_job_rejects_a_non_pending_job():
    repository, indexing_job = pending_records(
        job_status=IndexingJobStatus.COMPLETED,
    )
    service, db, store, manager = configured_service(repository, indexing_job)

    with pytest.raises(InvalidInitialIndexingJob, match="not pending"):
        service.process_initial_job(indexing_job.id)

    manager.acquire.assert_not_called()
    db.commit.assert_not_called()


def test_process_initial_job_rejects_a_non_pending_repository():
    repository, indexing_job = pending_records(
        repository_status=RepositoryStatus.READY,
    )
    service, db, store, manager = configured_service(repository, indexing_job)

    with pytest.raises(InvalidInitialIndexingJob, match="not pending"):
        service.process_initial_job(indexing_job.id)

    manager.acquire.assert_not_called()
    db.commit.assert_not_called()


def test_process_initial_job_rejects_an_unknown_job_id():
    store = Mock()
    store.get_indexing_job_by_id.return_value = None
    service = IndexingJobService(Mock(), store, Mock())

    with pytest.raises(IndexingJobNotFound):
        service.process_initial_job(uuid.uuid4())


def test_process_initial_job_rejects_a_job_with_missing_repository():
    repository, indexing_job = pending_records()
    service, db, store, manager = configured_service(repository, indexing_job)
    store.get_repository_by_id.return_value = None

    with pytest.raises(RepositoryForIndexingJobNotFound):
        service.process_initial_job(indexing_job.id)

    manager.acquire.assert_not_called()
    db.commit.assert_not_called()


def test_process_next_initial_job_claims_and_processes_one_job():
    repository, indexing_job = pending_records()
    service, db, store, manager = configured_service(repository, indexing_job)
    snapshot = SimpleNamespace(commit_sha="b" * 40)
    store.claim_next_pending_initial_indexing_job.return_value = indexing_job
    manager.acquire.return_value = snapshot

    result = service.process_next_initial_job()

    assert result is not None
    assert result.snapshot is snapshot
    store.claim_next_pending_initial_indexing_job.assert_called_once_with()
    manager.acquire.assert_called_once_with(repository)
    assert db.commit.call_count == 2


def test_process_next_initial_job_returns_none_when_queue_is_empty():
    db = Mock()
    store = Mock()
    store.claim_next_pending_initial_indexing_job.return_value = None
    service = IndexingJobService(db, store, Mock())

    result = service.process_next_initial_job()

    assert result is None
    db.rollback.assert_called_once_with()
