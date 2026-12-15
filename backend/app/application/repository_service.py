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


class OwnerNotFound(ValueError):
    """Raised when repository registration references a missing owner."""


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

        if self._store.get_user_by_id(owner_id) is None:
            raise OwnerNotFound("Repository owner does not exist.")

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
