from django.test import SimpleTestCase
from unittest.mock import patch

from repositories.agents.security_agent import SecurityAgent


class SecurityAgentTests(SimpleTestCase):

    @patch(
        "repositories.agents.security_agent.load_repository_vulnerabilities"
    )
    def test_analyze_repository_vulnerabilities(self, mock_load):
        expected = {
            "vulnerabilities": [
                {
                    "package_name": "requests",
                    "severity": "HIGH",
                }
            ],
            "analysis_status": "vulnerabilities_loaded",
        }

        mock_load.return_value = expected

        result = SecurityAgent.analyze_repository_vulnerabilities(
            {"repository_id": 1}
        )

        self.assertEqual(result, expected)
        mock_load.assert_called_once_with({"repository_id": 1})

    def test_get_vulnerability_summary(self):
        state = {
            "vulnerabilities": [
                {"package_name": "requests", "severity": "HIGH"},
                {"package_name": "urllib3", "severity": "CRITICAL"},
                {"package_name": "requests", "severity": "HIGH"},
                {"package_name": "flask", "severity": None},
            ]
        }

        result = SecurityAgent.get_vulnerability_summary(state)

        self.assertEqual(result["total_vulnerabilities"], 4)
        self.assertEqual(
            result["severity_counts"],
            {
                "HIGH": 2,
                "CRITICAL": 1,
                "UNKNOWN": 1,
            },
        )
        self.assertEqual(
            result["affected_packages"],
            ["flask", "requests", "urllib3"],
        )