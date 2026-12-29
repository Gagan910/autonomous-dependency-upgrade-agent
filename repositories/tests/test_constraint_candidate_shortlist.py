
from unittest import TestCase
from unittest.mock import patch

from repositories.agents.nodes import evaluate_upgrade_approvals


class ConstraintCandidateShortlistTests(TestCase):

    def setUp(self):
        self.candidate = {
            "upgrade_status": "constraint_change_required",
            "requires_manual_review": True,
            "block_reasons": [],
            "python_compatible": True,
            "environment_compatible": True,
            "upgrade_impact": {"status": "conflict"},
        }

    @patch("repositories.agents.nodes.UpgradeApprovalService")
    def test_limits_candidates_to_two_per_package(self, mock_service):
        mock_service.return_value.evaluate_candidate.return_value = {
            "eligible": False,
            "status": "requires_constraint_change",
            "reason": "Constraint change required.",
            "action": "review_dependency_constraints",
        }

        versions = [
            "9.2.0", "9.1.1", "9.1.0", "9.0.4",
            "8.0.0", "7.3.0",
        ]

        state = {
            "upgrade_candidates": [{
                "package": "Sphinx",
                "dependency_file_id": 1,
                "dependency_file_path": "requirements.txt",
                "constraint": "==7.2.6",
                "candidates": [
                    {**self.candidate, "version": version}
                    for version in versions
                ],
            }]
        }

        result = evaluate_upgrade_approvals(state)

        selected = result["constraint_change_candidates"]

        self.assertEqual(len(selected), 2)
        self.assertEqual(
            [item["version"] for item in selected],
            ["7.3.0", "8.0.0"],
        )

    @patch("repositories.agents.nodes.UpgradeApprovalService")
    def test_keeps_two_candidates_for_each_package(self, mock_service):
        mock_service.return_value.evaluate_candidate.return_value = {
            "eligible": False,
            "status": "requires_constraint_change",
            "reason": "Constraint change required.",
            "action": "review_dependency_constraints",
        }

        plans = []

        for package in ["Sphinx", "Django"]:
            plans.append({
                "package": package,
                "dependency_file_id": 1,
                "constraint": "==1.0.0",
                "candidates": [
                    {**self.candidate, "version": version}
                    for version in ["1.1.0", "1.2.0", "1.3.0"]
                ],
            })

        result = evaluate_upgrade_approvals({
            "upgrade_candidates": plans
        })

        selected = result["constraint_change_candidates"]

        self.assertEqual(len(selected), 4)

        counts = {}
        for item in selected:
            counts[item["package"]] = counts.get(item["package"], 0) + 1

        self.assertEqual(counts, {"Sphinx": 2, "Django": 2})

    @patch("repositories.agents.nodes.UpgradeApprovalService")
    def test_excludes_incompatible_candidates(self, mock_service):
        def evaluate(candidate):
            if candidate.get("python_compatible") is False:
                return {
                    "eligible": False,
                    "status": "rejected",
                    "reason": "Python incompatible.",
                    "action": "reject",
                }

            return {
                "eligible": False,
                "status": "requires_constraint_change",
                "reason": "Constraint change required.",
                "action": "review_dependency_constraints",
            }

        mock_service.return_value.evaluate_candidate.side_effect = evaluate

        candidates = [
            {**self.candidate, "version": "1.1.0"},
            {
                **self.candidate,
                "version": "1.2.0",
                "python_compatible": False,
            },
        ]

        result = evaluate_upgrade_approvals({
            "upgrade_candidates": [{
                "package": "Sphinx",
                "dependency_file_id": 1,
                "constraint": "==1.0.0",
                "candidates": candidates,
            }]
        })

        self.assertEqual(
            [item["version"] for item in result["constraint_change_candidates"]],
            ["1.1.0"],
        )
        self.assertEqual(len(result["rejected_candidates"]), 1)

    @patch("repositories.agents.nodes.UpgradeApprovalService")
    def test_excludes_invalid_version_strings(self, mock_service):
        mock_service.return_value.evaluate_candidate.return_value = {
            "eligible": False,
            "status": "requires_constraint_change",
            "reason": "Constraint change required.",
            "action": "review_dependency_constraints",
        }

        candidates = [
            {**self.candidate, "version": "1.1.0"},
            {**self.candidate, "version": "not-a-version"},
        ]

        result = evaluate_upgrade_approvals({
            "upgrade_candidates": [{
                "package": "Sphinx",
                "dependency_file_id": 1,
                "constraint": "==1.0.0",
                "candidates": candidates,
            }]
        })

        self.assertEqual(
            [item["version"] for item in result["constraint_change_candidates"]],
            ["1.1.0"],
        )
        self.assertEqual(len(result["rejected_candidates"]), 1)
