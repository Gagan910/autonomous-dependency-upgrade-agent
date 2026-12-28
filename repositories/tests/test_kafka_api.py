
from unittest.mock import patch

from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from repositories.models import (
    DependencyAnalysisOutboxEvent,
    DependencyAnalysisRun,
    Repository,
)


class KafkaAnalysisAPITests(TestCase):

    def setUp(self):
        self.client = APIClient()

        self.repository = Repository.objects.create(
            github_id=987654321,
            name="requests",
            full_name="psf/requests",
            owner="psf",
            github_url="https://github.com/psf/requests",
            clone_url="https://github.com/psf/requests.git",
        )

        self.submit_url = (
            f"/api/repositories/{self.repository.id}/constraint-proposals/"
        )

    def test_successful_submission_returns_202(self):
        response = self.client.post(
            self.submit_url,
            {},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_202_ACCEPTED,
        )

        analysis_run = DependencyAnalysisRun.objects.get(
            id=response.data["analysis_run_id"]
        )

        outbox_event = DependencyAnalysisOutboxEvent.objects.get(
            analysis_run=analysis_run
        )

        self.assertEqual(analysis_run.status, "running")
        self.assertEqual(
            response.data["thread_id"],
            str(analysis_run.thread_id),
        )

        self.assertEqual(
            outbox_event.event_type,
            "dependency_analysis.requested",
        )

        self.assertEqual(
            outbox_event.payload["repository_id"],
            self.repository.id,
        )

        self.assertEqual(
            outbox_event.payload["analysis_run_id"],
            analysis_run.id,
        )

        self.assertIsNone(outbox_event.published_at)

        self.assertFalse(response.data["outbox"]["published"])

    def test_outbox_event_is_created_for_every_analysis_run(self):
        self.client.post(
            self.submit_url,
            {},
            format="json",
        )

        self.assertEqual(
            DependencyAnalysisRun.objects.count(),
            1,
        )

        self.assertEqual(
            DependencyAnalysisOutboxEvent.objects.count(),
            1,
        )

    def test_status_endpoint_returns_analysis_run(self):
        analysis_run = DependencyAnalysisRun.objects.create(
            repository=self.repository,
            status="completed",
        )

        response = self.client.get(
            f"/api/repositories/{self.repository.id}/"
            f"analysis-runs/{analysis_run.id}/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response.data["analysis_run_id"],
            analysis_run.id,
        )

        self.assertEqual(response.data["status"], "completed")

    def test_status_endpoint_rejects_wrong_repository(self):
        analysis_run = DependencyAnalysisRun.objects.create(
            repository=self.repository,
        )

        response = self.client.get(
            f"/api/repositories/999999/"
            f"analysis-runs/{analysis_run.id}/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )
