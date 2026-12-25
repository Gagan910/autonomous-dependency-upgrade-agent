from django.test import SimpleTestCase
from unittest.mock import patch

from repositories.agents.validation_agent import ValidationAgent


class ValidationAgentTests(SimpleTestCase):

    @patch(
        "repositories.agents.validation_agent.validate_approved_upgrades"
    )
    def test_validate_approved_upgrades(self, mock_validate):
        expected = {
            "validation_results": [
                {"package": "requests", "success": True}
            ],
            "analysis_status": "validations_completed",
        }

        mock_validate.return_value = expected

        result = ValidationAgent.validate_approved_upgrades(
            {"approved_constraint_changes": []}
        )

        self.assertEqual(result, expected)
        mock_validate.assert_called_once_with(
            {"approved_constraint_changes": []}
        )

    def test_get_validation_summary(self):
        state = {
            "validation_results": [
                {"package": "requests", "success": True},
                {"package": "urllib3", "success": True},
                {"package": "flask", "success": False},
            ]
        }

        result = ValidationAgent.get_validation_summary(state)

        self.assertEqual(result["total"], 3)
        self.assertEqual(result["successful"], 2)
        self.assertEqual(result["failed"], 1)
        self.assertFalse(result["all_passed"])

    def test_get_validation_summary_with_no_results(self):
        result = ValidationAgent.get_validation_summary(
            {"validation_results": []}
        )

        self.assertEqual(result["total"], 0)
        self.assertEqual(result["successful"], 0)
        self.assertEqual(result["failed"], 0)
        self.assertTrue(result["all_passed"])