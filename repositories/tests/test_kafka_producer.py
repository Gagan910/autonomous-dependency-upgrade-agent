
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from repositories.services import kafka_producer


@pytest.fixture(autouse=True)
def reset_producer():
    kafka_producer._producer = None
    yield
    kafka_producer._producer = None


def test_publish_dependency_analysis_job_success():
    mock_producer = MagicMock()

    mock_metadata = SimpleNamespace(
        topic="dependency-analysis-jobs",
        partition=1,
        offset=42,
    )

    mock_producer.send.return_value.get.return_value = mock_metadata

    with patch(
        "repositories.services.kafka_producer.get_kafka_producer",
        return_value=mock_producer,
    ):
        result = kafka_producer.publish_dependency_analysis_job(
            repository_id=123,
            analysis_run_id=456,
            thread_id="test-thread-123",
        )

    assert result == {
        "topic": "dependency-analysis-jobs",
        "partition": 1,
        "offset": 42,
        "analysis_run_id": 456,
    }

    args, kwargs = mock_producer.send.call_args

    assert args[0] == "dependency-analysis-jobs"
    assert kwargs["key"] == "456"
    assert kwargs["value"]["event_type"] == (
        "dependency_analysis.requested"
    )
    assert kwargs["value"]["repository_id"] == 123
    assert kwargs["value"]["analysis_run_id"] == 456
    assert kwargs["value"]["thread_id"] == "test-thread-123"
    assert "requested_at" in kwargs["value"]


@pytest.mark.parametrize(
    "repository_id, analysis_run_id, thread_id",
    [
        (0, 456, "thread-1"),
        (-1, 456, "thread-1"),
        (True, 456, "thread-1"),
        (123, 0, "thread-1"),
        (123, -1, "thread-1"),
        (123, True, "thread-1"),
        (123, 456, ""),
        (123, 456, "   "),
    ],
)
def test_publish_rejects_invalid_input(
    repository_id,
    analysis_run_id,
    thread_id,
):
    with pytest.raises(ValueError):
        kafka_producer.publish_dependency_analysis_job(
            repository_id=repository_id,
            analysis_run_id=analysis_run_id,
            thread_id=thread_id,
        )


def test_publish_propagates_kafka_acknowledgement_failure():
    mock_producer = MagicMock()

    mock_producer.send.return_value.get.side_effect = TimeoutError(
        "Kafka acknowledgement timed out."
    )

    with patch(
        "repositories.services.kafka_producer.get_kafka_producer",
        return_value=mock_producer,
    ):
        with pytest.raises(TimeoutError):
            kafka_producer.publish_dependency_analysis_job(
                repository_id=123,
                analysis_run_id=456,
                thread_id="test-thread-123",
            )
