from django.test import SimpleTestCase
from unittest.mock import patch

from repositories.agents.upgrade_agent import UpgradeAgent


class UpgradeAgentTests(SimpleTestCase):

    @patch("repositories.agents.upgrade_agent.plan_repository_upgrades")
    def test_plan_upgrades(self, mock_plan):
        expected = {
            "upgrade_candidates": [
                {"package": "requests", "status": "ready"}
            ],
            "analysis_status": "upgrades_planned",
        }

        mock_plan.return_value = expected

        result = UpgradeAgent.plan_upgrades({"repository_id": 1})

        self.assertEqual(result, expected)
        mock_plan.assert_called_once_with({"repository_id": 1})

    def test_get_upgrade_summary(self):
        state = {
            "upgrade_candidates": [
                {"package": "requests", "status": "ready"},
                {"package": "urllib3", "status": "blocked"},
                {"package": "flask", "status": "review_required"},
                {"package": "django", "status": "unverified"},
                {"package": "numpy", "status": "error"},
            ]
        }

        result = UpgradeAgent.get_upgrade_summary(state)

        self.assertEqual(result["total_packages"], 5)
        self.assertEqual(result["ready"], 1)
        self.assertEqual(result["blocked"], 1)
        self.assertEqual(result["review_required"], 1)
        self.assertEqual(result["unverified"], 1)
        self.assertEqual(result["errors"], 1)