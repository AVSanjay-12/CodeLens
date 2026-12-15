import os
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

if not os.environ.get("TEST_DATABASE_URL"):
    pytest.skip(
        "Set TEST_DATABASE_URL to run integration tests.",
        allow_module_level=True,
    )

from app.api.repositories import get_repository_service
from app.application.indexing_job_service import IndexingJobService
from app.application.repository_service import RepositoryService
from app.infrastructure.models.repository import Repository
from app.infrastructure.models.user import User
from app.infrastructure.repository_acquirer import (
    RepositoryAcquisitionError,
    RepositorySnapshot,
)
from app.infrastructure.repository_store import RepositoryStore
from app.main import app
from app.worker import IndexingWorker


pytestmark = pytest.mark.integration


@pytest.fixture
def workflow_client(integration_engine):
    """Use real, independently committed sessions for API requests."""

    def get_test_repository_service():
        db = Session(integration_engine)

        try:
            yield RepositoryService(db, RepositoryStore(db))
        finally:
            db.close()

    app.dependency_overrides[get_repository_service] = (
        get_test_repository_service
    )

    with TestClient(app, raise_server_exceptions=False) as client:
        yield client

    app.dependency_overrides.pop(get_repository_service, None)


@pytest.fixture
def committed_owner(integration_engine):
    """Create and remove a user visible to independent API/worker sessions."""

    db = Session(integration_engine)
    owner = User(email=f"{uuid.uuid4()}@example.test")
    db.add(owner)
    db.commit()
    owner_id = owner.id
    db.close()

    try:
        yield owner_id
    finally:
        cleanup_db = Session(integration_engine)

        try:
            repositories = cleanup_db.scalars(
                select(Repository).where(Repository.owner_id == owner_id)
            ).all()

            for repository in repositories:
                cleanup_db.delete(repository)

            owner = cleanup_db.get(User, owner_id)

            if owner is not None:
                cleanup_db.delete(owner)

            cleanup_db.commit()

        finally:
            cleanup_db.close()


class SuccessfulAcquirer:
    """Materialize a deterministic snapshot without network-dependent Git."""

    def __init__(self, storage_path: Path) -> None:
        self._storage_path = storage_path

    def acquire(self, repository: Repository) -> RepositorySnapshot:
        snapshot_path = self._storage_path / str(repository.id)
        snapshot_path.mkdir(parents=True)
        (snapshot_path / "README.md").write_text("workflow snapshot\n")

        return RepositorySnapshot(
            path=snapshot_path,
            commit_sha="a" * 40,
            branch=repository.branch or "main",
        )


class FailingAcquirer:
    """Represent an external acquisition failure at the worker boundary."""

    def acquire(self, repository: Repository) -> RepositorySnapshot:
        raise RepositoryAcquisitionError("Test acquisition failure.")


def create_worker(integration_engine, acquirer) -> IndexingWorker:
    """Create a worker using independent production-style database sessions."""

    def service_factory(db: Session) -> IndexingJobService:
        return IndexingJobService(
            db,
            RepositoryStore(db),
            acquirer,
        )

    return IndexingWorker(
        session_factory=lambda: Session(integration_engine),
        service_factory=service_factory,
        poll_seconds=1,
    )


def register_repository(client: TestClient, owner_id: uuid.UUID) -> uuid.UUID:
    """Register a structurally valid remote through the real API."""

    response = client.post(
        "/api/repositories",
        json={
            "owner_id": str(owner_id),
            "name": "workflow-test-repository",
            "url": "https://example.test/org/repository.git",
            "branch": "main",
        },
    )

    assert response.status_code == 201

    return uuid.UUID(response.json()["repository"]["id"])


def test_api_registration_worker_success_and_status_response(
    workflow_client: TestClient,
    committed_owner: uuid.UUID,
    integration_engine,
    tmp_path: Path,
):
    repository_id = register_repository(workflow_client, committed_owner)
    snapshot_storage_path = tmp_path / "snapshots"
    acquirer = SuccessfulAcquirer(snapshot_storage_path)
    worker = create_worker(integration_engine, acquirer)

    assert worker.run_once() is True

    response = workflow_client.get(
        f"/api/repositories/{repository_id}/index-status"
        f"?owner_id={committed_owner}"
    )

    assert response.status_code == 200
    assert response.json() == {
        "repository_id": str(repository_id),
        "repository_status": "READY",
        "job_status": "COMPLETED",
        "progress": 100,
        "files_processed": 0,
        "files_total": 0,
        "error": None,
    }
    assert (snapshot_storage_path / str(repository_id) / "README.md").read_text() == (
        "workflow snapshot\n"
    )


def test_api_registration_worker_failure_and_status_response(
    workflow_client: TestClient,
    committed_owner: uuid.UUID,
    integration_engine,
):
    repository_id = register_repository(workflow_client, committed_owner)
    worker = create_worker(integration_engine, FailingAcquirer())

    with pytest.raises(RepositoryAcquisitionError, match="Test acquisition"):
        worker.run_once()

    response = workflow_client.get(
        f"/api/repositories/{repository_id}/index-status"
        f"?owner_id={committed_owner}"
    )

    assert response.status_code == 200
    assert response.json() == {
        "repository_id": str(repository_id),
        "repository_status": "FAILED",
        "job_status": "FAILED",
        "progress": 0,
        "files_processed": 0,
        "files_total": 0,
        "error": "Test acquisition failure.",
    }
