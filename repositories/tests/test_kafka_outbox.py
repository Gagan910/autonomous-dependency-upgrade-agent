
from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone

from repositories.models import (
    DependencyAnalysisOutboxEvent,
    DependencyAnalysisRun,
    Repository,
)
from repositories.services.outbox_publisher import (
    claim_pending_outbox_event,
    publish_claimed_outbox_event,
    publish_pending_outbox_events,
)
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from django.db import close_old_connections, connection
from django.test import TransactionTestCase, skipUnlessDBFeature


class KafkaOutboxPublisherTests(TestCase):

    def setUp(self):
        self.repository = Repository.objects.create(
            github_id=987654321,
            name="requests",
            full_name="psf/requests",
            owner="psf",
            github_url="https://github.com/psf/requests",
            clone_url="https://github.com/psf/requests.git",
        )

        self.analysis_run = DependencyAnalysisRun.objects.create(
            repository=self.repository,
        )

        self.event = DependencyAnalysisOutboxEvent.objects.create(
            analysis_run=self.analysis_run,
            event_type="dependency_analysis.requested",
            payload={
                "event_type": "dependency_analysis.requested",
                "repository_id": self.repository.id,
                "analysis_run_id": self.analysis_run.id,
                "thread_id": str(self.analysis_run.thread_id),
            },
        )

    def test_claim_pending_event(self):
        claimed = claim_pending_outbox_event()

        self.assertIsNotNone(claimed)

        event_id, claim_token = claimed

        self.event.refresh_from_db()

        self.assertEqual(event_id, self.event.id)
        self.assertEqual(self.event.claim_token, claim_token)
        self.assertIsNotNone(self.event.locked_until)
        self.assertEqual(self.event.attempts, 1)

    @patch(
        "repositories.services.outbox_publisher.publish_outbox_event"
    )
    def test_successful_publish_marks_event_published(
        self,
        mock_publish,
    ):
        claimed = claim_pending_outbox_event()
        event_id, claim_token = claimed

        result = publish_claimed_outbox_event(
            event_id,
            claim_token,
        )

        self.assertTrue(result)

        mock_publish.assert_called_once_with(self.event.payload)

        self.event.refresh_from_db()

        self.assertIsNotNone(self.event.published_at)
        self.assertIsNone(self.event.claim_token)
        self.assertIsNone(self.event.locked_until)
        self.assertEqual(self.event.last_error, "")

    @patch(
        "repositories.services.outbox_publisher.publish_outbox_event"
    )
    def test_failed_publish_schedules_retry(self, mock_publish):
        mock_publish.side_effect = RuntimeError("Kafka unavailable")

        claimed = claim_pending_outbox_event()
        event_id, claim_token = claimed

        result = publish_claimed_outbox_event(
            event_id,
            claim_token,
        )

        self.assertFalse(result)

        self.event.refresh_from_db()

        self.assertIsNone(self.event.published_at)
        self.assertIsNone(self.event.claim_token)
        self.assertIsNone(self.event.locked_until)
        self.assertEqual(self.event.attempts, 1)
        self.assertIn("Kafka unavailable", self.event.last_error)
        self.assertGreater(
            self.event.available_at,
            timezone.now(),
        )

    def test_active_claim_cannot_be_claimed_again(self):
        claimed = claim_pending_outbox_event()

        self.assertIsNotNone(claimed)

        second_claim = claim_pending_outbox_event()

        self.assertIsNone(second_claim)

    def test_expired_claim_can_be_reclaimed(self):
        first_claim = claim_pending_outbox_event()
        self.assertIsNotNone(first_claim)

        self.event.refresh_from_db()
        self.event.locked_until = timezone.now() - timedelta(seconds=1)
        self.event.save(update_fields=["locked_until"])

        second_claim = claim_pending_outbox_event()

        self.assertIsNotNone(second_claim)
        self.assertNotEqual(first_claim[1], second_claim[1])

        self.event.refresh_from_db()

        self.assertEqual(self.event.claim_token, second_claim[1])
        self.assertEqual(self.event.attempts, 2)

    @patch(
        "repositories.services.outbox_publisher.publish_outbox_event"
    )
    def test_batch_publisher_publishes_pending_events(
        self,
        mock_publish,
    ):
        result = publish_pending_outbox_events(batch_size=5)

        self.assertEqual(result["published"], 1)
        self.assertEqual(result["failed"], 0)
        mock_publish.assert_called_once()

        self.event.refresh_from_db()
        self.assertIsNotNone(self.event.published_at)

    def test_batch_size_must_be_positive(self):
        with self.assertRaises(ValueError):
            publish_pending_outbox_events(batch_size=0)


@skipUnlessDBFeature("has_select_for_update")
class KafkaOutboxConcurrencyTests(TransactionTestCase):

    reset_sequences = True

    def setUp(self):
        self.repository = Repository.objects.create(
            github_id=987654322,
            name="concurrency-test",
            full_name="test/concurrency-test",
            owner="test",
            github_url="https://github.com/test/concurrency-test",
            clone_url="https://github.com/test/concurrency-test.git",
        )

        self.analysis_run = DependencyAnalysisRun.objects.create(
            repository=self.repository,
        )

        self.event = DependencyAnalysisOutboxEvent.objects.create(
            analysis_run=self.analysis_run,
            event_type="dependency_analysis.requested",
            payload={
                "event_type": "dependency_analysis.requested",
                "repository_id": self.repository.id,
                "analysis_run_id": self.analysis_run.id,
                "thread_id": str(self.analysis_run.thread_id),
            },
        )

    def test_two_publishers_cannot_claim_same_event(self):
        barrier = Barrier(2)

        def attempt_claim():
            close_old_connections()

            try:
                barrier.wait(timeout=10)
                return claim_pending_outbox_event()
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(attempt_claim)
            second = executor.submit(attempt_claim)

            results = [
                first.result(timeout=20),
                second.result(timeout=20),
            ]

        successful_claims = [
            result for result in results if result is not None
        ]

        self.assertEqual(len(successful_claims), 1)

        self.event.refresh_from_db()

        self.assertEqual(self.event.attempts, 1)
        self.assertEqual(
            self.event.claim_token,
            successful_claims[0][1],
        )

    def test_stale_claim_cannot_publish_after_reclaim(self):
        first_claim = claim_pending_outbox_event()
        self.assertIsNotNone(first_claim)

        self.event.refresh_from_db()

        self.event.locked_until = (
            timezone.now() - timedelta(seconds=1)
        )

        self.event.save(update_fields=["locked_until"])

        second_claim = claim_pending_outbox_event()
        self.assertIsNotNone(second_claim)

        first_event_id, first_token = first_claim
        second_event_id, second_token = second_claim

        self.assertEqual(first_event_id, second_event_id)
        self.assertNotEqual(first_token, second_token)

        with patch(
            "repositories.services.outbox_publisher.publish_outbox_event"
        ) as mock_publish:

            result = publish_claimed_outbox_event(
                first_event_id,
                first_token,
            )

            self.assertFalse(result)
            mock_publish.assert_not_called()

        self.event.refresh_from_db()

        self.assertEqual(self.event.claim_token, second_token)
        self.assertIsNone(self.event.published_at)
        self.assertEqual(self.event.attempts, 2)


class OutboxTransactionTests(TestCase):

    def setUp(self):
        self.repository = Repository.objects.create(
            github_id=987654323,
            name="rollback-test",
            full_name="test/rollback-test",
            owner="test",
            github_url="https://github.com/test/rollback-test",
            clone_url="https://github.com/test/rollback-test.git",
        )

    @patch(
        "repositories.services.outbox_service."
        "DependencyAnalysisOutboxEvent.objects.create"
    )
    def test_outbox_failure_rolls_back_analysis_run(
        self,
        mock_outbox_create,
    ):
        from repositories.services.outbox_service import (
            create_analysis_run_with_outbox,
        )

        mock_outbox_create.side_effect = RuntimeError(
            "Outbox database write failed"
        )

        initial_run_count = DependencyAnalysisRun.objects.count()

        with self.assertRaises(RuntimeError):
            create_analysis_run_with_outbox(self.repository)

        self.assertEqual(
            DependencyAnalysisRun.objects.count(),
            initial_run_count,
        )

        self.assertEqual(
            DependencyAnalysisOutboxEvent.objects.count(),
            0,
        )
