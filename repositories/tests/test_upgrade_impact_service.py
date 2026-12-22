
from copy import deepcopy
from django.test import SimpleTestCase

from repositories.services.upgrade_impact_service import (
    UpgradeImpactService,
)


class UpgradeImpactServiceTests(SimpleTestCase):

    def setUp(self):
        self.service = UpgradeImpactService()

    def test_upgrade_without_affected_dependencies(self):
        dependencies = [
            {
                "name": "requests",
                "version_specifier": ">=2.0,<3.0",
                "group": "runtime",
                "is_applicable": True,
            },
            {
                "name": "urllib3",
                "version_specifier": ">=2.0,<3.0",
                "group": "runtime",
                "is_applicable": True,
            },
        ]

        result = self.service.analyze_upgrade_impact(
            dependencies,
            "requests",
            "2.31.0",
        )

        self.assertEqual(result["status"], "compatible")
        self.assertEqual(result["total_affected"], 0)

    def test_upgrade_detects_violated_dependency_constraint(self):
        dependencies = [
            {
                "name": "urllib3",
                "version_specifier": ">=2.0,<3.0",
                "group": "runtime",
                "is_applicable": True,
            },
        ]

        result = self.service.analyze_upgrade_impact(
            dependencies,
            "urllib3",
            "3.0.0",
        )

        self.assertEqual(result["status"], "conflict")
        self.assertEqual(result["total_affected"], 1)

    def test_upgrade_detects_multiple_affected_dependencies(self):
        dependencies = [
            {
                "name": "urllib3",
                "version_specifier": ">=2.0,<3.0",
                "group": "runtime",
                "is_applicable": True,
            },
            {
                "name": "urllib3",
                "version_specifier": "<2.5",
                "group": "development",
                "is_applicable": True,
            },
        ]

        result = self.service.analyze_upgrade_impact(
            dependencies,
            "urllib3",
            "3.0.0",
        )

        self.assertEqual(result["status"], "conflict")
        self.assertEqual(result["total_affected"], 2)

    def test_upgrade_returns_review_for_uncertain_markers(self):
        dependencies = [
            {
                "name": "urllib3",
                "version_specifier": ">=2.0,<3.0",
                "group": "runtime",
                "marker": 'python_version >= "3.10"',
                "is_applicable": True,
            },
        ]

        result = self.service.analyze_upgrade_impact(
            dependencies,
            "urllib3",
            "3.0.0",
        )

        self.assertEqual(result["status"], "requires_review")
        self.assertEqual(result["total_review_required"], 1)

    def test_upgrade_analysis_does_not_modify_original_dependencies(self):
        dependencies = [
            {
                "name": "urllib3",
                "version_specifier": ">=2.0,<3.0",
                "group": "runtime",
                "is_applicable": True,
            },
        ]

        original_dependencies = deepcopy(dependencies)

        self.service.analyze_upgrade_impact(
            dependencies,
            "urllib3",
            "3.0.0",
        )

        self.assertEqual(dependencies, original_dependencies)


    def test_upgrade_satisfying_all_constraints_is_compatible(self):
        dependencies = [
            {
                "name": "urllib3",
                "version_specifier": ">=2.0,<3.0",
                "group": "runtime",
                "is_applicable": True,
            },
            {
                "name": "urllib3",
                "version_specifier": ">=2.5",
                "group": "development",
                "is_applicable": True,
            },
        ]

        result = self.service.analyze_upgrade_impact(
            dependencies,
            "urllib3",
            "2.6.0",
        )

        self.assertEqual(result["status"], "compatible")
        self.assertEqual(result["total_affected"], 0)

    def test_ignores_unrelated_packages(self):
        dependencies = [
            {
                "name": "requests",
                "version_specifier": "<2.0",
                "group": "runtime",
                "is_applicable": True,
            },
        ]

        result = self.service.analyze_upgrade_impact(
            dependencies,
            "urllib3",
            "3.0.0",
        )

        self.assertEqual(result["status"], "compatible")
        self.assertEqual(result["total_affected"], 0)

    def test_ignores_dependency_with_false_environment_marker(self):
        dependencies = [
            {
                "name": "urllib3",
                "version_specifier": "<2.0",
                "group": "runtime",
                "marker": 'sys_platform == "linux"',
                "is_applicable": True,
            },
        ]

        result = self.service.analyze_upgrade_impact(
            dependencies,
            "urllib3",
            "3.0.0",
            target_environment={
                "sys_platform": "win32",
                "os_name": "nt",
                "platform_system": "Windows",
            },
        )

        self.assertEqual(result["status"], "compatible")
        self.assertEqual(result["total_affected"], 0)

    def test_invalid_constraint_requires_review(self):
        dependencies = [
            {
                "name": "urllib3",
                "version_specifier": "=>2.0",
                "group": "runtime",
                "is_applicable": True,
            },
        ]

        result = self.service.analyze_upgrade_impact(
            dependencies,
            "urllib3",
            "3.0.0",
        )

        self.assertEqual(result["status"], "requires_review")
        self.assertEqual(result["total_review_required"], 1)

    def test_identifies_affected_dependency_groups(self):
        dependencies = [
            {
                "name": "urllib3",
                "version_specifier": "<3.0",
                "group": "runtime",
                "is_applicable": True,
            },
            {
                "name": "urllib3",
                "version_specifier": "<2.5",
                "group": "development",
                "is_applicable": True,
            },
        ]

        result = self.service.analyze_upgrade_impact(
            dependencies,
            "urllib3",
            "3.0.0",
        )

        affected_groups = {
            item["group"]
            for item in result["affected_dependencies"]
        }

        self.assertEqual(result["status"], "conflict")
        self.assertEqual(result["total_affected"], 2)
        self.assertEqual(
            affected_groups,
            {"runtime", "development"},
        )


    def test_invalid_environment_marker_requires_review(self):
        dependencies = [
            {
                "name": "urllib3",
                "version_specifier": "<2.0",
                "group": "runtime",
                "marker": "this is not a valid marker",
                "is_applicable": True,
            },
        ]

        result = self.service.analyze_upgrade_impact(
            dependencies,
            "urllib3",
            "3.0.0",
            target_environment={
                "python_version": "3.12",
                "sys_platform": "win32",
                "os_name": "nt",
                "platform_system": "Windows",
            },
        )

        self.assertEqual(result["status"], "requires_review")
        self.assertEqual(result["total_review_required"], 1)

    def test_unknown_marker_environment_requires_review(self):
        dependencies = [
            {
                "name": "urllib3",
                "version_specifier": "<2.0",
                "group": "runtime",
                "marker": 'python_version >= "3.10"',
                "is_applicable": True,
            },
        ]

        result = self.service.analyze_upgrade_impact(
            dependencies,
            "urllib3",
            "3.0.0",
        )

        self.assertEqual(result["status"], "requires_review")
        self.assertEqual(result["total_review_required"], 1)

    def test_invalid_proposed_version_raises_value_error(self):
        dependencies = []

        with self.assertRaises(ValueError):
            self.service.analyze_upgrade_impact(
                dependencies,
                "urllib3",
                "not-a-version",
            )
