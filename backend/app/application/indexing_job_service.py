from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from app.domain.enums import (
    IndexingJobStatus,
    IndexingJobType,
    RepositoryStatus,
)
from app.domain.lifecycle import (
    transition_indexing_job,
    transition_repository,
)
from app.infrastructure.repository_acquirer import RepositoryAcquisitionError

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

    from app.infrastructure.models.indexing_job import IndexingJob
    from app.infrastructure.models.repository import Repository
    from app.infrastructure.repository_acquirer import (
        GitRepositoryManager,
        RepositorySnapshot,
    )
    from app.infrastructure.repository_store import RepositoryStore


class IndexingJobNotFound(ValueError):
    """Raised when an indexing job cannot be found."""


class InvalidInitialIndexingJob(ValueError):
    """Raised when a job cannot be processed as a pending initial index."""


class RepositoryForIndexingJobNotFound(ValueError):
    """Raised when an indexing job references a missing repository."""


@dataclass(frozen=True)
class InitialIndexingResult:
    """The completed records and acquired snapshot for an initial index job."""

    repository: Repository
    indexing_job: IndexingJob
    snapshot: RepositorySnapshot


class IndexingJobService:
    """Coordinate lifecycle updates while processing one indexing job."""

    def __init__(
        self,
        db: Session,
        store: RepositoryStore,
        repository_manager: GitRepositoryManager,
    ) -> None:
        self._db = db
        self._store = store
        self._repository_manager = repository_manager

    def process_initial_job(
        self,
        job_id: uuid.UUID,
    ) -> InitialIndexingResult:
        """Acquire a snapshot for one pending initial indexing job."""

        indexing_job = self._get_pending_initial_job(job_id)

        return self._process_initial_job(indexing_job)

    def process_next_initial_job(self) -> InitialIndexingResult | None:
        """Claim and process one pending initial indexing job, if available."""

        indexing_job = self._store.claim_next_pending_initial_indexing_job()

        if indexing_job is None:
            self._db.rollback()
            return None

        return self._process_initial_job(indexing_job)

    def _process_initial_job(
        self,
        indexing_job: IndexingJob,
    ) -> InitialIndexingResult:
        """Run the lifecycle and acquisition flow for an already-loaded job."""

        self._validate_pending_initial_job(indexing_job)
        repository = self._get_pending_repository(indexing_job)

        self._mark_running(repository, indexing_job)

        try:
            snapshot = self._repository_manager.acquire(repository)

        except RepositoryAcquisitionError as exc:
            self._mark_failed(repository, indexing_job, str(exc))
            raise

        except Exception:
            self._mark_failed(
                repository,
                indexing_job,
                "Repository acquisition failed.",
            )
            raise

        self._mark_completed(repository, indexing_job, snapshot)

        return InitialIndexingResult(
            repository=repository,
            indexing_job=indexing_job,
            snapshot=snapshot,
        )

    def _get_pending_initial_job(self, job_id: uuid.UUID) -> IndexingJob:
        indexing_job = self._store.get_indexing_job_by_id(job_id)

        if indexing_job is None:
            raise IndexingJobNotFound("Indexing job does not exist.")

        self._validate_pending_initial_job(indexing_job)

        return indexing_job

    def _validate_pending_initial_job(
        self,
        indexing_job: IndexingJob,
    ) -> None:
        """Ensure a job can enter the initial indexing lifecycle."""

        if indexing_job.type != IndexingJobType.INITIAL:
            raise InvalidInitialIndexingJob(
                "Indexing job is not an initial indexing job."
            )

        if indexing_job.status != IndexingJobStatus.PENDING:
            raise InvalidInitialIndexingJob(
                "Initial indexing job is not pending."
            )

    def _get_pending_repository(self, indexing_job: IndexingJob) -> Repository:
        repository = self._store.get_repository_by_id(
            indexing_job.repository_id
        )

        if repository is None:
            raise RepositoryForIndexingJobNotFound(
                "Repository for indexing job does not exist."
            )

        if repository.status != RepositoryStatus.PENDING:
            raise InvalidInitialIndexingJob(
                "Repository for initial indexing is not pending."
            )

        return repository

    def _mark_running(
        self,
        repository: Repository,
        indexing_job: IndexingJob,
    ) -> None:
        started_at = datetime.now(timezone.utc)

        try:
            self._store.update_repository_status(
                repository,
                transition_repository(
                    repository.status,
                    RepositoryStatus.INDEXING,
                ),
            )
            self._store.update_indexing_job(
                indexing_job,
                status=transition_indexing_job(
                    indexing_job.status,
                    IndexingJobStatus.RUNNING,
                ),
                progress=0,
                error=None,
                started_at=started_at,
                completed_at=None,
            )
            self._db.commit()

        except Exception:
            self._db.rollback()
            raise

    def _mark_completed(
        self,
        repository: Repository,
        indexing_job: IndexingJob,
        snapshot: RepositorySnapshot,
    ) -> None:
        completed_at = datetime.now(timezone.utc)

        try:
            self._store.update_last_indexed_commit(
                repository,
                snapshot.commit_sha,
            )
            self._store.update_repository_status(
                repository,
                transition_repository(
                    repository.status,
                    RepositoryStatus.READY,
                ),
            )
            self._store.update_indexing_job(
                indexing_job,
                status=transition_indexing_job(
                    indexing_job.status,
                    IndexingJobStatus.COMPLETED,
                ),
                progress=100,
                error=None,
                started_at=indexing_job.started_at,
                completed_at=completed_at,
            )
            self._db.commit()

        except Exception:
            self._db.rollback()
            raise

    def _mark_failed(
        self,
        repository: Repository,
        indexing_job: IndexingJob,
        error: str,
    ) -> None:
        completed_at = datetime.now(timezone.utc)

        try:
            self._store.update_repository_status(
                repository,
                transition_repository(
                    repository.status,
                    RepositoryStatus.FAILED,
                ),
            )
            self._store.update_indexing_job(
                indexing_job,
                status=transition_indexing_job(
                    indexing_job.status,
                    IndexingJobStatus.FAILED,
                ),
                progress=indexing_job.progress,
                error=error,
                started_at=indexing_job.started_at,
                completed_at=completed_at,
            )
            self._db.commit()

        except Exception:
            self._db.rollback()
            raise
