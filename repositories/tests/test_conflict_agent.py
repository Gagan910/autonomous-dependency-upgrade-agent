from django.test import SimpleTestCase
from unittest.mock import patch

from repositories.agents.conflict_agent import ConflictAgent


class ConflictAgentTests(SimpleTestCase):

    @patch.object(ConflictAgent, "reason_about_conflicts")
    @patch(
        "repositories.agents.conflict_agent.analyze_dependency_conflicts"
    )
    def test_analyze_conflicts(self, mock_analyze, mock_reason):
        expected = {
            "dependency_conflicts": [
                {"package": "urllib3", "reason": "Incompatible constraints"}
            ],
            "analysis_status": "conflicts_analyzed",
        }

        assessment = {
            "overall_assessment": "CONFLICTS_FOUND",
            "risk_level": "HIGH",
            "technical_explanation": ["Incompatible constraints detected."],
            "affected_packages": ["urllib3"],
            "compatibility_concerns": [],
            "resolution_considerations": ["Review version constraints."],
            "evidence_gaps": [],
        }

        validation = {
            "valid": True,
            "validated_packages": ["urllib3"],
        }

        mock_analyze.return_value = expected
        mock_reason.return_value = {
            "success": True,
            "analysis": assessment,
            "validation": validation,
            "model": "test-model",
        }

        result = ConflictAgent.analyze_conflicts({"dependencies": []})

        self.assertEqual(result["dependency_conflicts"], expected["dependency_conflicts"])
        self.assertEqual(result["analysis_status"], "conflicts_analyzed")
        self.assertEqual(result["conflict_assessment"], assessment)
        self.assertEqual(result["conflict_assessment_validation"], validation)
        self.assertEqual(result["conflict_reasoning_status"], "completed")

        mock_analyze.assert_called_once_with({"dependencies": []})
        mock_reason.assert_called_once()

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

    def get_valid_conflict_analysis(self):
        return {
            "total_packages_analyzed": 1,
            "total_conflicts": 1,
            "total_review_required": 0,
            "conflicts": [
                {
                    "package": "urllib3",
                    "status": "conflict",
                    "constraints": [],
                    "reason": "No common version.",
                }
            ],
            "review_required": [],
            "packages": [
                {
                    "package": "urllib3",
                    "constraint_count": 2,
                    "status": "conflict",
                }
            ],
        }

    def get_valid_conflict_assessment(self):
        return {
            "overall_assessment": "CONFLICTS_FOUND",
            "risk_level": "HIGH",
            "technical_explanation": ["No common version satisfies both constraints."],
            "affected_packages": ["urllib3"],
            "compatibility_concerns": [],
            "resolution_considerations": ["Review the declared constraints."],
            "evidence_gaps": [],
        }

    def test_validate_conflict_assessment_success(self):
        result = ConflictAgent.validate_conflict_assessment(
            self.get_valid_conflict_assessment(),
            self.get_valid_conflict_analysis(),
        )

        self.assertTrue(result["valid"])
        self.assertEqual(result["validated_packages"], ["urllib3"])

    def test_validate_conflict_assessment_rejects_contradiction(self):
        assessment = self.get_valid_conflict_assessment()
        assessment["overall_assessment"] = "NO_CONFLICTS"

        with self.assertRaisesMessage(
            ValueError,
            "LLM assessment contradicts deterministic conflict results",
        ):
            ConflictAgent.validate_conflict_assessment(
                assessment,
                self.get_valid_conflict_analysis(),
            )

    def test_validate_conflict_assessment_rejects_unknown_package(self):
        assessment = self.get_valid_conflict_assessment()
        assessment["affected_packages"] = ["urllib3", "flask"]

        with self.assertRaisesMessage(
            ValueError,
            "LLM returned unknown packages",
        ):
            ConflictAgent.validate_conflict_assessment(
                assessment,
                self.get_valid_conflict_analysis(),
            )