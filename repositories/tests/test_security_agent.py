from django.test import SimpleTestCase
from unittest.mock import patch

from repositories.agents.security_agent import SecurityAgent


class SecurityAgentTests(SimpleTestCase):

    @patch.object(SecurityAgent, "reason_about_vulnerabilities")
    @patch(
        "repositories.agents.security_agent.load_repository_vulnerabilities"
    )
    def test_analyze_repository_vulnerabilities(
        self,
        mock_load,
        mock_reason,
    ):
        vulnerabilities = [
            {
                "package_name": "requests",
                "severity": "HIGH",
            }
        ]

        mock_load.return_value = {
            "vulnerabilities": vulnerabilities,
            "analysis_status": "vulnerabilities_loaded",
        }

        assessment = {
            "overall_risk": "HIGH",
            "priority": "HIGH",
            "technical_impact": [],
            "affected_packages": ["requests"],
            "remediation_considerations": [],
            "evidence_gaps": [],
            "unsupported_claims": [],
        }

        validation = {
            "valid": True,
            "validated_packages": ["requests"],
        }

        mock_reason.return_value = {
            "success": True,
            "analysis": assessment,
            "validation": validation,
            "findings_analyzed": 1,
            "model": "test-model",
        }

        result = SecurityAgent.analyze_repository_vulnerabilities(
            {"repository_id": 1}
        )

        self.assertEqual(result["vulnerabilities"], vulnerabilities)
        self.assertEqual(result["analysis_status"], "vulnerabilities_loaded")
        self.assertEqual(result["security_assessment"], assessment)
        self.assertEqual(
            result["security_assessment_validation"],
            validation,
        )
        self.assertEqual(result["security_reasoning_status"], "completed")

        mock_load.assert_called_once_with({"repository_id": 1})
        mock_reason.assert_called_once()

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

    def get_valid_vulnerabilities(self):
        return [
            {
                "affected_ranges": [
                    {
                        "package": {
                            "name": "django",
                            "ecosystem": "PyPI",
                        }
                    }
                ]
            }
        ]

    def get_valid_analysis(self):
        return {
            "overall_risk": "MODERATE",
            "priority": "MEDIUM",
            "technical_impact": ["Potential denial of service."],
            "affected_packages": ["django"],
            "remediation_considerations": ["Review the fixed version."],
            "evidence_gaps": ["Exploit activity is unknown."],
            "unsupported_claims": [],
        }

    def test_validate_security_assessment_success(self):
        result = SecurityAgent.validate_security_assessment(
            self.get_valid_analysis(),
            self.get_valid_vulnerabilities(),
        )

        self.assertTrue(result["valid"])
        self.assertEqual(result["validated_packages"], ["django"])

    def test_validate_security_assessment_rejects_unknown_package(self):
        analysis = self.get_valid_analysis()
        analysis["affected_packages"] = ["django", "flask"]

        with self.assertRaisesMessage(
            ValueError,
            "LLM returned unknown packages",
        ):
            SecurityAgent.validate_security_assessment(
                analysis,
                self.get_valid_vulnerabilities(),
            )

    def test_validate_security_assessment_rejects_invalid_priority(self):
        analysis = self.get_valid_analysis()
        analysis["priority"] = "URGENT"

        with self.assertRaisesMessage(
            ValueError,
            "Invalid priority value",
        ):
            SecurityAgent.validate_security_assessment(
                analysis,
                self.get_valid_vulnerabilities(),
            )

    def test_validate_security_assessment_rejects_invalid_list_field(self):
        analysis = self.get_valid_analysis()
        analysis["technical_impact"] = "Potential denial of service."

        with self.assertRaisesMessage(
            ValueError,
            "technical_impact must be a list",
        ):
            SecurityAgent.validate_security_assessment(
                analysis,
                self.get_valid_vulnerabilities(),
            )