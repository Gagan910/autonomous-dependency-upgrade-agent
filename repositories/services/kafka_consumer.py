
import threading
import json
import logging
import os
import uuid
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from kafka import KafkaConsumer

from repositories.agents.checkpointer import get_checkpointer
from repositories.agents.graph import build_dependency_graph
from repositories.models import DependencyAnalysisRun, Repository


logger = logging.getLogger(__name__)

TOPIC_NAME = os.getenv(
    "KAFKA_DEPENDENCY_ANALYSIS_TOPIC",
    "dependency-analysis-jobs",
)

BOOTSTRAP_SERVERS = os.getenv(
    "KAFKA_BOOTSTRAP_SERVERS",
    "localhost:9092",
)

CONSUMER_GROUP = os.getenv(
    "KAFKA_CONSUMER_GROUP",
    "dependency-analysis-workers",
)

LEASE_DURATION_SECONDS = int(
    os.getenv("KAFKA_JOB_LEASE_SECONDS", "300")
)


LEASE_RENEWAL_INTERVAL_SECONDS = max(
    10,
    LEASE_DURATION_SECONDS // 3,
)


def renew_processing_lease(
    analysis_run_id: int,
    processing_token: uuid.UUID,
) -> bool:
    """Extend the lease only if this worker still owns it."""

    now = timezone.now()

    updated = DependencyAnalysisRun.objects.filter(
        id=analysis_run_id,
        processing_token=processing_token,
        lease_expires_at__gt=now,
    ).update(
        lease_expires_at=(
            now + timedelta(seconds=LEASE_DURATION_SECONDS)
        ),
        updated_at=now,
    )

    return updated == 1


def lease_heartbeat(
    analysis_run_id: int,
    processing_token: uuid.UUID,
    stop_event: threading.Event,
) -> None:
    """Periodically renew the processing lease."""

    while not stop_event.wait(
        LEASE_RENEWAL_INTERVAL_SECONDS
    ):
        try:
            renewed = renew_processing_lease(
                analysis_run_id,
                processing_token,
            )

            if not renewed:
                logger.error(
                    "Processing lease lost: analysis_run_id=%s",
                    analysis_run_id,
                )
                return

        except Exception:
            logger.exception(
                "Lease renewal failed: analysis_run_id=%s",
                analysis_run_id,
            )
            return


def claim_dependency_analysis_job(
    repository_id: int,
    analysis_run_id: int,
    thread_id: str,
) -> dict:
    """Atomically claim a job using a database-backed lease."""

    token = uuid.uuid4()
    now = timezone.now()

    with transaction.atomic():
        analysis_run = (
            DependencyAnalysisRun.objects
            .select_for_update()
            .select_related("repository")
            .filter(
                id=analysis_run_id,
                repository_id=repository_id,
                thread_id=thread_id,
            )
            .first()
        )

        if analysis_run is None:
            raise ValueError(
                "Analysis run does not match the supplied "
                "repository and thread identifiers."
            )

        if analysis_run.status in {
            "completed",
            "waiting_for_approval",
        }:
            return {
                "claimed": False,
                "reason": analysis_run.status,
                "analysis_run_id": analysis_run.id,
            }

        if not Repository.objects.filter(
            id=repository_id,
            is_active=True,
        ).exists():
            raise ValueError("Repository is missing or inactive.")

        if (
            analysis_run.processing_token is not None
            and analysis_run.lease_expires_at is not None
            and analysis_run.lease_expires_at > now
        ):
            return {
                "claimed": False,
                "reason": "already_processing",
                "analysis_run_id": analysis_run.id,
            }

        analysis_run.processing_token = token
        analysis_run.lease_expires_at = (
            now + timedelta(seconds=LEASE_DURATION_SECONDS)
        )
        analysis_run.status = "running"
        analysis_run.error_message = ""
        analysis_run.attempt_count += 1

        analysis_run.save(
            update_fields=[
                "processing_token",
                "lease_expires_at",
                "status",
                "error_message",
                "attempt_count",
                "updated_at",
            ]
        )

    return {
        "claimed": True,
        "processing_token": token,
        "analysis_run_id": analysis_run_id,
    }


def process_dependency_analysis_job(message: dict) -> dict:
    """Execute a dependency-analysis job using its persisted LangGraph thread."""

    required_fields = {
        "event_type",
        "repository_id",
        "analysis_run_id",
        "thread_id",
    }

    if not isinstance(message, dict):
        raise ValueError("Kafka message must be a JSON object.")

    if not required_fields.issubset(message):
        raise ValueError("Kafka message is missing required fields.")

    if message["event_type"] != "dependency_analysis.requested":
        raise ValueError("Unsupported Kafka event type.")

    repository_id = message["repository_id"]
    analysis_run_id = message["analysis_run_id"]
    thread_id = message["thread_id"]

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

    claim = claim_dependency_analysis_job(
        repository_id,
        analysis_run_id,
        thread_id,
    )

    if not claim["claimed"]:
        already_processing = claim["reason"] == "already_processing"

        return {
            "status": claim["reason"],
            "analysis_run_id": analysis_run_id,
            "skipped": True,
            "retryable": already_processing,
        }

    processing_token = claim["processing_token"]

    stop_heartbeat = threading.Event()

    heartbeat_thread = threading.Thread(
        target=lease_heartbeat,
        args=(
            analysis_run_id,
            processing_token,
            stop_heartbeat,
        ),
        name=f"lease-heartbeat-{analysis_run_id}",
        daemon=True,
    )

    heartbeat_thread.start()

    try:
        checkpointer = get_checkpointer()

        graph = build_dependency_graph(
            checkpointer=checkpointer,
        )

        config = {
            "configurable": {
                "thread_id": thread_id,
            }
        }

        # Inspect persisted workflow state before execution.
        checkpoint_state = graph.get_state(config)

        if checkpoint_state.next:
            # An interrupted human approval must remain paused.
            has_pending_interrupt = any(
                task.interrupts
                for task in checkpoint_state.tasks
            )

            if has_pending_interrupt:
                result = checkpoint_state.values
            else:
                # Resume the pending or failed node from its checkpoint.
                logger.info(
                    "Resuming existing workflow checkpoint: "
                    "analysis_run_id=%s, next=%s",
                    analysis_run_id,
                    checkpoint_state.next,
                )

                result = graph.invoke(
                    None,
                    config=config,
                )

        elif checkpoint_state.values:
            # A completed checkpoint exists. Do not execute it again.
            logger.info(
                "Existing completed checkpoint found: analysis_run_id=%s",
                analysis_run_id,
            )
            result = checkpoint_state.values

        else:
            # No checkpoint exists: start a new workflow.
            result = graph.invoke(
                {
                    "repository_id": repository_id,
                    "analysis_run_id": analysis_run_id,
                },
                config=config,
            )

        graph_state = graph.get_state(config)

        if graph_state.next:
            final_status = "waiting_for_approval"
        elif result.get("analysis_status") == "failed":
            final_status = "failed"
        else:
            final_status = "completed"

        with transaction.atomic():
            analysis_run = (
                DependencyAnalysisRun.objects
                .select_for_update()
                .filter(
                    id=analysis_run_id,
                    processing_token=processing_token,
                )
                .first()
            )

            if analysis_run is None:
                raise RuntimeError(
                    "Processing lease was lost before final status update."
                )

            analysis_run.status = final_status

            analysis_run.error_message = (
                str(result.get("errors", []))
                if final_status == "failed"
                else ""
            )

            if final_status == "completed":
                analysis_run.completed_at = timezone.now()
            elif final_status == "waiting_for_approval":
                analysis_run.completed_at = None

            analysis_run.processing_token = None
            analysis_run.lease_expires_at = None

            analysis_run.save(
                update_fields=[
                    "status",
                    "error_message",
                    "completed_at",
                    "processing_token",
                    "lease_expires_at",
                    "updated_at",
                ]
            )

        return {
            "status": final_status,
            "analysis_run_id": analysis_run_id,
            "thread_id": thread_id,
            "skipped": False,
        }

    except Exception as exc:
        logger.exception(
            "Dependency analysis job failed: analysis_run_id=%s",
            analysis_run_id,
        )

        DependencyAnalysisRun.objects.filter(
            id=analysis_run_id,
            processing_token=processing_token,
        ).update(
            status="failed",
            error_message=str(exc),
            processing_token=None,
            lease_expires_at=None,
            updated_at=timezone.now(),
        )

        raise

    finally:
        stop_heartbeat.set()

        heartbeat_thread.join(
            timeout=LEASE_RENEWAL_INTERVAL_SECONDS + 2
        )


def create_dependency_analysis_consumer() -> KafkaConsumer:
    """Create a Kafka consumer with manual offset commits."""

    return KafkaConsumer(
        TOPIC_NAME,
        bootstrap_servers=BOOTSTRAP_SERVERS,
        group_id=CONSUMER_GROUP,
        enable_auto_commit=False,
        auto_offset_reset="earliest",
        value_deserializer=lambda value: json.loads(
            value.decode("utf-8")
        ),
        key_deserializer=lambda key: (
            key.decode("utf-8") if key else None
        ),
        max_poll_records=1,
    )
