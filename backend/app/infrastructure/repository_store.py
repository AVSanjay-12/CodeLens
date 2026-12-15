import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.enums import (
    IndexingJobStatus,
    IndexingJobType,
    RepositoryStatus,
)
from app.infrastructure.models.indexing_job import IndexingJob
from app.infrastructure.models.repository import Repository
from app.infrastructure.models.user import User


class RepositoryStore:
    """Persist and retrieve repository and indexing-job records."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def create_repository(
        self,
        *,
        owner_id: uuid.UUID,
        name: str,
        url: str,
        branch: str | None = None,
    ) -> Repository:
        """Create a repository record without committing the transaction."""

        repository = Repository(
            owner_id=owner_id,
            name=name,
            url=url,
            branch=branch,
        )

        self._db.add(repository)
        self._db.flush()

        return repository

    def get_user_by_id(self, user_id: uuid.UUID) -> User | None:
        """Return a user by primary key, if it exists."""

        return self._db.get(User, user_id)

    def get_repository_for_owner(
        self,
        *,
        repository_id: uuid.UUID,
        owner_id: uuid.UUID,
    ) -> Repository | None:
        """Return a repository only when it belongs to the supplied owner."""

        statement = select(Repository).where(
            Repository.id == repository_id,
            Repository.owner_id == owner_id,
        )

        return self._db.scalar(statement)

    def list_repositories_for_owner(
        self,
        *,
        owner_id: uuid.UUID,
    ) -> list[Repository]:
        """Return an owner's repositories, newest first."""

        statement = (
            select(Repository)
            .where(Repository.owner_id == owner_id)
            .order_by(Repository.created_at.desc())
        )

        return list(self._db.scalars(statement))

    def delete_repository(self, repository: Repository) -> None:
        """Delete a repository and its cascade-related records without commit."""

        self._db.delete(repository)
        self._db.flush()

    def update_repository_status(
        self,
        repository: Repository,
        status: RepositoryStatus,
    ) -> Repository:
        """Persist a repository status change without committing."""

        repository.status = status
        self._db.flush()

        return repository

    def update_last_indexed_commit(
        self,
        repository: Repository,
        commit: str,
    ) -> Repository:
        """Record the Git commit represented by the latest successful index."""

        repository.last_indexed_commit = commit
        self._db.flush()

        return repository

    def get_repository_by_id(
        self,
        repository_id: uuid.UUID,
    ) -> Repository | None:
        """Return a repository by primary key for internal job processing."""

        return self._db.get(Repository, repository_id)

    def create_indexing_job(
        self,
        *,
        repository_id: uuid.UUID,
        job_type: IndexingJobType,
    ) -> IndexingJob:
        """Create an indexing-job record without committing."""

        indexing_job = IndexingJob(
            repository_id=repository_id,
            type=job_type,
        )

        self._db.add(indexing_job)
        self._db.flush()

        return indexing_job

    def get_indexing_job_by_id(
        self,
        job_id: uuid.UUID,
    ) -> IndexingJob | None:
        """Return an indexing job by primary key for internal processing."""

        return self._db.get(IndexingJob, job_id)

    def claim_next_pending_initial_indexing_job(self) -> IndexingJob | None:
        """Lock and return the next eligible initial indexing job."""

        statement = (
            select(IndexingJob)
            .join(
                Repository,
                IndexingJob.repository_id == Repository.id,
            )
            .where(
                IndexingJob.type == IndexingJobType.INITIAL,
                IndexingJob.status == IndexingJobStatus.PENDING,
                Repository.status == RepositoryStatus.PENDING,
            )
            .order_by(IndexingJob.created_at.asc())
            .with_for_update(of=IndexingJob, skip_locked=True)
            .limit(1)
        )

        return self._db.scalar(statement)

    def update_indexing_job(
        self,
        indexing_job: IndexingJob,
        *,
        status: IndexingJobStatus,
        progress: int,
        error: str | None,
        started_at: datetime | None,
        completed_at: datetime | None,
    ) -> IndexingJob:
        """Persist an indexing job's lifecycle and progress fields."""

        indexing_job.status = status
        indexing_job.progress = progress
        indexing_job.error = error
        indexing_job.started_at = started_at
        indexing_job.completed_at = completed_at
        self._db.flush()

        return indexing_job

    def get_indexing_job_for_repository(
        self,
        *,
        job_id: uuid.UUID,
        repository_id: uuid.UUID,
    ) -> IndexingJob | None:
        """Return an indexing job only when it belongs to the repository."""

        statement = select(IndexingJob).where(
            IndexingJob.id == job_id,
            IndexingJob.repository_id == repository_id,
        )

        return self._db.scalar(statement)

    def list_indexing_jobs_for_repository(
        self,
        *,
        repository_id: uuid.UUID,
    ) -> list[IndexingJob]:
        """Return a repository's indexing jobs, newest first."""

        statement = (
            select(IndexingJob)
            .where(IndexingJob.repository_id == repository_id)
            .order_by(IndexingJob.created_at.desc())
        )

        return list(self._db.scalars(statement))

    def get_latest_indexing_job_for_repository(
        self,
        *,
        repository_id: uuid.UUID,
    ) -> IndexingJob | None:
        """Return the most recently created indexing job for a repository."""

        statement = (
            select(IndexingJob)
            .where(IndexingJob.repository_id == repository_id)
            .order_by(IndexingJob.created_at.desc())
            .limit(1)
        )

        return self._db.scalar(statement)
