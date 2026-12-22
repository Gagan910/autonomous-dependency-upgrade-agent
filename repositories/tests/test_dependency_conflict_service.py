
from django.test import SimpleTestCase

from repositories.services.dependency_conflict_service import (
    DependencyConflictService,
)


class DependencyConflictServiceTests(SimpleTestCase):

    def setUp(self):
        self.service = DependencyConflictService()

    def test_detects_conflicting_constraints(self):
        dependencies = [
            {
                "name": "urllib3",
                "version_specifier": ">=2.0",
                "group": "runtime",
                "is_applicable": True,
            },
            {
                "name": "urllib3",
                "version_specifier": "<2.0",
                "group": "development",
                "is_applicable": True,
            },
        ]

        result = self.service.analyze_dependencies(dependencies)

        self.assertEqual(result["total_conflicts"], 1)
        self.assertEqual(
            result["conflicts"][0]["package"],
            "urllib3",
        )

    def test_accepts_compatible_constraints(self):
        dependencies = [
            {
                "name": "requests",
                "version_specifier": ">=2.0",
                "group": "runtime",
                "is_applicable": True,
            },
            {
                "name": "requests",
                "version_specifier": "<3.0",
                "group": "development",
                "is_applicable": True,
            },
        ]

        result = self.service.analyze_dependencies(dependencies)

        self.assertEqual(result["total_conflicts"], 0)

    def test_normalizes_package_names(self):
        dependencies = [
            {
                "name": "My_Package",
                "version_specifier": ">=2.0",
                "group": "runtime",
                "is_applicable": True,
            },
            {
                "name": "my-package",
                "version_specifier": "<2.0",
                "group": "development",
                "is_applicable": True,
            },
        ]

        result = self.service.analyze_dependencies(dependencies)

        self.assertEqual(result["total_conflicts"], 1)
        self.assertEqual(
            result["conflicts"][0]["package"],
            "my-package",
        )

    def test_ignores_inapplicable_dependencies(self):
        dependencies = [
            {
                "name": "urllib3",
                "version_specifier": ">=2.0",
                "group": "runtime",
                "is_applicable": True,
            },
            {
                "name": "urllib3",
                "version_specifier": "<2.0",
                "group": "development",
                "is_applicable": False,
            },
        ]

        result = self.service.analyze_dependencies(dependencies)

        self.assertEqual(result["total_conflicts"], 0)

    def test_ignores_invalid_requirement_records(self):
        dependencies = [
            {
                "raw_requirement": "invalid requirement !!!",
                "error": "Invalid requirement",
                "group": "runtime",
            },
        ]

        result = self.service.analyze_dependencies(dependencies)

        self.assertEqual(result["total_packages_analyzed"], 0)
        self.assertEqual(result["total_conflicts"], 0)


    def test_detects_conflict_between_exact_versions(self):
        dependencies = [
            {
                "name": "urllib3",
                "version_specifier": "==2.0.0",
                "group": "runtime",
                "is_applicable": True,
            },
            {
                "name": "urllib3",
                "version_specifier": "==2.1.0",
                "group": "development",
                "is_applicable": True,
            },
        ]

        result = self.service.analyze_dependencies(dependencies)

        self.assertEqual(result["total_conflicts"], 1)

    def test_detects_conflict_with_excluded_version(self):
        dependencies = [
            {
                "name": "example-package",
                "version_specifier": "==2.5.0",
                "group": "runtime",
                "is_applicable": True,
            },
            {
                "name": "example-package",
                "version_specifier": "!=2.5.0",
                "group": "development",
                "is_applicable": True,
            },
        ]

        result = self.service.analyze_dependencies(dependencies)

        self.assertEqual(result["total_conflicts"], 1)

    def test_accepts_compatible_release_constraints(self):
        dependencies = [
            {
                "name": "example-package",
                "version_specifier": "~=2.5",
                "group": "runtime",
                "is_applicable": True,
            },
            {
                "name": "example-package",
                "version_specifier": ">=2.6",
                "group": "development",
                "is_applicable": True,
            },
        ]

        result = self.service.analyze_dependencies(dependencies)

        self.assertEqual(result["total_conflicts"], 0)

    def test_detects_conflict_with_wildcard_version(self):
        dependencies = [
            {
                "name": "example-package",
                "version_specifier": "==2.5.*",
                "group": "runtime",
                "is_applicable": True,
            },
            {
                "name": "example-package",
                "version_specifier": ">=2.6",
                "group": "development",
                "is_applicable": True,
            },
        ]

        result = self.service.analyze_dependencies(dependencies)

        self.assertEqual(result["total_conflicts"], 1)

    def test_does_not_assume_different_markers_are_disjoint(self):
        dependencies = [
            {
                "name": "urllib3",
                "version_specifier": ">=2.0",
                "group": "runtime",
                "marker": "python_version >= '3.10'",
                "is_applicable": True,
            },
            {
                "name": "urllib3",
                "version_specifier": "<2.0",
                "group": "development",
                "marker": "python_version >= '3.11'",
                "is_applicable": True,
            },
        ]

        result = self.service.analyze_dependencies(dependencies)

        self.assertEqual(result["total_conflicts"], 0)
        self.assertEqual(result["total_review_required"], 1)


    def test_skips_mutually_exclusive_python_markers(self):
        dependencies = [
            {
                "name": "urllib3",
                "version_specifier": ">=2.0",
                "group": "runtime",
                "marker": 'python_version < "3.12"',
                "is_applicable": True,
            },
            {
                "name": "urllib3",
                "version_specifier": "<2.0",
                "group": "development",
                "marker": 'python_version >= "3.12"',
                "is_applicable": True,
            },
        ]

        result = self.service.analyze_dependencies(dependencies)

        self.assertEqual(result["total_conflicts"], 0)
        self.assertEqual(result["total_review_required"], 0)

    def test_marks_overlapping_python_markers_for_review(self):
        dependencies = [
            {
                "name": "urllib3",
                "version_specifier": ">=2.0",
                "group": "runtime",
                "marker": 'python_version >= "3.10"',
                "is_applicable": True,
            },
            {
                "name": "urllib3",
                "version_specifier": "<2.0",
                "group": "development",
                "marker": 'python_version >= "3.11"',
                "is_applicable": True,
            },
        ]

        result = self.service.analyze_dependencies(dependencies)

        self.assertEqual(result["total_conflicts"], 0)
        self.assertEqual(result["total_review_required"], 1)
