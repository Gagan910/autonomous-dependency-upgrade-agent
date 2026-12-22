
from django.test import SimpleTestCase

from repositories.services.environment_compatibility_service import (
    EnvironmentCompatibilityService,
)


class EnvironmentCompatibilityServiceTests(SimpleTestCase):

    def test_get_current_environment_tags(self):
        tags = (
            EnvironmentCompatibilityService
            .get_current_environment_tags()
        )

        self.assertIsInstance(tags, set)
        self.assertGreater(len(tags), 0)

    def test_python_version_is_compatible(self):
        result = (
            EnvironmentCompatibilityService
            .is_python_version_compatible(
                ">=3.10",
                "3.12",
            )
        )

        self.assertTrue(result)

    def test_python_version_is_incompatible(self):
        result = (
            EnvironmentCompatibilityService
            .is_python_version_compatible(
                "<3.12",
                "3.12",
            )
        )

        self.assertFalse(result)

    def test_missing_python_requirement_is_compatible(self):
        result = (
            EnvironmentCompatibilityService
            .is_python_version_compatible(
                None,
                "3.12",
            )
        )

        self.assertTrue(result)

    def test_invalid_python_requirement_is_rejected(self):
        result = (
            EnvironmentCompatibilityService
            .is_python_version_compatible(
                "invalid-requirement",
                "3.12",
            )
        )

        self.assertFalse(result)

    def test_selects_compatible_wheel(self):
        environment = {
            "python_version": "3.12",
            "implementation": "cpython",
            "interpreter": "cp312",
            "abi_tags": ["cp312"],
            "platform_tags": ["win_amd64"],
        }

        distribution_files = [
            {
                "filename": "example-1.0.0-cp312-cp312-win_amd64.whl",
                "requires_python": ">=3.10",
                "is_yanked": False,
            },
        ]

        result = (
            EnvironmentCompatibilityService
            .select_compatible_wheel(
                distribution_files,
                environment,
            )
        )

        self.assertEqual(result, distribution_files[0])

    def test_skips_yanked_wheel(self):
        environment = {
            "python_version": "3.12",
            "implementation": "cpython",
            "interpreter": "cp312",
            "abi_tags": ["cp312"],
            "platform_tags": ["win_amd64"],
        }

        distribution_files = [
            {
                "filename": "example-1.0.0-cp312-cp312-win_amd64.whl",
                "requires_python": ">=3.10",
                "is_yanked": True,
            },
        ]

        result = (
            EnvironmentCompatibilityService
            .select_compatible_wheel(
                distribution_files,
                environment,
            )
        )

        self.assertIsNone(result)

    def test_skips_wheel_with_incompatible_python_requirement(self):
        environment = {
            "python_version": "3.12",
            "implementation": "cpython",
            "interpreter": "cp312",
            "abi_tags": ["cp312"],
            "platform_tags": ["win_amd64"],
        }

        distribution_files = [
            {
                "filename": "example-1.0.0-cp312-cp312-win_amd64.whl",
                "requires_python": "<3.12",
                "is_yanked": False,
            },
        ]

        result = (
            EnvironmentCompatibilityService
            .select_compatible_wheel(
                distribution_files,
                environment,
            )
        )

        self.assertIsNone(result)

    def test_skips_source_distribution(self):
        environment = {
            "python_version": "3.12",
            "implementation": "cpython",
            "interpreter": "cp312",
            "abi_tags": ["cp312"],
            "platform_tags": ["win_amd64"],
        }

        distribution_files = [
            {
                "filename": "example-1.0.0.tar.gz",
                "requires_python": ">=3.10",
                "is_yanked": False,
            },
        ]

        result = (
            EnvironmentCompatibilityService
            .select_compatible_wheel(
                distribution_files,
                environment,
            )
        )

        self.assertIsNone(result)

    def test_parses_valid_wheel_filename(self):
        tags = (
            EnvironmentCompatibilityService
            .parse_wheel_tags(
                "example_package-1.0.0-cp312-cp312-win_amd64.whl"
            )
        )

        self.assertIn(
            "cp312-cp312-win_amd64",
            tags,
        )

    def test_rejects_invalid_wheel_filename(self):
        tags = (
            EnvironmentCompatibilityService
            .parse_wheel_tags("invalid-file.whl")
        )

        self.assertEqual(tags, set())

    def test_rejects_source_distribution(self):
        tags = (
            EnvironmentCompatibilityService
            .parse_wheel_tags("example_package-1.0.0.tar.gz")
        )

        self.assertEqual(tags, set())

    def test_detects_compatible_wheel(self):
        result = (
            EnvironmentCompatibilityService
            .evaluate_wheel_compatibility(
                "example_package-1.0.0-cp312-cp312-win_amd64.whl",
                {"cp312-cp312-win_amd64"},
            )
        )

        self.assertTrue(result)

    def test_detects_incompatible_wheel(self):
        result = (
            EnvironmentCompatibilityService
            .evaluate_wheel_compatibility(
                "example_package-1.0.0-cp312-cp312-win_amd64.whl",
                {"cp312-cp312-manylinux_2_17_x86_64"},
            )
        )

        self.assertFalse(result)

    def test_returns_unknown_for_invalid_wheel(self):
        result = (
            EnvironmentCompatibilityService
            .evaluate_wheel_compatibility(
                "invalid-file.whl",
                {"cp312-cp312-win_amd64"},
            )
        )

        self.assertIsNone(result)

    def test_returns_unknown_when_supported_tags_are_missing(self):
        result = (
            EnvironmentCompatibilityService
            .evaluate_wheel_compatibility(
                "example_package-1.0.0-cp312-cp312-win_amd64.whl",
                set(),
            )
        )

        self.assertIsNone(result)
        
    
    def test_generates_windows_x86_64_tags(self):
        environment = {
            "python_version": "3.12",
            "implementation": "cpython",
            "interpreter": "cp312",
            "abi_tags": ["cp312"],
            "platform_tags": ["win_amd64"],
        }

        tags = (
            EnvironmentCompatibilityService
            .generate_target_tags(environment)
        )

        self.assertIn(
            "cp312-cp312-win_amd64",
            tags,
        )

    def test_generates_linux_x86_64_tags(self):
        environment = {
            "python_version": "3.12",
            "implementation": "cpython",
            "interpreter": "cp312",
            "abi_tags": ["cp312"],
            "platform_tags": ["manylinux_2_17_x86_64"],
        }

        tags = (
            EnvironmentCompatibilityService
            .generate_target_tags(environment)
        )

        self.assertIn(
            "cp312-cp312-manylinux_2_17_x86_64",
            tags,
        )

    def test_generates_linux_arm64_tags(self):
        environment = {
            "python_version": "3.12",
            "implementation": "cpython",
            "interpreter": "cp312",
            "abi_tags": ["cp312"],
            "platform_tags": ["manylinux_2_17_aarch64"],
        }

        tags = (
            EnvironmentCompatibilityService
            .generate_target_tags(environment)
        )

        self.assertIn(
            "cp312-cp312-manylinux_2_17_aarch64",
            tags,
        )

    def test_generates_macos_arm64_tags(self):
        environment = {
            "python_version": "3.12",
            "implementation": "cpython",
            "interpreter": "cp312",
            "abi_tags": ["cp312"],
            "platform_tags": ["macosx_11_0_arm64"],
        }

        tags = (
            EnvironmentCompatibilityService
            .generate_target_tags(environment)
        )

        self.assertIn(
            "cp312-cp312-macosx_11_0_arm64",
            tags,
        )

    def test_rejects_missing_platform_tags(self):
        environment = {
            "python_version": "3.12",
            "implementation": "cpython",
            "interpreter": "cp312",
            "abi_tags": ["cp312"],
            "platform_tags": [],
        }

        with self.assertRaises(ValueError):
            EnvironmentCompatibilityService.generate_target_tags(
                environment
            )


    def test_evaluates_wheel_for_matching_target_environment(self):
        environment = {
            "python_version": "3.12",
            "implementation": "cpython",
            "interpreter": "cp312",
            "abi_tags": ["cp312"],
            "platform_tags": ["win_amd64"],
        }

        result = (
            EnvironmentCompatibilityService
            .evaluate_wheel_for_target_environment(
                "example_package-1.0.0-cp312-cp312-win_amd64.whl",
                environment,
            )
        )

        self.assertTrue(result)

    def test_rejects_wheel_for_different_target_platform(self):
        environment = {
            "python_version": "3.12",
            "implementation": "cpython",
            "interpreter": "cp312",
            "abi_tags": ["cp312"],
            "platform_tags": ["manylinux_2_17_x86_64"],
        }

        result = (
            EnvironmentCompatibilityService
            .evaluate_wheel_for_target_environment(
                "example_package-1.0.0-cp312-cp312-win_amd64.whl",
                environment,
            )
        )

        self.assertFalse(result)

    def test_evaluates_wheel_for_linux_arm64_target(self):
        environment = {
            "python_version": "3.12",
            "implementation": "cpython",
            "interpreter": "cp312",
            "abi_tags": ["cp312"],
            "platform_tags": ["manylinux_2_17_aarch64"],
        }

        result = (
            EnvironmentCompatibilityService
            .evaluate_wheel_for_target_environment(
                "example_package-1.0.0-cp312-cp312-manylinux_2_17_aarch64.whl",
                environment,
            )
        )

        self.assertTrue(result)


    def test_classifies_compatible_wheel(self):
        environment = {
            "python_version": "3.12",
            "implementation": "cpython",
            "interpreter": "cp312",
            "abi_tags": ["cp312"],
            "platform_tags": ["win_amd64"],
        }

        result = (
            EnvironmentCompatibilityService
            .classify_distribution_artifact(
                "example-1.0-cp312-cp312-win_amd64.whl",
                environment,
            )
        )

        self.assertEqual(result["artifact_type"], "wheel")
        self.assertEqual(result["status"], "wheel_compatible")
        self.assertTrue(result["compatibility"])

    def test_classifies_incompatible_wheel(self):
        environment = {
            "python_version": "3.12",
            "implementation": "cpython",
            "interpreter": "cp312",
            "abi_tags": ["cp312"],
            "platform_tags": ["manylinux_2_17_x86_64"],
        }

        result = (
            EnvironmentCompatibilityService
            .classify_distribution_artifact(
                "example-1.0-cp312-cp312-win_amd64.whl",
                environment,
            )
        )

        self.assertEqual(result["status"], "wheel_incompatible")
        self.assertFalse(result["compatibility"])

    def test_classifies_source_distribution(self):
        result = (
            EnvironmentCompatibilityService
            .classify_distribution_artifact(
                "example-1.0.tar.gz",
                {},
            )
        )

        self.assertEqual(
            result["artifact_type"],
            "source_distribution",
        )
        self.assertEqual(
            result["status"],
            "source_build_required",
        )
        self.assertIsNone(result["compatibility"])

    def test_classifies_unknown_artifact(self):
        result = (
            EnvironmentCompatibilityService
            .classify_distribution_artifact(
                "example-1.0.unknown",
                {},
            )
        )

        self.assertEqual(result["artifact_type"], "unknown")
        self.assertEqual(result["status"], "unsupported_artifact")
        self.assertIsNone(result["compatibility"])
