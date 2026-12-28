from django.test import SimpleTestCase
from unittest.mock import patch

from repositories.agents.approval_agent import ApprovalAgent


class ApprovalAgentTests(SimpleTestCase):

    @patch.object(ApprovalAgent, "reason_about_approvals")
    @patch(
        "repositories.agents.approval_agent.evaluate_upgrade_approvals"
    )
    def test_evaluate_upgrades(self, mock_evaluate, mock_reason):
        expected = {
            "approved_candidates": [],
            "rejected_candidates": [],
            "constraint_change_candidates": [],
        }

        assessment = {
            "overall_assessment": "NO_CANDIDATES",
            "risk_level": "LOW",
            "approval_explanations": [],
            "eligible_candidates": [],
            "rejected_candidates": [],
            "constraint_change_candidates": [],
            "review_considerations": [],
            "evidence_gaps": [],
        }

        validation = {
            "valid": True,
            "validated_candidates": [],
        }

        mock_evaluate.return_value = expected
        mock_reason.return_value = {
            "success": True,
            "analysis": assessment,
            "validation": validation,
            "model": "test-model",
        }

        result = ApprovalAgent.evaluate_upgrades(
            {"upgrade_candidates": []}
        )

        self.assertEqual(result["approved_candidates"], [])
        self.assertEqual(result["approval_assessment"], assessment)
        self.assertEqual(
            result["approval_assessment_validation"],
            validation,
        )
        self.assertEqual(
            result["approval_reasoning_status"],
            "completed",
        )

        mock_evaluate.assert_called_once()
        mock_reason.assert_called_once()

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

    def get_valid_approval_state(self):
        return {
            "approved_candidates": [
                {"package": "requests", "version": "2.32.0"}
            ],
            "rejected_candidates": [
                {"package": "urllib3", "version": "2.2.0"}
            ],
            "constraint_change_candidates": [
                {"package": "django", "version": "5.2.0"}
            ],
        }

    def get_valid_approval_assessment(self):
        return {
            "overall_assessment": "MIXED",
            "risk_level": "MODERATE",
            "approval_explanations": [
                "One candidate is eligible for automated validation."
            ],
            "eligible_candidates": ["requests==2.32.0"],
            "rejected_candidates": ["urllib3==2.2.0"],
            "constraint_change_candidates": ["django==5.2.0"],
            "review_considerations": [
                "Review the proposed Django constraint change."
            ],
            "evidence_gaps": [],
        }

    def test_validate_approval_assessment_success(self):
        result = ApprovalAgent.validate_approval_assessment(
            self.get_valid_approval_assessment(),
            self.get_valid_approval_state(),
        )

        self.assertTrue(result["valid"])
        self.assertEqual(
            result["validated_candidates"],
            ["requests==2.32.0"],
        )

    def test_validate_approval_assessment_rejects_reclassified_candidate(self):
        assessment = self.get_valid_approval_assessment()
        assessment["eligible_candidates"] = ["urllib3==2.2.0"]

        with self.assertRaisesMessage(
            ValueError,
            "does not match deterministic approval results",
        ):
            ApprovalAgent.validate_approval_assessment(
                assessment,
                self.get_valid_approval_state(),
            )

    def test_validate_approval_assessment_rejects_missing_candidate(self):
        assessment = self.get_valid_approval_assessment()
        assessment["rejected_candidates"] = []

        with self.assertRaisesMessage(
            ValueError,
            "does not match deterministic approval results",
        ):
            ApprovalAgent.validate_approval_assessment(
                assessment,
                self.get_valid_approval_state(),
            )