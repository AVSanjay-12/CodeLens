import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session


BACKEND_DIRECTORY = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_DIRECTORY.parent

load_dotenv(PROJECT_ROOT / ".env")

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")

if TEST_DATABASE_URL:
    os.environ["DATABASE_URL"] = TEST_DATABASE_URL


@pytest.fixture(scope="session")
def integration_engine() -> Engine:
    """Provide a migrated engine for the dedicated test database."""

    if not TEST_DATABASE_URL:
        pytest.skip("Set TEST_DATABASE_URL to run integration tests.")

    alembic_config = Config(str(BACKEND_DIRECTORY / "alembic.ini"))
    command.upgrade(alembic_config, "head")

    engine = create_engine(TEST_DATABASE_URL, pool_pre_ping=True)

    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def db_session(integration_engine: Engine) -> Session:
    """Yield a session whose writes are rolled back after each test."""

    connection = integration_engine.connect()
    transaction = connection.begin()
    session = Session(
        bind=connection,
        join_transaction_mode="create_savepoint",
    )

    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()
