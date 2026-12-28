
from unittest.mock import patch

from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework import status
from langgraph.types import Command

from repositories.models import Repository, DependencyAnalysisRun
from repositories.services.constraint_approval_service import (
    ConstraintApprovalService,
)


class HumanApprovalAPITests(TestCase):

    def setUp(self):
        self.client = APIClient()

        self.repository = Repository.objects.create(
            github_id=987654323,
            name="approval-api-test",
            full_name="test-owner/approval-api-test",
            owner="test-owner",
            github_url=(
                "https://github.com/test-owner/approval-api-test"
            ),
            clone_url=(
                "https://github.com/test-owner/"
                "approval-api-test.git"
            ),
            default_branch="main",
        )

        self.analysis_run = DependencyAnalysisRun.objects.create(
            repository=self.repository,
        )

        proposals = ConstraintApprovalService.save_proposals(
            repository_id=self.repository.id,
            analysis_run_id=self.analysis_run.id,
            proposals=[
                {
                    "package": "requests",
                    "version": "2.32.5",
                    "proposal": {
                        "current_constraint": ">=2.0",
                        "proposed_constraint": "==2.32.5",
                    },
                },
                {
                    "package": "urllib3",
                    "version": "2.3.0",
                    "proposal": {
                        "current_constraint": ">=2.0",
                        "proposed_constraint": "==2.3.0",
                    },
                },
            ],
            source_content=(
                "requests>=2.0\n"
                "urllib3>=2.0\n"
            ),
        )

        self.approvals = proposals

        self.url = (
            f"/api/repositories/{self.repository.id}/"
            f"constraint-proposals/"
        )

    def review_url(self, approval_id):
        return (
            f"{self.url}{approval_id}/review/"
        )

    def test_first_decision_does_not_resume_graph(self):
        first_approval = self.approvals[0]

        with patch("repositories.views.get_checkpointer") as mock_checkpointer:
            with patch("repositories.views.build_dependency_graph") as mock_graph:

                response = self.client.post(
                    self.review_url(first_approval.id),
                    {
                        "decision": "approved",
                        "reviewed_by": "integration-test",
                    },
                    format="json",
                )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response.data["workflow_status"],
            "waiting_for_approval",
        )

        self.assertEqual(
            response.data["pending_approvals"],
            1,
        )

        mock_checkpointer.assert_not_called()
        mock_graph.assert_not_called()

    @patch("repositories.views.get_checkpointer")
    @patch("repositories.views.build_dependency_graph")
    def test_final_decision_resumes_original_graph(
        self,
        mock_build_graph,
        mock_get_checkpointer,
    ):
        first_approval, second_approval = self.approvals

        # Review the first proposal.
        first_response = self.client.post(
            self.review_url(first_approval.id),
            {
                "decision": "approved",
                "reviewed_by": "integration-test",
            },
            format="json",
        )

        self.assertEqual(
            first_response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            first_response.data["workflow_status"],
            "waiting_for_approval",
        )

        # Configure the graph returned by the production view.
        mock_graph = mock_build_graph.return_value
        mock_graph.invoke.return_value = {
            "analysis_status": "completed",
            "approved_constraint_changes": [
                {"package": "requests"},
                {"package": "urllib3"},
            ],
            "rejected_constraint_changes": [],
        }

        mock_graph.get_state.return_value.next = ()

        # Review the final proposal.
        response = self.client.post(
            self.review_url(second_approval.id),
            {
                "decision": "approved",
                "reviewed_by": "integration-test",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response.data["workflow_status"],
            "completed",
        )

        mock_get_checkpointer.assert_called_once()
        mock_build_graph.assert_called_once_with(
            checkpointer=mock_get_checkpointer.return_value
        )

        mock_graph.invoke.assert_called_once()

        # Verify that the original analysis thread is reused.
        call_args = mock_graph.invoke.call_args

        self.assertEqual(
            call_args.kwargs["config"]["configurable"]["thread_id"],
            str(self.analysis_run.thread_id),
        )

        self.assertIsInstance(
            call_args.args[0],
            Command,
        )

        self.assertEqual(
            call_args.args[0].resume["approval_id"],
            second_approval.id,
        )

        self.analysis_run.refresh_from_db()

        self.assertEqual(
            self.analysis_run.status,
            "completed",
        )
