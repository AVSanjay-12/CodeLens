from __future__ import annotations

import logging
import signal
from collections.abc import Callable
from threading import Event
from typing import TYPE_CHECKING

from app.application.indexing_job_service import IndexingJobService
from app.config.logging_config import configure_logging
from app.config.settings import get_settings
from app.infrastructure.database import SessionLocal
from app.infrastructure.repository_acquirer import GitRepositoryManager
from app.infrastructure.repository_store import RepositoryStore

if TYPE_CHECKING:
    from sqlalchemy.orm import Session


logger = logging.getLogger(__name__)


class IndexingWorker:
    """Poll for pending jobs and process one job at a time."""

    def __init__(
        self,
        *,
        session_factory: Callable[[], Session],
        service_factory: Callable[[Session], IndexingJobService],
        poll_seconds: float,
    ) -> None:
        self._session_factory = session_factory
        self._service_factory = service_factory
        self._poll_seconds = poll_seconds

    def run_once(self) -> bool:
        """Process one pending job and report whether work was found."""

        db = self._session_factory()

        try:
            service = self._service_factory(db)
            result = service.process_next_initial_job()

            return result is not None

        finally:
            db.close()

    def run_forever(self, stop_event: Event) -> None:
        """Keep processing jobs until a shutdown signal is received."""

        logger.info("Indexing worker started")

        while not stop_event.is_set():
            try:
                processed_job = self.run_once()

            except Exception:
                logger.exception("Indexing worker failed while processing a job")
                processed_job = False

            if not processed_job:
                stop_event.wait(self._poll_seconds)

        logger.info("Indexing worker stopped")


def build_indexing_job_service(db: Session) -> IndexingJobService:
    """Build the production dependencies for one worker database session."""

    settings = get_settings()
    repository_manager = GitRepositoryManager(
        storage_path=settings.repository_storage_path,
        clone_timeout_seconds=settings.git_clone_timeout_seconds,
    )

    return IndexingJobService(
        db,
        RepositoryStore(db),
        repository_manager,
    )


def main() -> None:
    """Run the standalone indexing worker process."""

    configure_logging()
    settings = get_settings()
    stop_event = Event()
    worker = IndexingWorker(
        session_factory=SessionLocal,
        service_factory=build_indexing_job_service,
        poll_seconds=settings.indexing_worker_poll_seconds,
    )

    def request_shutdown(signum, frame) -> None:
        logger.info("Indexing worker received shutdown signal %s", signum)
        stop_event.set()

    signal.signal(signal.SIGINT, request_shutdown)
    signal.signal(signal.SIGTERM, request_shutdown)

    worker.run_forever(stop_event)


if __name__ == "__main__":
    main()
