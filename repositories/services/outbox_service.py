
from django.db import transaction

from repositories.models import (
    DependencyAnalysisRun,
    DependencyAnalysisOutboxEvent,
)


@transaction.atomic
def create_analysis_run_with_outbox(repository):
    """
    Create an analysis run and its Kafka outbox event
    in one atomic database transaction.
    """

    analysis_run = DependencyAnalysisRun.objects.create(
        repository=repository,
        status="running",
    )

    payload = {
        "event_type": "dependency_analysis.requested",
        "repository_id": repository.id,
        "analysis_run_id": analysis_run.id,
        "thread_id": str(analysis_run.thread_id),
    }

    outbox_event = DependencyAnalysisOutboxEvent.objects.create(
        analysis_run=analysis_run,
        event_type="dependency_analysis.requested",
        payload=payload,
    )

    return analysis_run, outbox_event
