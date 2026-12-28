
import json
import os
from datetime import datetime, timezone
from threading import Lock

from kafka import KafkaProducer


TOPIC_NAME = os.getenv(
    "KAFKA_DEPENDENCY_ANALYSIS_TOPIC",
    "dependency-analysis-jobs",
)

BOOTSTRAP_SERVERS = os.getenv(
    "KAFKA_BOOTSTRAP_SERVERS",
    "localhost:9092",
)

_producer = None
_producer_lock = Lock()


def get_kafka_producer() -> KafkaProducer:
    """Return a lazily initialized Kafka producer."""
    global _producer

    if _producer is not None:
        return _producer

    with _producer_lock:
        if _producer is None:
            _producer = KafkaProducer(
                bootstrap_servers=BOOTSTRAP_SERVERS,
                key_serializer=lambda key: key.encode("utf-8"),
                value_serializer=lambda value: json.dumps(
                    value
                ).encode("utf-8"),
                acks="all",
                retries=5,
                max_in_flight_requests_per_connection=1,
            )

    return _producer



def publish_outbox_event(payload: dict) -> dict:
    """
    Publish an existing outbox payload to Kafka.

    The payload is sent unchanged so retries publish
    the same durable event.
    """
    if not isinstance(payload, dict):
        raise ValueError("Outbox payload must be a dictionary.")

    required_fields = (
        "event_type",
        "repository_id",
        "analysis_run_id",
        "thread_id",
    )

    for field in required_fields:
        if field not in payload:
            raise ValueError(
                f"Outbox payload is missing required field: {field}"
            )

    if payload["event_type"] != "dependency_analysis.requested":
        raise ValueError("Unsupported outbox event type.")

    repository_id = payload["repository_id"]
    analysis_run_id = payload["analysis_run_id"]
    thread_id = payload["thread_id"]

    if (
        not isinstance(repository_id, int)
        or isinstance(repository_id, bool)
        or repository_id <= 0
    ):
        raise ValueError("Invalid repository_id.")

    if (
        not isinstance(analysis_run_id, int)
        or isinstance(analysis_run_id, bool)
        or analysis_run_id <= 0
    ):
        raise ValueError("Invalid analysis_run_id.")

    if not isinstance(thread_id, str) or not thread_id.strip():
        raise ValueError("Invalid thread_id.")

    producer = get_kafka_producer()

    future = producer.send(
        TOPIC_NAME,
        key=str(analysis_run_id),
        value=payload,
    )

    metadata = future.get(timeout=10)

    return {
        "topic": metadata.topic,
        "partition": metadata.partition,
        "offset": metadata.offset,
        "analysis_run_id": analysis_run_id,
    }


def publish_dependency_analysis_job(
    repository_id: int,
    analysis_run_id: int,
    thread_id: str,
) -> dict:
    """Publish a dependency-analysis job and await acknowledgement."""

    if not isinstance(repository_id, int) or isinstance(repository_id, bool):
        raise ValueError("repository_id must be an integer.")

    if not isinstance(analysis_run_id, int) or isinstance(analysis_run_id, bool):
        raise ValueError("analysis_run_id must be an integer.")

    if repository_id <= 0 or analysis_run_id <= 0:
        raise ValueError("Repository and analysis run IDs must be positive.")

    if not isinstance(thread_id, str) or not thread_id.strip():
        raise ValueError("thread_id must be a non-empty string.")

    message = {
        "event_type": "dependency_analysis.requested",
        "repository_id": repository_id,
        "analysis_run_id": analysis_run_id,
        "thread_id": thread_id,
        "requested_at": datetime.now(timezone.utc).isoformat(),
    }

    return publish_outbox_event(message)
