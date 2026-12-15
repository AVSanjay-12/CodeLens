from unittest.mock import Mock, patch

from app.worker import IndexingWorker


def test_worker_run_once_processes_a_claimed_job_and_closes_session():
    db = Mock()
    service = Mock()
    service.process_next_initial_job.return_value = object()
    worker = IndexingWorker(
        session_factory=Mock(return_value=db),
        service_factory=Mock(return_value=service),
        poll_seconds=2,
    )

    processed_job = worker.run_once()

    assert processed_job is True
    service.process_next_initial_job.assert_called_once_with()
    db.close.assert_called_once_with()


def test_worker_run_once_reports_idle_queue_and_closes_session():
    db = Mock()
    service = Mock()
    service.process_next_initial_job.return_value = None
    worker = IndexingWorker(
        session_factory=Mock(return_value=db),
        service_factory=Mock(return_value=service),
        poll_seconds=2,
    )

    processed_job = worker.run_once()

    assert processed_job is False
    db.close.assert_called_once_with()


def test_worker_logs_failure_and_continues_until_stopped():
    db = Mock()
    service = Mock()
    service.process_next_initial_job.side_effect = RuntimeError("Clone failed")
    stop_event = StopAfterWait()
    worker = IndexingWorker(
        session_factory=Mock(return_value=db),
        service_factory=Mock(return_value=service),
        poll_seconds=2,
    )

    with patch("app.worker.logger") as logger:
        worker.run_forever(stop_event)

    assert stop_event.wait_seconds == [2]
    logger.exception.assert_called_once_with(
        "Indexing worker failed while processing a job"
    )
    db.close.assert_called_once_with()


class StopAfterWait:
    """Stop a worker loop after it reaches its first idle wait."""

    def __init__(self) -> None:
        self._is_set = False
        self.wait_seconds: list[float] = []

    def is_set(self) -> bool:
        return self._is_set

    def wait(self, seconds: float) -> None:
        self.wait_seconds.append(seconds)
        self._is_set = True
