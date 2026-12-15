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
from app.application.repository_service import (
    OwnerNotFound,
    RepositoryNotFound,
)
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


def test_list_repositories_returns_owner_scoped_repositories(
    client: TestClient,
    service: Mock,
):
    owner_id = uuid.uuid4()
    repository_id = uuid.uuid4()
    service.list_repositories.return_value = [
        SimpleNamespace(
            id=repository_id,
            name="openai-python",
            url="https://github.com/openai/openai-python.git",
            branch="main",
            status=RepositoryStatus.PENDING,
        )
    ]

    response = client.get(f"/api/repositories?owner_id={owner_id}")

    assert response.status_code == 200
    assert response.json() == [
        {
            "id": str(repository_id),
            "name": "openai-python",
            "url": "https://github.com/openai/openai-python.git",
            "branch": "main",
            "status": "PENDING",
        }
    ]
    service.list_repositories.assert_called_once_with(owner_id=owner_id)


def test_get_repository_returns_an_owner_scoped_repository(
    client: TestClient,
    service: Mock,
):
    owner_id = uuid.uuid4()
    repository_id = uuid.uuid4()
    service.get_repository.return_value = SimpleNamespace(
        id=repository_id,
        name="openai-python",
        url="https://github.com/openai/openai-python.git",
        branch=None,
        status=RepositoryStatus.PENDING,
    )

    response = client.get(
        f"/api/repositories/{repository_id}?owner_id={owner_id}"
    )

    assert response.status_code == 200
    assert response.json()["id"] == str(repository_id)
    assert response.json()["branch"] is None
    service.get_repository.assert_called_once_with(
        owner_id=owner_id,
        repository_id=repository_id,
    )


def test_get_repository_returns_not_found_for_missing_repository(
    client: TestClient,
    service: Mock,
):
    service.get_repository.side_effect = RepositoryNotFound(
        "Repository does not exist or does not belong to the owner."
    )

    response = client.get(
        f"/api/repositories/{uuid.uuid4()}?owner_id={uuid.uuid4()}"
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "HTTP_ERROR"


def test_get_repository_rejects_an_invalid_repository_id(
    client: TestClient,
    service: Mock,
):
    response = client.get(
        f"/api/repositories/not-a-uuid?owner_id={uuid.uuid4()}"
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    service.get_repository.assert_not_called()


def test_delete_repository_returns_no_content(client: TestClient, service: Mock):
    owner_id = uuid.uuid4()
    repository_id = uuid.uuid4()

    response = client.delete(
        f"/api/repositories/{repository_id}?owner_id={owner_id}"
    )

    assert response.status_code == 204
    assert response.content == b""
    service.delete_repository.assert_called_once_with(
        owner_id=owner_id,
        repository_id=repository_id,
    )


def test_get_index_status_returns_repository_and_job_progress(
    client: TestClient,
    service: Mock,
):
    owner_id = uuid.uuid4()
    repository_id = uuid.uuid4()
    service.get_index_status.return_value = SimpleNamespace(
        repository=SimpleNamespace(
            id=repository_id,
            status=RepositoryStatus.PENDING,
        ),
        indexing_job=SimpleNamespace(
            status=IndexingJobStatus.PENDING,
            progress=0,
            files_processed=0,
            files_total=0,
            error=None,
        ),
    )

    response = client.get(
        f"/api/repositories/{repository_id}/index-status?owner_id={owner_id}"
    )

    assert response.status_code == 200
    assert response.json() == {
        "repository_id": str(repository_id),
        "repository_status": "PENDING",
        "job_status": "PENDING",
        "progress": 0,
        "files_processed": 0,
        "files_total": 0,
        "error": None,
    }
    service.get_index_status.assert_called_once_with(
        owner_id=owner_id,
        repository_id=repository_id,
    )
