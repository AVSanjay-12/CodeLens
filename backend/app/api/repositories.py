from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.application.repository_service import (
    OwnerNotFound,
    RepositoryIndexStatus,
    RepositoryNotFound,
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


class RepositoryIndexStatusResponse(BaseModel):
    """The lifecycle and latest-job status for one repository."""

    repository_id: UUID
    repository_status: RepositoryStatus
    job_status: IndexingJobStatus | None
    progress: int | None
    files_processed: int | None
    files_total: int | None
    error: str | None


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


@router.get("", response_model=list[RepositoryResponse])
def list_repositories(
    owner_id: UUID,
    service: Annotated[RepositoryService, Depends(get_repository_service)],
) -> list[RepositoryResponse]:
    """List repositories belonging to the supplied owner."""

    try:
        repositories = service.list_repositories(owner_id=owner_id)

    except OwnerNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return [_repository_response(repository) for repository in repositories]


@router.get("/{repository_id}", response_model=RepositoryResponse)
def get_repository(
    repository_id: UUID,
    owner_id: UUID,
    service: Annotated[RepositoryService, Depends(get_repository_service)],
) -> RepositoryResponse:
    """Return one repository, scoped to its owner."""

    try:
        repository = service.get_repository(
            owner_id=owner_id,
            repository_id=repository_id,
        )

    except (OwnerNotFound, RepositoryNotFound) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return _repository_response(repository)


@router.delete("/{repository_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_repository(
    repository_id: UUID,
    owner_id: UUID,
    service: Annotated[RepositoryService, Depends(get_repository_service)],
) -> Response:
    """Delete one repository, scoped to its owner."""

    try:
        service.delete_repository(
            owner_id=owner_id,
            repository_id=repository_id,
        )

    except (OwnerNotFound, RepositoryNotFound) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/{repository_id}/index-status",
    response_model=RepositoryIndexStatusResponse,
)
def get_repository_index_status(
    repository_id: UUID,
    owner_id: UUID,
    service: Annotated[RepositoryService, Depends(get_repository_service)],
) -> RepositoryIndexStatusResponse:
    """Return the repository lifecycle state and latest indexing progress."""

    try:
        index_status = service.get_index_status(
            owner_id=owner_id,
            repository_id=repository_id,
        )

    except (OwnerNotFound, RepositoryNotFound) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return _index_status_response(index_status)


def _repository_response(repository) -> RepositoryResponse:
    """Map a persistence model to its stable API representation."""

    return RepositoryResponse(
        id=repository.id,
        name=repository.name,
        url=repository.url,
        branch=repository.branch,
        status=repository.status,
    )


def _index_status_response(
    index_status: RepositoryIndexStatus,
) -> RepositoryIndexStatusResponse:
    """Map repository and job state to the index-status response shape."""

    indexing_job = index_status.indexing_job

    return RepositoryIndexStatusResponse(
        repository_id=index_status.repository.id,
        repository_status=index_status.repository.status,
        job_status=indexing_job.status if indexing_job else None,
        progress=indexing_job.progress if indexing_job else None,
        files_processed=indexing_job.files_processed if indexing_job else None,
        files_total=indexing_job.files_total if indexing_job else None,
        error=indexing_job.error if indexing_job else None,
    )
