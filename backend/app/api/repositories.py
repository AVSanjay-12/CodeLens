from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.application.repository_service import (
    OwnerNotFound,
    RepositoryService,
)
from app.domain.enums import IndexingJobStatus, IndexingJobType, RepositoryStatus
from app.domain.repository_url import InvalidRepositoryUrl
from app.infrastructure.database import get_db
from app.infrastructure.repository_store import RepositoryStore


router = APIRouter(prefix="/repositories", tags=["Repositories"])


class CreateRepositoryRequest(BaseModel):
    """The repository details accepted by the registration endpoint."""

    owner_id: UUID
    name: Annotated[str, Field(min_length=1, max_length=255)]
    url: Annotated[str, Field(min_length=1, max_length=2048)]
    branch: Annotated[str | None, Field(max_length=255)] = None


class RepositoryResponse(BaseModel):
    """The public representation of a registered repository."""

    id: UUID
    name: str
    url: str
    branch: str | None
    status: RepositoryStatus


class IndexingJobResponse(BaseModel):
    """The public representation of the initial indexing job."""

    id: UUID
    type: IndexingJobType
    status: IndexingJobStatus


class RepositoryRegistrationResponse(BaseModel):
    """The records created by a repository registration request."""

    repository: RepositoryResponse
    indexing_job: IndexingJobResponse


def get_repository_service(
    db: Annotated[Session, Depends(get_db)],
) -> RepositoryService:
    """Construct the service and its persistence collaborator per request."""

    return RepositoryService(db, RepositoryStore(db))


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=RepositoryRegistrationResponse,
)
def create_repository(
    payload: CreateRepositoryRequest,
    service: Annotated[RepositoryService, Depends(get_repository_service)],
) -> RepositoryRegistrationResponse:
    """Register a repository and create its initial indexing job."""

    try:
        registration = service.register_repository(
            owner_id=payload.owner_id,
            name=payload.name,
            url=payload.url,
            branch=payload.branch,
        )

    except InvalidRepositoryUrl as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    except OwnerNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return RepositoryRegistrationResponse(
        repository=RepositoryResponse(
            id=registration.repository.id,
            name=registration.repository.name,
            url=registration.repository.url,
            branch=registration.repository.branch,
            status=registration.repository.status,
        ),
        indexing_job=IndexingJobResponse(
            id=registration.indexing_job.id,
            type=registration.indexing_job.type,
            status=registration.indexing_job.status,
        ),
    )
