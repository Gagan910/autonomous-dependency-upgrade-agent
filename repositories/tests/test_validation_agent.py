from django.test import SimpleTestCase
from unittest.mock import patch

from repositories.agents.validation_agent import ValidationAgent


class ValidationAgentTests(SimpleTestCase):

    @patch.object(ValidationAgent, "reason_about_validation")
    @patch(
        "repositories.agents.validation_agent.validate_approved_upgrades"
    )
    def test_validate_approved_upgrades(
        self,
        mock_validate,
        mock_reasoning,
    ):
        expected = {
            "validation_results": [
                {"package": "requests", "success": True}
            ],
            "analysis_status": "validations_completed",
        }

        reasoning_result = {
            "analysis": {"overall_assessment": "ALL_PASSED"},
            "validation": {"valid": True},
        }

        mock_validate.return_value = expected
        mock_reasoning.return_value = reasoning_result

        result = ValidationAgent.validate_approved_upgrades(
            {"approved_constraint_changes": []}
        )

        self.assertEqual(
            result["validation_results"],
            expected["validation_results"],
        )
        self.assertEqual(
            result["validation_assessment"],
            reasoning_result["analysis"],
        )
        self.assertEqual(
            result["validation_assessment_validation"],
            reasoning_result["validation"],
        )
        self.assertEqual(
            result["validation_reasoning_status"],
            "completed",
        )

        mock_validate.assert_called_once_with(
            {"approved_constraint_changes": []}
        )
        mock_reasoning.assert_called_once()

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

    def get_valid_validation_state(self):
        return {
            "validation_results": [
                {
                    "package": "requests",
                    "version": "2.32.0",
                    "success": True,
                },
                {
                    "package": "urllib3",
                    "version": "2.2.0",
                    "success": False,
                },
            ]
        }

    def get_valid_validation_assessment(self):
        return {
            "overall_assessment": "SOME_FAILED",
            "risk_level": "MODERATE",
            "validation_explanations": [
                "One candidate passed and one failed."
            ],
            "successful_candidates": ["requests==2.32.0"],
            "failed_candidates": ["urllib3==2.2.0"],
            "failure_analysis": ["urllib3 validation failed."],
            "review_considerations": ["Investigate the failure."],
            "evidence_gaps": [],
        }

    def test_validate_validation_assessment_success(self):
        state = self.get_valid_validation_state()
        analysis = self.get_valid_validation_assessment()

        result = ValidationAgent.validate_validation_assessment(
            analysis,
            state,
        )

        self.assertTrue(result["valid"])
        self.assertEqual(
            result["validated_candidates"],
            ["requests==2.32.0", "urllib3==2.2.0"],
        )

    def test_validate_validation_assessment_rejects_reclassified_candidate(self):
        state = self.get_valid_validation_state()
        analysis = self.get_valid_validation_assessment()

        analysis["successful_candidates"] = ["urllib3==2.2.0"]

        with self.assertRaisesRegex(
            ValueError,
            "Successful candidates do not match",
        ):
            ValidationAgent.validate_validation_assessment(
                analysis,
                state,
            )

    def test_validate_validation_assessment_rejects_wrong_overall_assessment(self):
        state = self.get_valid_validation_state()
        analysis = self.get_valid_validation_assessment()

        analysis["overall_assessment"] = "ALL_PASSED"

        with self.assertRaisesRegex(
            ValueError,
            "Overall assessment does not match",
        ):
            ValidationAgent.validate_validation_assessment(
                analysis,
                state,
            )