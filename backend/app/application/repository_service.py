from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import TYPE_CHECKING

from app.domain.enums import IndexingJobType
from app.domain.repository_url import validate_repository_url

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

    from app.infrastructure.models.indexing_job import IndexingJob
    from app.infrastructure.models.repository import Repository
    from app.infrastructure.repository_store import RepositoryStore


@dataclass(frozen=True)
class RepositoryRegistration:
    """The records created when a repository is registered for indexing."""

    repository: Repository
    indexing_job: IndexingJob


@dataclass(frozen=True)
class RepositoryIndexStatus:
    """A repository's lifecycle state and its most recent indexing job."""

    repository: Repository
    indexing_job: IndexingJob | None


class OwnerNotFound(ValueError):
    """Raised when repository registration references a missing owner."""


class RepositoryNotFound(ValueError):
    """Raised when an owner-scoped repository cannot be found."""


class RepositoryService:
    """Coordinate repository-registration application workflows."""

    def __init__(self, db: Session, store: RepositoryStore) -> None:
        self._db = db
        self._store = store

    def register_repository(
        self,
        *,
        owner_id: uuid.UUID,
        name: str,
        url: str,
        branch: str | None = None,
    ) -> RepositoryRegistration:
        """Create a pending repository and its initial pending indexing job."""

        validated_url = validate_repository_url(url)

        self._require_owner(owner_id)

        try:
            repository = self._store.create_repository(
                owner_id=owner_id,
                name=name,
                url=validated_url,
                branch=branch,
            )
            indexing_job = self._store.create_indexing_job(
                repository_id=repository.id,
                job_type=IndexingJobType.INITIAL,
            )
            self._db.commit()

        except Exception:
            self._db.rollback()
            raise

        return RepositoryRegistration(
            repository=repository,
            indexing_job=indexing_job,
        )

    def list_repositories(self, *, owner_id: uuid.UUID) -> list[Repository]:
        """Return all repositories belonging to an existing owner."""

        self._require_owner(owner_id)

        return self._store.list_repositories_for_owner(owner_id=owner_id)

    def get_repository(
        self,
        *,
        owner_id: uuid.UUID,
        repository_id: uuid.UUID,
    ) -> Repository:
        """Return an owner-scoped repository or raise a not-found error."""

        self._require_owner(owner_id)

        repository = self._store.get_repository_for_owner(
            repository_id=repository_id,
            owner_id=owner_id,
        )

        if repository is None:
            raise RepositoryNotFound(
                "Repository does not exist or does not belong to the owner."
            )

        return repository

    def delete_repository(
        self,
        *,
        owner_id: uuid.UUID,
        repository_id: uuid.UUID,
    ) -> None:
        """Delete an owner-scoped repository and its related indexing jobs."""

        repository = self.get_repository(
            owner_id=owner_id,
            repository_id=repository_id,
        )

        try:
            self._store.delete_repository(repository)
            self._db.commit()

        except Exception:
            self._db.rollback()
            raise

    def get_index_status(
        self,
        *,
        owner_id: uuid.UUID,
        repository_id: uuid.UUID,
    ) -> RepositoryIndexStatus:
        """Return a repository and its most recently created indexing job."""

        repository = self.get_repository(
            owner_id=owner_id,
            repository_id=repository_id,
        )
        indexing_job = self._store.get_latest_indexing_job_for_repository(
            repository_id=repository.id,
        )

        return RepositoryIndexStatus(
            repository=repository,
            indexing_job=indexing_job,
        )

    def _require_owner(self, owner_id: uuid.UUID) -> None:
        """Raise when an operation references a user that does not exist."""

        if self._store.get_user_by_id(owner_id) is None:
            raise OwnerNotFound("Repository owner does not exist.")
