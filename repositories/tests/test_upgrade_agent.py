from django.test import SimpleTestCase
from unittest.mock import patch

from repositories.agents.upgrade_agent import UpgradeAgent


class UpgradeAgentTests(SimpleTestCase):

    @patch.object(UpgradeAgent, "reason_about_upgrades")
    @patch("repositories.agents.upgrade_agent.plan_repository_upgrades")
    def test_plan_upgrades(self, mock_plan, mock_reason):
        expected = {
            "upgrade_candidates": [
                {"package": "requests", "status": "ready"}
            ],
            "analysis_status": "upgrades_planned",
            "dynamic_upgrade_plan": [
                {"package": "requests", "version": "2.32.0"}
            ],
            "dynamic_plan_summary": {
                "total_steps": 1,
                "eligible_for_validation": 1,
            },
        }

        assessment = {
            "overall_assessment": "UPGRADES_AVAILABLE",
            "risk_level": "LOW",
            "package_explanations": ["Upgrade candidate is available."],
            "recommended_candidates": [],
            "compatibility_concerns": [],
            "remediation_considerations": ["Review the candidate."],
            "evidence_gaps": [],
        }

        validation = {
            "valid": True,
            "validated_candidates": [],
        }

        mock_plan.return_value = expected
        mock_reason.return_value = {
            "success": True,
            "analysis": assessment,
            "validation": validation,
            "model": "test-model",
        }

        result = UpgradeAgent.plan_upgrades({"repository_id": 1})

        self.assertEqual(
            result["upgrade_candidates"],
            expected["upgrade_candidates"],
        )

        self.assertEqual(
            result["dynamic_upgrade_plan"],
            expected["dynamic_upgrade_plan"],
        )
        self.assertEqual(
            result["dynamic_plan_summary"],
            expected["dynamic_plan_summary"],
        )

        self.assertEqual(result["analysis_status"], "upgrades_planned")
        self.assertEqual(result["upgrade_assessment"], assessment)
        self.assertEqual(
            result["upgrade_assessment_validation"],
            validation,
        )
        self.assertEqual(result["upgrade_reasoning_status"], "completed")

        mock_plan.assert_called_once_with({"repository_id": 1})
        mock_reason.assert_called_once()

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

    def get_valid_upgrade_candidates(self):
        return [
            {
                "package": "requests",
                "status": "candidates_found",
                "candidates": [
                    {
                        "version": "2.32.0",
                        "upgrade_status": "ready",
                    },
                    {
                        "version": "2.33.0",
                        "upgrade_status": "incompatible_python",
                    },
                ],
            }
        ]

    def get_valid_upgrade_assessment(self):
        return {
            "overall_assessment": "UPGRADES_AVAILABLE",
            "risk_level": "LOW",
            "package_explanations": ["A compatible candidate is available."],
            "recommended_candidates": ["requests==2.32.0"],
            "compatibility_concerns": [],
            "remediation_considerations": ["Review before approval."],
            "evidence_gaps": [],
        }

    def test_validate_upgrade_assessment_success(self):
        result = UpgradeAgent.validate_upgrade_assessment(
            self.get_valid_upgrade_assessment(),
            self.get_valid_upgrade_candidates(),
        )

        self.assertTrue(result["valid"])
        self.assertEqual(
            result["validated_candidates"],
            ["requests==2.32.0"],
        )

    def test_validate_upgrade_assessment_rejects_unknown_candidate(self):
        assessment = self.get_valid_upgrade_assessment()
        assessment["recommended_candidates"] = ["requests==9.9.9"]

        with self.assertRaisesMessage(
            ValueError,
            "LLM returned unknown upgrade candidates",
        ):
            UpgradeAgent.validate_upgrade_assessment(
                assessment,
                self.get_valid_upgrade_candidates(),
            )

    def test_validate_upgrade_assessment_rejects_incompatible_candidate(self):
        assessment = self.get_valid_upgrade_assessment()
        assessment["recommended_candidates"] = ["requests==2.33.0"]

        with self.assertRaisesMessage(
            ValueError,
            "not marked ready",
        ):
            UpgradeAgent.validate_upgrade_assessment(
                assessment,
                self.get_valid_upgrade_candidates(),
            )