import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.enums import IndexingJobType, RepositoryStatus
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
