from django.test import SimpleTestCase
from unittest.mock import patch

from repositories.agents.conflict_agent import ConflictAgent


class ConflictAgentTests(SimpleTestCase):

    @patch(
        "repositories.agents.conflict_agent.analyze_dependency_conflicts"
    )
    def test_analyze_conflicts(self, mock_analyze):
        expected = {
            "dependency_conflicts": [
                {"package": "urllib3", "reason": "Incompatible constraints"}
            ],
            "analysis_status": "conflicts_analyzed",
        }

        mock_analyze.return_value = expected

        result = ConflictAgent.analyze_conflicts(
            {"dependencies": []}
        )

        self.assertEqual(result, expected)
        mock_analyze.assert_called_once_with({"dependencies": []})

    def test_get_conflict_summary_with_conflicts(self):
        state = {
            "dependency_conflicts": [
                {"package": "urllib3"},
                {"package": "requests"},
            ]
        }

        result = ConflictAgent.get_conflict_summary(state)

        self.assertEqual(result["total_conflicts"], 2)
        self.assertTrue(result["has_conflicts"])

    def test_get_conflict_summary_without_conflicts(self):
        result = ConflictAgent.get_conflict_summary(
            {"dependency_conflicts": []}
        )

        self.assertEqual(result["total_conflicts"], 0)
        self.assertFalse(result["has_conflicts"])
