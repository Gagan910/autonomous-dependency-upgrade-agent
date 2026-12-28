
from django.test import SimpleTestCase

from repositories.services.dynamic_upgrade_planning_service import (
    DynamicUpgradePlanningService,
)


class DynamicUpgradePlanningServiceTests(SimpleTestCase):

    def setUp(self):
        self.service = DynamicUpgradePlanningService()

    def test_critical_vulnerability_gets_highest_priority(self):
        result = self.service.build_plan(
            upgrade_candidates=[
                {
                    "package": "requests",
                    "status": "candidates_found",
                    "candidates": [
                        {
                            "version": "2.32.0",
                            "upgrade_status": "ready",
                            "python_compatible": True,
                            "environment_compatible": True,
                            "requires_manual_review": False,
                            "block_reasons": [],
                        }
                    ],
                }
            ],
            vulnerabilities=[
                {
                    "package_name": "requests",
                    "severity": "critical",
                    "cvss_score": "9.8",
                    "osv_id": "OSV-TEST-001",
                }
            ],
        )

        step = result["steps"][0]

        self.assertEqual(step["priority"], "security_urgent")
        self.assertEqual(step["security"]["highest_cvss"], 9.8)
        self.assertEqual(step["security"]["vulnerability_count"], 1)

    def test_only_eligible_candidates_enter_validation_queue(self):
        result = self.service.build_plan(
            upgrade_candidates=[
                {
                    "package": "requests",
                    "candidates": [
                        {
                            "version": "2.32.0",
                            "upgrade_status": "ready",
                            "python_compatible": True,
                            "environment_compatible": True,
                            "requires_manual_review": False,
                            "block_reasons": [],
                        },
                        {
                            "version": "2.33.0",
                            "upgrade_status": "unverified",
                            "requires_manual_review": False,
                            "block_reasons": [],
                        },
                    ],
                }
            ]
        )

        statuses = {
            step["version"]: step["execution_status"]
            for step in result["steps"]
        }

        self.assertEqual(
            statuses["2.32.0"],
            "eligible_for_validation",
        )
        self.assertEqual(statuses["2.33.0"], "blocked")

    def test_constraint_change_requires_approval(self):
        result = self.service.build_plan(
            upgrade_candidates=[
                {
                    "package": "django",
                    "candidates": [
                        {
                            "version": "5.0.0",
                            "upgrade_status": "constraint_change_required",
                            "requires_manual_review": False,
                        }
                    ],
                }
            ]
        )

        step = result["steps"][0]

        self.assertEqual(
            step["execution_status"],
            "awaiting_constraint_approval",
        )
        self.assertTrue(step["approval_required"])

    def test_incompatible_candidate_is_blocked(self):
        result = self.service.build_plan(
            upgrade_candidates=[
                {
                    "package": "numpy",
                    "candidates": [
                        {
                            "version": "2.0.0",
                            "upgrade_status": "ready",
                            "python_compatible": False,
                            "environment_compatible": True,
                            "requires_manual_review": False,
                            "block_reasons": [],
                        }
                    ],
                }
            ]
        )

        self.assertEqual(
            result["steps"][0]["execution_status"],
            "blocked",
        )

    def test_plan_orders_security_critical_before_normal(self):
        result = self.service.build_plan(
            upgrade_candidates=[
                {
                    "package": "urllib3",
                    "candidates": [
                        {
                            "version": "2.3.0",
                            "upgrade_status": "ready",
                            "python_compatible": True,
                            "environment_compatible": True,
                            "requires_manual_review": False,
                            "block_reasons": [],
                        }
                    ],
                },
                {
                    "package": "requests",
                    "candidates": [
                        {
                            "version": "2.32.0",
                            "upgrade_status": "ready",
                            "python_compatible": True,
                            "environment_compatible": True,
                            "requires_manual_review": False,
                            "block_reasons": [],
                        }
                    ],
                },
            ],
            vulnerabilities=[
                {
                    "package_name": "requests",
                    "severity": "critical",
                    "cvss_score": "9.8",
                }
            ],
        )

        self.assertEqual(
            result["steps"][0]["package"],
            "requests",
        )

    def test_plan_does_not_start_execution(self):
        result = self.service.build_plan([])

        self.assertFalse(result["execution_started"])
        self.assertEqual(result["planning_status"], "completed")

    def test_empty_plan_returns_zero_counts(self):
        result = self.service.build_plan([])

        self.assertEqual(result["summary"]["total_steps"], 0)
        self.assertEqual(
            result["summary"]["eligible_for_validation"],
            0,
        )
