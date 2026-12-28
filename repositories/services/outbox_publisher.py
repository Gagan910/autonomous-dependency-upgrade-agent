
import logging
import uuid

from datetime import timedelta

from django.db import models
from django.db import transaction
from django.utils import timezone

from repositories.models import DependencyAnalysisOutboxEvent
from repositories.services.kafka_producer import publish_outbox_event


logger = logging.getLogger(__name__)

OUTBOX_LEASE_SECONDS = 60
MAX_RETRY_DELAY_SECONDS = 300


def claim_pending_outbox_event():
    """
    Atomically claim one pending outbox event.

    The lease allows another publisher to recover the event
    if the current publisher crashes.
    """

    now = timezone.now()
    claim_token = uuid.uuid4()

    with transaction.atomic():
        event = (
            DependencyAnalysisOutboxEvent.objects
            .select_for_update(skip_locked=True)
            .filter(
                published_at__isnull=True,
                available_at__lte=now,
            )
            .filter(
                models.Q(locked_until__isnull=True)
                | models.Q(locked_until__lte=now)
            )
            .order_by("created_at")
            .first()
        )

        if event is None:
            return None

        event.claim_token = claim_token
        event.locked_until = now + timedelta(
            seconds=OUTBOX_LEASE_SECONDS
        )
        event.attempts += 1

        event.save(
            update_fields=[
                "claim_token",
                "locked_until",
                "attempts",
                "updated_at",
            ]
        )

        return event.id, claim_token


def publish_claimed_outbox_event(event_id, claim_token):
    """
    Publish a claimed event and update its database status.
    """

    event = DependencyAnalysisOutboxEvent.objects.filter(
        id=event_id,
        claim_token=claim_token,
    ).first()

    if event is None:
        return False

    try:
        publish_outbox_event(event.payload)

        updated = DependencyAnalysisOutboxEvent.objects.filter(
            id=event_id,
            claim_token=claim_token,
            published_at__isnull=True,
        ).update(
            published_at=timezone.now(),
            claim_token=None,
            locked_until=None,
            last_error="",
        )

        return updated == 1

    except Exception as error:
        retry_delay = min(
            2 ** event.attempts,
            MAX_RETRY_DELAY_SECONDS,
        )

        DependencyAnalysisOutboxEvent.objects.filter(
            id=event_id,
            claim_token=claim_token,
            published_at__isnull=True,
        ).update(
            available_at=timezone.now() + timedelta(
                seconds=retry_delay
            ),
            claim_token=None,
            locked_until=None,
            last_error=str(error)[:4000],
        )

        logger.exception(
            "Failed to publish outbox event %s.",
            event_id,
        )

        return False


def publish_pending_outbox_events(batch_size=10):
    """
    Claim and publish up to batch_size pending events.
    """

    if (
        not isinstance(batch_size, int)
        or isinstance(batch_size, bool)
        or batch_size <= 0
    ):
        raise ValueError("batch_size must be a positive integer.")

    published = 0
    failed = 0

    for _ in range(batch_size):
        claimed = claim_pending_outbox_event()

        if claimed is None:
            break

        event_id, claim_token = claimed

        if publish_claimed_outbox_event(event_id, claim_token):
            published += 1
        else:
            failed += 1

    return {
        "published": published,
        "failed": failed,
    }
