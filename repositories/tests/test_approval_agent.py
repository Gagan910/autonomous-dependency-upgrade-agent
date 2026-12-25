from django.test import SimpleTestCase
from unittest.mock import patch

from repositories.agents.approval_agent import ApprovalAgent


class ApprovalAgentTests(SimpleTestCase):

    @patch(
        "repositories.agents.approval_agent.evaluate_upgrade_approvals"
    )
    def test_evaluate_upgrades(self, mock_evaluate):
        expected = {"approved_candidates": []}
        mock_evaluate.return_value = expected

        result = ApprovalAgent.evaluate_upgrades({"upgrade_candidates": []})

        self.assertEqual(result, expected)
        mock_evaluate.assert_called_once_with({"upgrade_candidates": []})

    @patch(
        "repositories.agents.approval_agent.propose_constraint_changes"
    )
    def test_propose_constraint_changes(self, mock_propose):
        expected = {"constraint_change_proposals": []}
        mock_propose.return_value = expected

        result = ApprovalAgent.propose_constraint_changes(
            {"constraint_change_candidates": []}
        )

        self.assertEqual(result, expected)
        mock_propose.assert_called_once_with(
            {"constraint_change_candidates": []}
        )

    @patch(
        "repositories.agents.approval_agent.load_constraint_approval_decisions"
    )
    def test_load_approval_decisions(self, mock_load):
        expected = {
            "approved_constraint_changes": [],
            "rejected_constraint_changes": [],
            "pending_constraint_changes": [],
        }
        mock_load.return_value = expected

        result = ApprovalAgent.load_approval_decisions(
            {"repository_id": 1}
        )

        self.assertEqual(result, expected)
        mock_load.assert_called_once_with({"repository_id": 1})