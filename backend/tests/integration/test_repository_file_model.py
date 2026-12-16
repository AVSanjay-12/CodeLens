import os
import uuid

import pytest
from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

if not os.environ.get("TEST_DATABASE_URL"):
    pytest.skip(
        "Set TEST_DATABASE_URL to run integration tests.",
        allow_module_level=True,
    )

from app.domain.enums import RepositoryStatus
from app.infrastructure.models.repository import Repository
from app.infrastructure.models.repository_file import RepositoryFile
from app.infrastructure.models.user import User


pytestmark = pytest.mark.integration


def create_repository(db_session: Session, *, name: str) -> Repository:
    """Create a repository owner and repository for file-model tests."""

    user = User(email=f"{uuid.uuid4()}@example.test")
    db_session.add(user)
    db_session.flush()

    repository = Repository(
        owner_id=user.id,
        name=name,
        url="https://example.test/org/repository.git",
        status=RepositoryStatus.PENDING,
    )
    db_session.add(repository)
    db_session.flush()

    return repository


def repository_file(*, repository_id: uuid.UUID, path: str) -> RepositoryFile:
    """Build a representative discovered Java source-file record."""

    return RepositoryFile(
        repository_id=repository_id,
        path=path,
        language="JAVA",
        size=128,
        hash="a" * 64,
        last_indexed_commit="b" * 40,
        metadata_={"symbol_count": 2},
    )


def test_repository_file_persists_and_belongs_to_repository(
    db_session: Session,
):
    repository = create_repository(db_session, name="expense-service")
    file_record = repository_file(
        repository_id=repository.id,
        path="src/main/java/ExpenseService.java",
    )
    db_session.add(file_record)
    db_session.flush()
    db_session.expire_all()

    stored_repository = db_session.get(Repository, repository.id)
    stored_file = db_session.get(RepositoryFile, file_record.id)

    assert stored_file is not None
    assert stored_file.path == "src/main/java/ExpenseService.java"
    assert stored_file.language == "JAVA"
    assert stored_file.size == 128
    assert stored_file.hash == "a" * 64
    assert stored_file.last_indexed_commit == "b" * 40
    assert stored_file.metadata_ == {"symbol_count": 2}
    assert stored_repository is not None
    assert [item.id for item in stored_repository.files] == [file_record.id]


def test_repository_file_path_is_unique_within_a_repository(
    db_session: Session,
):
    first_repository = create_repository(db_session, name="first")
    second_repository = create_repository(db_session, name="second")
    path = "src/main/java/App.java"
    db_session.add(
        repository_file(repository_id=first_repository.id, path=path)
    )
    db_session.flush()

    with db_session.begin_nested():
        db_session.add(
            repository_file(repository_id=first_repository.id, path=path)
        )

        with pytest.raises(IntegrityError):
            db_session.flush()

    db_session.add(
        repository_file(repository_id=second_repository.id, path=path)
    )
    db_session.flush()


def test_deleting_repository_cascades_to_repository_files(
    db_session: Session,
):
    repository = create_repository(db_session, name="expense-service")
    file_record = repository_file(
        repository_id=repository.id,
        path="src/main/java/ExpenseService.java",
    )
    db_session.add(file_record)
    db_session.flush()
    file_id = file_record.id

    db_session.execute(
        delete(Repository).where(Repository.id == repository.id)
    )
    db_session.flush()
    db_session.expire_all()

    assert db_session.get(RepositoryFile, file_id) is None
