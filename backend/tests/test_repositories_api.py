import os
import uuid
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+psycopg://codelens:placeholder@localhost:5432/codelens",
)

from app.api.repositories import get_repository_service
from app.application.repository_service import OwnerNotFound
from app.domain.enums import IndexingJobStatus, IndexingJobType, RepositoryStatus
from app.domain.repository_url import InvalidRepositoryUrl
from app.main import app


@pytest.fixture
def service() -> Mock:
    return Mock()


@pytest.fixture
def client(service: Mock):
    app.dependency_overrides[get_repository_service] = lambda: service

    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client

    app.dependency_overrides.pop(get_repository_service, None)


def test_create_repository_returns_pending_records(client: TestClient, service: Mock):
    owner_id = uuid.uuid4()
    repository_id = uuid.uuid4()
    job_id = uuid.uuid4()
    service.register_repository.return_value = SimpleNamespace(
        repository=SimpleNamespace(
            id=repository_id,
            name="openai-python",
            url="https://github.com/openai/openai-python.git",
            branch="main",
            status=RepositoryStatus.PENDING,
        ),
        indexing_job=SimpleNamespace(
            id=job_id,
            type=IndexingJobType.INITIAL,
            status=IndexingJobStatus.PENDING,
        ),
    )

    response = client.post(
        "/api/repositories",
        json={
            "owner_id": str(owner_id),
            "name": "openai-python",
            "url": "https://github.com/openai/openai-python.git",
            "branch": "main",
        },
    )

    assert response.status_code == 201
    assert response.json() == {
        "repository": {
            "id": str(repository_id),
            "name": "openai-python",
            "url": "https://github.com/openai/openai-python.git",
            "branch": "main",
            "status": "PENDING",
        },
        "indexing_job": {
            "id": str(job_id),
            "type": "INITIAL",
            "status": "PENDING",
        },
    }
    service.register_repository.assert_called_once_with(
        owner_id=owner_id,
        name="openai-python",
        url="https://github.com/openai/openai-python.git",
        branch="main",
    )


def test_create_repository_rejects_malformed_input(
    client: TestClient,
    service: Mock,
):
    response = client.post(
        "/api/repositories",
        json={
            "name": "openai-python",
            "url": "https://github.com/openai/openai-python.git",
        },
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    service.register_repository.assert_not_called()


def test_create_repository_returns_bad_request_for_invalid_url(
    client: TestClient,
    service: Mock,
):
    service.register_repository.side_effect = InvalidRepositoryUrl(
        "Repository URL is required."
    )

    response = client.post(
        "/api/repositories",
        json={
            "owner_id": str(uuid.uuid4()),
            "name": "openai-python",
            "url": "not a repository URL",
        },
    )

    assert response.status_code == 400
    assert response.json() == {
        "error": {
            "code": "HTTP_ERROR",
            "message": "Repository URL is required.",
        }
    }


def test_create_repository_returns_not_found_for_missing_owner(
    client: TestClient,
    service: Mock,
):
    service.register_repository.side_effect = OwnerNotFound(
        "Repository owner does not exist."
    )

    response = client.post(
        "/api/repositories",
        json={
            "owner_id": str(uuid.uuid4()),
            "name": "openai-python",
            "url": "https://github.com/openai/openai-python.git",
        },
    )

    assert response.status_code == 404
    assert response.json() == {
        "error": {
            "code": "HTTP_ERROR",
            "message": "Repository owner does not exist.",
        }
    }


def test_create_repository_returns_internal_error_for_service_failure(
    client: TestClient,
    service: Mock,
):
    service.register_repository.side_effect = RuntimeError("Database unavailable")

    response = client.post(
        "/api/repositories",
        json={
            "owner_id": str(uuid.uuid4()),
            "name": "openai-python",
            "url": "https://github.com/openai/openai-python.git",
        },
    )

    assert response.status_code == 500
    assert response.json() == {
        "error": {
            "code": "INTERNAL_SERVER_ERROR",
            "message": "An unexpected error occurred.",
        }
    }
