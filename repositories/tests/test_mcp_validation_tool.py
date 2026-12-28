
from django.test import SimpleTestCase
from unittest.mock import patch, MagicMock

from mcp_server.server import validate_approved_repository_upgrades
from repositories.agents.validation_agent import ValidationAgent


class MCPValidationToolTests(SimpleTestCase):

    def setUp(self):
        self.repository_id = 1
        self.analysis_run_id = 10

    def configure_valid_repository(self, mock_run_filter):
        mock_run_filter.return_value.first.return_value = MagicMock(
            id=self.analysis_run_id,
            repository_id=self.repository_id,
        )

    @patch("repositories.models.DependencyAnalysisRun.objects.filter")
    @patch("mcp_server.server.validate_repository_input")
    def test_invalid_repository_stops_execution(
        self,
        mock_input,
        mock_run_filter,
    ):
        mock_input.return_value = {
            "analysis_status": "failed",
            "errors": ["Invalid repository"],
        }

        result = validate_approved_repository_upgrades(
            self.repository_id,
            self.analysis_run_id,
        )

        self.assertEqual(result["analysis_status"], "failed")
        mock_run_filter.assert_not_called()

    @patch("repositories.models.DependencyAnalysisRun.objects.filter")
    @patch("mcp_server.server.validate_repository_input")
    def test_analysis_run_must_belong_to_repository(
        self,
        mock_input,
        mock_run_filter,
    ):
        mock_input.return_value = {
            "analysis_status": "validated",
        }
        mock_run_filter.return_value.first.return_value = None

        result = validate_approved_repository_upgrades(
            self.repository_id,
            self.analysis_run_id,
        )

        self.assertFalse(result["success"])
        self.assertEqual(
            result["analysis_status"],
            "analysis_run_not_found",
        )

    @patch.object(ValidationAgent, "validate_approved_upgrades")
    @patch("mcp_server.server.ApprovalAgent.load_approval_decisions")
    @patch("mcp_server.server.RepositoryAgent.discover_dependencies")
    @patch("mcp_server.server.RepositoryAgent.load_repository_metadata")
    @patch("repositories.models.DependencyAnalysisRun.objects.filter")
    @patch("mcp_server.server.validate_repository_input")
    def test_no_approved_changes_skips_validation(
        self,
        mock_input,
        mock_run_filter,
        mock_repository,
        mock_dependencies,
        mock_approvals,
        mock_validation,
    ):
        self.configure_valid_repository(mock_run_filter)

        mock_input.return_value = {"analysis_status": "validated"}
        mock_repository.return_value = {
            "analysis_status": "repository_loaded",
            "repository_name": "owner/project",
        }
        mock_dependencies.return_value = {
            "analysis_status": "dependencies_loaded",
        }
        mock_approvals.return_value = {
            "analysis_status": "approval_decisions_loaded",
            "approved_constraint_changes": [],
            "pending_constraint_changes": [{"package": "requests"}],
            "rejected_constraint_changes": [{"package": "urllib3"}],
        }

        result = validate_approved_repository_upgrades(
            self.repository_id,
            self.analysis_run_id,
        )

        self.assertTrue(result["success"])
        self.assertEqual(result["analysis_status"], "no_approved_changes")
        self.assertEqual(result["approved"], 0)
        self.assertEqual(result["pending"], 1)
        self.assertEqual(result["rejected"], 1)
        mock_validation.assert_not_called()

        approval_state = mock_approvals.call_args.args[0]
        self.assertEqual(
            approval_state["analysis_run_id"],
            self.analysis_run_id,
        )

    @patch.object(ValidationAgent, "validate_approved_upgrades")
    @patch("mcp_server.server.ApprovalAgent.load_approval_decisions")
    @patch("mcp_server.server.RepositoryAgent.discover_dependencies")
    @patch("mcp_server.server.RepositoryAgent.load_repository_metadata")
    @patch("repositories.models.DependencyAnalysisRun.objects.filter")
    @patch("mcp_server.server.validate_repository_input")
    def test_approved_changes_are_sent_to_validation_agent(
        self,
        mock_input,
        mock_run_filter,
        mock_repository,
        mock_dependencies,
        mock_approvals,
        mock_validation,
    ):
        self.configure_valid_repository(mock_run_filter)

        approved = [
            {
                "package": "requests",
                "version": "2.32.0",
                "status": "approved",
            }
        ]

        mock_input.return_value = {"analysis_status": "validated"}
        mock_repository.return_value = {
            "analysis_status": "repository_loaded",
            "repository_name": "owner/project",
        }
        mock_dependencies.return_value = {
            "analysis_status": "dependencies_loaded",
        }
        mock_approvals.return_value = {
            "analysis_status": "approval_decisions_loaded",
            "approved_constraint_changes": approved,
            "pending_constraint_changes": [],
            "rejected_constraint_changes": [],
        }
        mock_validation.return_value = {
            "validation_results": [
                {"package": "requests", "success": True}
            ],
            "analysis_status": "validations_completed",
        }

        result = validate_approved_repository_upgrades(
            self.repository_id,
            self.analysis_run_id,
        )

        self.assertTrue(result["success"])
        self.assertEqual(
            result["analysis_status"],
            "validations_completed",
        )

        validation_state = mock_validation.call_args.args[0]

        self.assertEqual(
            validation_state["approved_constraint_changes"],
            approved,
        )
        self.assertEqual(
            validation_state["analysis_run_id"],
            self.analysis_run_id,
        )
        mock_validation.assert_called_once()
