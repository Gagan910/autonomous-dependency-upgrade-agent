
from types import SimpleNamespace
from unittest.mock import Mock

from django.test import SimpleTestCase

from repositories.services.upgrade_planner_service import (
    UpgradePlannerService,
)
from repositories.services.upgrade_approval_service import (
    UpgradeApprovalService,
)

class UpgradePlannerServiceTests(SimpleTestCase):

    def setUp(self):
        self.dependency = SimpleNamespace(
            package_name="django",
            resolved_version="4.2.0",
            declared_version="",
            version_specifier=">=4.2,<5.0",
            dependency_file=SimpleNamespace(
                file_type="requirements.txt"
            ),
        )

        self.pypi = Mock()
        self.service = UpgradePlannerService(
            pypi_service=self.pypi
        )
        
    def test_upgrade_candidate_preserves_conflict_impact(self):

        impact_service = Mock()

        impact_service.analyze_upgrade_impact.return_value = {
            "package": "django",
            "proposed_version": "4.2.11",
            "status": "conflict",
            "total_affected": 1,
            "total_review_required": 0,
            "affected_dependencies": [
                {
                    "package": "django",
                    "group": "runtime",
                    "specifier": "<4.2.11",
                    "proposed_version": "4.2.11",
                    "reason": "The proposed version violates this dependency constraint.",
                }
            ],
            "review_required": [],
        }

        self.service.impact_service = impact_service

        self.pypi.get_available_versions.return_value = [
            {
                "version": "4.2.11",
                "is_prerelease": False,
                "is_yanked": False,
                "requires_python": [],
                "distribution_files": [],
            }
        ]

        dependency_records = [
            {
                "name": "django",
                "version_specifier": ">=4.2,<5.0",
                "group": "runtime",
                "marker": "",
                "is_applicable": True,
            }
        ]

        result = self.service.plan_dependency_upgrade(
            dependency=self.dependency,
            dependency_records=dependency_records,
        )

        candidate = result["candidates"][0]

        self.assertEqual(
            candidate["upgrade_impact"]["status"],
            "conflict",
        )

        self.assertEqual(
            candidate["upgrade_impact"]["total_affected"],
            1,
        )

    def test_upgrade_plan_includes_dependency_impact(self):

        impact_service = Mock()

        impact_service.analyze_upgrade_impact.return_value = {
            "package": "django",
            "proposed_version": "4.2.11",
            "status": "compatible",
            "total_affected": 0,
            "total_review_required": 0,
            "affected_dependencies": [],
            "review_required": [],
        }

        self.service.impact_service = impact_service

        self.pypi.get_available_versions.return_value = [
            {
                "version": "4.2.11",
                "is_prerelease": False,
                "is_yanked": False,
                "requires_python": [],
                "distribution_files": [],
            }
        ]

        dependency_records = [
            {
                "name": "django",
                "version_specifier": ">=4.2,<5.0",
                "group": "runtime",
                "marker": "",
                "is_applicable": True,
            }
        ]

        result = self.service.plan_dependency_upgrade(
            dependency=self.dependency,
            dependency_records=dependency_records,
        )

        self.assertEqual(
            result["candidates"][0]["upgrade_impact"]["status"],
            "compatible",
        )

        impact_service.analyze_upgrade_impact.assert_called_once()

    def test_finds_compatible_upgrade_candidates(self):
        self.pypi.get_available_versions.return_value = [
            {
                "version": "4.2.0",
                "is_prerelease": False,
                "is_yanked": False,
            },
            {
                "version": "4.2.1",
                "is_prerelease": False,
                "is_yanked": False,
            },
            {
                "version": "5.0.0",
                "is_prerelease": False,
                "is_yanked": False,
            },
        ]

        result = self.service.plan_dependency_upgrade(
            self.dependency
        )

        self.assertEqual(result["status"], "candidates_found")
        self.assertEqual(
            [item["version"] for item in result["candidates"]],
            ["5.0.0", "4.2.1"],
        )

        self.assertFalse(
            result["candidates"][0]["constraint_satisfied"]
        )

        self.assertTrue(
            result["candidates"][1]["constraint_satisfied"]
        )

    def test_excludes_prereleases_and_yanked_releases(self):
        self.pypi.get_available_versions.return_value = [
            {
                "version": "4.2.1",
                "is_prerelease": False,
                "is_yanked": False,
            },
            {
                "version": "4.3.0rc1",
                "is_prerelease": True,
                "is_yanked": False,
            },
            {
                "version": "4.2.2",
                "is_prerelease": False,
                "is_yanked": True,
            },
        ]

        result = self.service.plan_dependency_upgrade(
            self.dependency
        )

        self.assertEqual(
            [item["version"] for item in result["candidates"]],
            ["4.2.1"],
        )

    def test_skips_dependency_without_current_version(self):
        self.dependency.resolved_version = ""
        self.dependency.declared_version = ""

        result = self.service.plan_dependency_upgrade(
            self.dependency
        )

        self.assertEqual(result["status"], "skipped")
        self.assertEqual(result["candidates"], [])

    def test_lockfile_requires_review(self):
        self.dependency.dependency_file.file_type = "uv.lock"
        self.dependency.version_specifier = "==4.2.0"

        self.pypi.get_available_versions.return_value = [
            {
                "version": "4.2.1",
                "is_prerelease": False,
                "is_yanked": False,
            },
        ]

        result = self.service.plan_dependency_upgrade(
            self.dependency
        )

        self.assertEqual(result["status"], "review_required")
        self.assertIsNone(
            result["candidates"][0]["constraint_satisfied"]
        )


    def test_python_compatibility_rejects_newer_python_requirement(self):
        self.pypi.get_available_versions.return_value = [
            {
                "version": "4.2.1",
                "is_prerelease": False,
                "is_yanked": False,
                "requires_python": [">=3.10"],
            },
            {
                "version": "5.0.0",
                "is_prerelease": False,
                "is_yanked": False,
                "requires_python": [">=3.12"],
            },
        ]

        result = self.service.plan_dependency_upgrade(
            self.dependency,
            target_python_version="3.10",
        )

        candidates = {
            item["version"]: item
            for item in result["candidates"]
        }

        self.assertTrue(
            candidates["4.2.1"]["python_compatible"]
        )

        self.assertFalse(
            candidates["5.0.0"]["python_compatible"]
        )

    def test_python_compatibility_is_unknown_without_metadata(self):
        self.pypi.get_available_versions.return_value = [
            {
                "version": "4.2.1",
                "is_prerelease": False,
                "is_yanked": False,
                "requires_python": [],
            },
        ]

        result = self.service.plan_dependency_upgrade(
            self.dependency,
            target_python_version="3.10",
        )

        self.assertIsNone(
            result["candidates"][0]["python_compatible"]
        )


    def test_detect_repository_python_version(self):
        from unittest.mock import Mock

        python_version_service = Mock()

        python_version_service.detect_repository_version.return_value = {
            "python_version": "3.12",
            "source": "pyproject.toml",
        }

        planner = UpgradePlannerService(
            python_version_service=python_version_service,
        )

        repository = Mock()
        repository.owner = "psf"
        repository.name = "requests"

        result = planner.detect_repository_python_version(repository)

        self.assertEqual(result["python_version"], "3.12")
        self.assertEqual(result["source"], "pyproject.toml")

        python_version_service.detect_repository_version.assert_called_once_with(
            owner="psf",
            repo="requests",
        )

    def test_detect_repository_python_version_when_not_declared(self):
        from unittest.mock import Mock

        python_version_service = Mock()

        python_version_service.detect_repository_version.return_value = {
            "python_version": None,
            "source": None,
        }

        planner = UpgradePlannerService(
            python_version_service=python_version_service,
        )

        repository = Mock()
        repository.owner = "psf"
        repository.name = "requests"

        result = planner.detect_repository_python_version(repository)

        self.assertIsNone(result["python_version"])
        self.assertIsNone(result["source"])


    def test_automatic_python_detection_affects_candidates(self):
        from unittest.mock import Mock

        python_version_service = Mock()
        python_version_service.detect_repository_version.return_value = {
            "python_version": "3.10",
            "source": "pyproject.toml",
        }

        pypi_service = Mock()
        pypi_service.get_available_versions.return_value = [
            {
                "version": "4.2.1",
                "is_prerelease": False,
                "is_yanked": False,
                "requires_python": [">=3.10"],
            },
            {
                "version": "5.0.0",
                "is_prerelease": False,
                "is_yanked": False,
                "requires_python": [">=3.12"],
            },
        ]

        planner = UpgradePlannerService(
            pypi_service=pypi_service,
            python_version_service=python_version_service,
        )

        repository = Mock()
        repository.owner = "psf"
        repository.name = "requests"

        dependency = Mock()
        dependency.resolved_version = "4.0.0"
        dependency.declared_version = ""
        dependency.version_specifier = ""
        dependency.dependency_file.file_type = "poetry.lock"
        dependency.dependency_file.repository = repository

        result = planner.plan_dependency_upgrade(dependency)

        self.assertEqual(result["target_python_version"], "3.10")
        self.assertEqual(
            result["python_version_source"],
            "pyproject.toml",
        )

        compatibility = {
            item["version"]: item["python_compatible"]
            for item in result["candidates"]
        }

        self.assertTrue(compatibility["4.2.1"])
        self.assertFalse(compatibility["5.0.0"])

    def test_explicit_python_version_overrides_automatic_detection(self):
        from unittest.mock import Mock

        python_version_service = Mock()

        pypi_service = Mock()
        pypi_service.get_available_versions.return_value = [
            {
                "version": "5.0.0",
                "is_prerelease": False,
                "is_yanked": False,
                "requires_python": [">=3.12"],
            },
        ]

        planner = UpgradePlannerService(
            pypi_service=pypi_service,
            python_version_service=python_version_service,
        )

        dependency = Mock()
        dependency.resolved_version = "4.0.0"
        dependency.declared_version = ""
        dependency.version_specifier = ""
        dependency.dependency_file.file_type = "poetry.lock"
        dependency.dependency_file.repository = Mock()

        result = planner.plan_dependency_upgrade(
            dependency,
            target_python_version="3.12",
        )

        python_version_service.detect_repository_version.assert_not_called()

        self.assertEqual(result["target_python_version"], "3.12")
        self.assertIsNone(result["python_version_source"])
        self.assertTrue(result["candidates"][0]["python_compatible"])


    def test_classifies_compatible_and_incompatible_candidates(self):
        from unittest.mock import Mock

        pypi_service = Mock()
        pypi_service.get_available_versions.return_value = [
            {
                "version": "4.2.1",
                "is_prerelease": False,
                "is_yanked": False,
                "requires_python": [">=3.10"],
            },
            {
                "version": "5.0.0",
                "is_prerelease": False,
                "is_yanked": False,
                "requires_python": [">=3.12"],
            },
        ]

        python_version_service = Mock()
        python_version_service.detect_repository_version.return_value = {
            "python_version": "3.10",
            "source": "pyproject.toml",
        }

        planner = UpgradePlannerService(
            pypi_service=pypi_service,
            python_version_service=python_version_service,
        )

        repository = Mock()
        repository.owner = "psf"
        repository.name = "requests"

        dependency = Mock()
        dependency.resolved_version = "4.0.0"
        dependency.declared_version = ""
        dependency.version_specifier = ""
        dependency.dependency_file.file_type = "poetry.lock"
        dependency.dependency_file.repository = repository

        result = planner.plan_dependency_upgrade(dependency)

        self.assertEqual(
            [item["version"] for item in result["compatible_candidates"]],
            ["4.2.1"],
        )

        self.assertEqual(
            [item["version"] for item in result["incompatible_candidates"]],
            ["5.0.0"],
        )

        self.assertEqual(
            result["unknown_compatibility_candidates"],
            [],
        )

    def test_classifies_unknown_python_compatibility(self):
        from unittest.mock import Mock

        pypi_service = Mock()
        pypi_service.get_available_versions.return_value = [
            {
                "version": "4.2.1",
                "is_prerelease": False,
                "is_yanked": False,
                "requires_python": [],
            },
        ]

        python_version_service = Mock()
        python_version_service.detect_repository_version.return_value = {
            "python_version": "3.10",
            "source": "pyproject.toml",
        }

        planner = UpgradePlannerService(
            pypi_service=pypi_service,
            python_version_service=python_version_service,
        )

        repository = Mock()
        repository.owner = "psf"
        repository.name = "requests"

        dependency = Mock()
        dependency.resolved_version = "4.0.0"
        dependency.declared_version = ""
        dependency.version_specifier = ""
        dependency.dependency_file.file_type = "poetry.lock"
        dependency.dependency_file.repository = repository

        result = planner.plan_dependency_upgrade(dependency)

        self.assertEqual(
            result["compatible_candidates"],
            [],
        )

        self.assertEqual(
            result["incompatible_candidates"],
            [],
        )

        self.assertEqual(
            [item["version"] for item in result["unknown_compatibility_candidates"]],
            ["4.2.1"],
        )


    def test_returns_incompatible_python_when_all_candidates_are_incompatible(self):
        from unittest.mock import Mock

        pypi_service = Mock()
        pypi_service.get_available_versions.return_value = [
            {
                "version": "5.0.0",
                "is_prerelease": False,
                "is_yanked": False,
                "requires_python": [">=3.12"],
            },
            {
                "version": "4.5.0",
                "is_prerelease": False,
                "is_yanked": False,
                "requires_python": [">=3.11"],
            },
        ]

        python_version_service = Mock()
        python_version_service.detect_repository_version.return_value = {
            "python_version": "3.10",
            "source": "pyproject.toml",
        }

        planner = UpgradePlannerService(
            pypi_service=pypi_service,
            python_version_service=python_version_service,
        )

        repository = Mock()
        repository.owner = "psf"
        repository.name = "requests"

        dependency = Mock()
        dependency.resolved_version = "4.0.0"
        dependency.declared_version = ""
        dependency.version_specifier = ""
        dependency.dependency_file.file_type = "poetry.lock"
        dependency.dependency_file.repository = repository

        result = planner.plan_dependency_upgrade(dependency)

        self.assertEqual(result["status"], "incompatible_python")
        self.assertEqual(len(result["compatible_candidates"]), 0)
        self.assertEqual(len(result["incompatible_candidates"]), 2)

    def test_distribution_compatibility_uses_available_artifacts(self):
        release = {
            "distribution_files": [
                {
                    "filename": "package-cp311.whl",
                    "requires_python": ">=3.11",
                    "is_yanked": False,
                },
                {
                    "filename": "package-cp312.whl",
                    "requires_python": ">=3.12",
                    "is_yanked": False,
                },
            ]
        }

        result = UpgradePlannerService._evaluate_python_compatibility(
            release,
            "3.11",
        )

        self.assertTrue(result)

    def test_distribution_compatibility_returns_false_when_all_are_incompatible(self):
        release = {
            "distribution_files": [
                {
                    "filename": "package-cp312.whl",
                    "requires_python": ">=3.12",
                    "is_yanked": False,
                },
                {
                    "filename": "package-cp313.whl",
                    "requires_python": ">=3.13",
                    "is_yanked": False,
                },
            ]
        }

        result = UpgradePlannerService._evaluate_python_compatibility(
            release,
            "3.11",
        )

        self.assertFalse(result)

    def test_distribution_compatibility_ignores_yanked_artifacts(self):
        release = {
            "distribution_files": [
                {
                    "filename": "package-cp311.whl",
                    "requires_python": ">=3.11",
                    "is_yanked": True,
                },
            ]
        }

        result = UpgradePlannerService._evaluate_python_compatibility(
            release,
            "3.11",
        )

        self.assertFalse(result)
        
    
    def test_planner_finds_compatible_windows_wheel(self):
        self.pypi.get_available_versions.return_value = [
            {
                "version": "4.2.1",
                "is_prerelease": False,
                "is_yanked": False,
                "requires_python": [">=3.10"],
                "distribution_files": [
                    {
                        "filename": "django-4.2.1-cp312-cp312-win_amd64.whl",
                        "package_type": "bdist_wheel",
                        "requires_python": ">=3.10",
                        "is_yanked": False,
                    }
                ],
            }
        ]

        environment = {
            "python_version": "3.12",
            "implementation": "cpython",
            "interpreter": "cp312",
            "abi_tags": ["cp312"],
            "platform_tags": ["win_amd64"],
        }

        result = self.service.plan_dependency_upgrade(
            self.dependency,
            target_environment=environment,
        )

        candidate = result["candidates"][0]

        self.assertEqual(
            candidate["artifact_status"],
            "compatible_wheel_available",
        )
        self.assertEqual(len(candidate["compatible_wheels"]), 1)

    def test_planner_rejects_wheel_for_different_platform(self):
        self.pypi.get_available_versions.return_value = [
            {
                "version": "4.2.1",
                "is_prerelease": False,
                "is_yanked": False,
                "requires_python": [">=3.10"],
                "distribution_files": [
                    {
                        "filename": "django-4.2.1-cp312-cp312-win_amd64.whl",
                        "package_type": "bdist_wheel",
                        "requires_python": ">=3.10",
                        "is_yanked": False,
                    }
                ],
            }
        ]

        environment = {
            "python_version": "3.12",
            "implementation": "cpython",
            "interpreter": "cp312",
            "abi_tags": ["cp312"],
            "platform_tags": ["manylinux_2_17_x86_64"],
        }

        result = self.service.plan_dependency_upgrade(
            self.dependency,
            target_environment=environment,
        )

        candidate = result["candidates"][0]

        self.assertEqual(
            candidate["artifact_status"],
            "no_compatible_wheel",
        )
        self.assertEqual(len(candidate["incompatible_wheels"]), 1)

    def test_planner_identifies_source_distribution(self):
        self.pypi.get_available_versions.return_value = [
            {
                "version": "4.2.1",
                "is_prerelease": False,
                "is_yanked": False,
                "requires_python": [">=3.10"],
                "distribution_files": [
                    {
                        "filename": "django-4.2.1.tar.gz",
                        "package_type": "sdist",
                        "requires_python": ">=3.10",
                        "is_yanked": False,
                    }
                ],
            }
        ]

        environment = {
            "python_version": "3.12",
            "implementation": "cpython",
            "interpreter": "cp312",
            "abi_tags": ["cp312"],
            "platform_tags": ["win_amd64"],
        }

        result = self.service.plan_dependency_upgrade(
            self.dependency,
            target_environment=environment,
        )

        candidate = result["candidates"][0]

        self.assertEqual(
            candidate["artifact_status"],
            "source_build_required",
        )
        self.assertEqual(len(candidate["source_distributions"]), 1)

    def test_planner_does_not_select_yanked_wheel(self):
        self.pypi.get_available_versions.return_value = [
            {
                "version": "4.2.1",
                "is_prerelease": False,
                "is_yanked": False,
                "requires_python": [">=3.10"],
                "distribution_files": [
                    {
                        "filename": "django-4.2.1-cp312-cp312-win_amd64.whl",
                        "package_type": "bdist_wheel",
                        "requires_python": ">=3.10",
                        "is_yanked": True,
                    },
                    {
                        "filename": "django-4.2.1.tar.gz",
                        "package_type": "sdist",
                        "requires_python": ">=3.10",
                        "is_yanked": False,
                    },
                ],
            }
        ]

        environment = {
            "python_version": "3.12",
            "implementation": "cpython",
            "interpreter": "cp312",
            "abi_tags": ["cp312"],
            "platform_tags": ["win_amd64"],
        }

        result = self.service.plan_dependency_upgrade(
            self.dependency,
            target_environment=environment,
        )

        candidate = result["candidates"][0]

        self.assertEqual(
            candidate["artifact_status"],
            "source_build_required",
        )
        self.assertEqual(candidate["compatible_wheels"], [])
        self.assertEqual(len(candidate["source_distributions"]), 1)

    def test_planner_returns_unknown_without_artifact_metadata(self):
        self.pypi.get_available_versions.return_value = [
            {
                "version": "4.2.1",
                "is_prerelease": False,
                "is_yanked": False,
                "requires_python": [">=3.10"],
            }
        ]

        environment = {
            "python_version": "3.12",
            "implementation": "cpython",
            "interpreter": "cp312",
            "abi_tags": ["cp312"],
            "platform_tags": ["win_amd64"],
        }

        result = self.service.plan_dependency_upgrade(
            self.dependency,
            target_environment=environment,
        )

        candidate = result["candidates"][0]

        self.assertEqual(candidate["artifact_status"], "unknown")
        self.assertEqual(candidate["artifact_results"], [])


    def _plan_release_for_environment(self, release, platform_tags=None):
        self.pypi.get_available_versions.return_value = [release]

        environment = {
            "python_version": "3.12",
            "implementation": "cpython",
            "interpreter": "cp312",
            "abi_tags": ["cp312"],
            "platform_tags": platform_tags or ["win_amd64"],
        }

        result = self.service.plan_dependency_upgrade(
            self.dependency,
            target_environment=environment,
        )

        return result, result["candidates"][0]

    def test_combined_compatibility_rejects_incompatible_platform(self):
        release = {
            "version": "4.2.1",
            "is_prerelease": False,
            "is_yanked": False,
            "distribution_files": [
                {
                    "filename": "django-4.2.1-cp312-cp312-win_amd64.whl",
                    "package_type": "bdist_wheel",
                    "requires_python": ">=3.10",
                    "is_yanked": False,
                }
            ],
        }

        result, candidate = self._plan_release_for_environment(
            release,
            platform_tags=["manylinux_2_17_x86_64"],
        )

        self.assertTrue(candidate["python_compatible"])
        self.assertFalse(candidate["environment_compatible"])
        self.assertEqual(result["compatible_candidates"], [])
        self.assertEqual(len(result["incompatible_candidates"]), 1)

    def test_combined_compatibility_rejects_unsupported_python(self):
        release = {
            "version": "4.2.1",
            "is_prerelease": False,
            "is_yanked": False,
            "distribution_files": [
                {
                    "filename": "django-4.2.1-cp312-cp312-win_amd64.whl",
                    "package_type": "bdist_wheel",
                    "requires_python": ">=3.13",
                    "is_yanked": False,
                }
            ],
        }

        result, candidate = self._plan_release_for_environment(release)

        self.assertFalse(candidate["python_compatible"])
        self.assertTrue(candidate["compatible_wheels"])
        self.assertFalse(candidate["environment_compatible"])
        self.assertEqual(len(result["incompatible_candidates"]), 1)

    def test_combined_compatibility_accepts_source_build_candidate(self):
        release = {
            "version": "4.2.1",
            "is_prerelease": False,
            "is_yanked": False,
            "distribution_files": [
                {
                    "filename": "django-4.2.1.tar.gz",
                    "package_type": "sdist",
                    "requires_python": ">=3.10",
                    "is_yanked": False,
                }
            ],
        }

        result, candidate = self._plan_release_for_environment(release)

        self.assertTrue(candidate["python_compatible"])
        self.assertEqual(candidate["artifact_status"], "source_build_required")
        self.assertTrue(candidate["environment_compatible"])
        self.assertEqual(len(result["compatible_candidates"]), 1)

    def test_combined_compatibility_remains_unknown_without_artifact_metadata(self):
        release = {
            "version": "4.2.1",
            "is_prerelease": False,
            "is_yanked": False,
            "requires_python": [">=3.10"],
        }

        result, candidate = self._plan_release_for_environment(release)

        self.assertTrue(candidate["python_compatible"])
        self.assertEqual(candidate["artifact_status"], "unknown")
        self.assertIsNone(candidate["environment_compatible"])
        self.assertEqual(len(result["unknown_compatibility_candidates"]), 1)


    def test_returns_incompatible_environment_when_all_wheels_mismatch(self):
        self.pypi.get_available_versions.return_value = [
            {
                "version": "4.2.1",
                "is_prerelease": False,
                "is_yanked": False,
                "distribution_files": [
                    {
                        "filename": "django-4.2.1-cp312-cp312-win_amd64.whl",
                        "package_type": "bdist_wheel",
                        "requires_python": ">=3.10",
                        "is_yanked": False,
                    }
                ],
            }
        ]

        environment = {
            "python_version": "3.12",
            "implementation": "cpython",
            "interpreter": "cp312",
            "abi_tags": ["cp312"],
            "platform_tags": ["manylinux_2_17_x86_64"],
        }

        result = self.service.plan_dependency_upgrade(
            self.dependency,
            target_environment=environment,
        )

        self.assertEqual(result["status"], "incompatible_environment")
        self.assertEqual(len(result["incompatible_candidates"]), 1)

    def test_returns_candidates_found_when_source_build_is_available(self):
        self.pypi.get_available_versions.return_value = [
            {
                "version": "4.2.1",
                "is_prerelease": False,
                "is_yanked": False,
                "distribution_files": [
                    {
                        "filename": "django-4.2.1.tar.gz",
                        "package_type": "sdist",
                        "requires_python": ">=3.10",
                        "is_yanked": False,
                    }
                ],
            }
        ]

        environment = {
            "python_version": "3.12",
            "implementation": "cpython",
            "interpreter": "cp312",
            "abi_tags": ["cp312"],
            "platform_tags": ["win_amd64"],
        }

        result = self.service.plan_dependency_upgrade(
            self.dependency,
            target_environment=environment,
        )

        self.assertEqual(result["status"], "candidates_found")
        self.assertEqual(
            result["candidates"][0]["artifact_status"],
            "source_build_required",
        )

    def test_returns_incompatible_environment_when_no_candidate_is_usable(self):
        self.pypi.get_available_versions.return_value = [
            {
                "version": "4.2.1",
                "is_prerelease": False,
                "is_yanked": False,
                "distribution_files": [
                    {
                        "filename": "django-4.2.1-cp312-cp312-win_amd64.whl",
                        "package_type": "bdist_wheel",
                        "requires_python": ">=3.13",
                        "is_yanked": False,
                    }
                ],
            }
        ]

        environment = {
            "python_version": "3.12",
            "implementation": "cpython",
            "interpreter": "cp312",
            "abi_tags": ["cp312"],
            "platform_tags": ["win_amd64"],
        }

        result = self.service.plan_dependency_upgrade(
            self.dependency,
            target_environment=environment,
        )

        self.assertEqual(result["status"], "incompatible_python")
        self.assertEqual(len(result["incompatible_candidates"]), 1)


    def test_planner_includes_upgrade_impact_for_each_candidate(self):
        impact_service = Mock()
        impact_service.analyze_upgrade_impact.return_value = {
            "status": "conflict",
            "total_affected": 1,
            "total_review_required": 0,
            "affected_dependencies": [
                {"package": "django", "group": "runtime"}
            ],
            "review_required": [],
        }

        planner = UpgradePlannerService(
            pypi_service=self.pypi,
            impact_service=impact_service,
        )

        self.pypi.get_available_versions.return_value = [
            {
                "version": "4.2.1",
                "is_prerelease": False,
                "is_yanked": False,
            },
        ]

        dependency_records = [
            {
                "name": "django",
                "version_specifier": "<4.2.1",
                "group": "runtime",
                "is_applicable": True,
            }
        ]

        result = planner.plan_dependency_upgrade(
            self.dependency,
            dependency_records=dependency_records,
        )

        candidate = result["candidates"][0]

        self.assertEqual(
            candidate["upgrade_impact"]["status"],
            "conflict",
        )
        self.assertEqual(
            candidate["upgrade_impact"]["total_affected"],
            1,
        )

        impact_service.analyze_upgrade_impact.assert_called_once_with(
            dependency_records,
            "django",
            "4.2.1",
            target_environment=None,
        )

    def test_planner_does_not_claim_impact_when_records_are_missing(self):
        impact_service = Mock()

        planner = UpgradePlannerService(
            pypi_service=self.pypi,
            impact_service=impact_service,
        )

        self.pypi.get_available_versions.return_value = [
            {
                "version": "4.2.1",
                "is_prerelease": False,
                "is_yanked": False,
            },
        ]

        result = planner.plan_dependency_upgrade(self.dependency)

        self.assertIsNone(
            result["candidates"][0]["upgrade_impact"]
        )

        impact_service.analyze_upgrade_impact.assert_not_called()

    def test_conflicting_upgrade_requires_constraint_change(self):

        impact_service = Mock()

        impact_service.analyze_upgrade_impact.return_value = {
            "package": "django",
            "proposed_version": "4.2.11",
            "status": "conflict",
            "total_affected": 1,
            "total_review_required": 0,
            "affected_dependencies": [
                {
                    "package": "django",
                    "group": "runtime",
                    "specifier": "<4.2.11",
                    "proposed_version": "4.2.11",
                    "reason": "Version constraint conflict.",
                }
            ],
            "review_required": [],
        }

        self.service.impact_service = impact_service

        self.pypi.get_available_versions.return_value = [
            {
                "version": "4.2.11",
                "is_prerelease": False,
                "is_yanked": False,
                "requires_python": [],
                "distribution_files": [],
            }
        ]

        result = self.service.plan_dependency_upgrade(
            dependency=self.dependency,
            dependency_records=[
                {
                    "name": "django",
                    "version_specifier": ">=4.2,<5.0",
                    "group": "runtime",
                    "marker": "",
                    "is_applicable": True,
                }
            ],
        )

        candidate = result["candidates"][0]

        self.assertEqual(
            candidate["upgrade_status"],
            "constraint_change_required",
        )
        self.assertTrue(candidate["requires_manual_review"])
        self.assertIn(
            "Version constraint conflict.",
            candidate["block_reasons"],
        )
        
        approval_service = UpgradeApprovalService()

        approval = approval_service.evaluate_candidate(candidate)

        self.assertFalse(approval["eligible"])
        self.assertEqual(
            approval["status"],
            "requires_constraint_change",
        )
        self.assertEqual(
            approval["action"],
            "review_dependency_constraints",
        )
        
    def test_review_required_upgrade_is_marked_for_manual_review(self):

        impact_service = Mock()

        impact_service.analyze_upgrade_impact.return_value = {
            "package": "django",
            "proposed_version": "4.2.11",
            "status": "requires_review",
            "total_affected": 0,
            "total_review_required": 1,
            "affected_dependencies": [],
            "review_required": [
                {
                    "package": "django",
                    "group": "runtime",
                    "specifier": ">=4.2",
                    "reason": "Dependency marker could not be evaluated.",
                }
            ],
        }

        self.service.impact_service = impact_service

        self.pypi.get_available_versions.return_value = [
            {
                "version": "4.2.11",
                "is_prerelease": False,
                "is_yanked": False,
                "requires_python": [],
                "distribution_files": [],
            }
        ]

        result = self.service.plan_dependency_upgrade(
            dependency=self.dependency,
            dependency_records=[
                {
                    "name": "django",
                    "version_specifier": ">=4.2,<5.0",
                    "group": "runtime",
                    "marker": "",
                    "is_applicable": True,
                }
            ],
        )

        candidate = result["candidates"][0]

        self.assertEqual(
            candidate["upgrade_status"],
            "review_required",
        )
        self.assertTrue(candidate["requires_manual_review"])
        self.assertIn(
            "Dependency marker could not be evaluated.",
            candidate["block_reasons"],
        )
        
    def test_missing_upgrade_impact_is_marked_unverified(self):

        self.service.impact_service = None

        self.pypi.get_available_versions.return_value = [
            {
                "version": "4.2.11",
                "is_prerelease": False,
                "is_yanked": False,
                "requires_python": [],
                "distribution_files": [],
            }
        ]

        result = self.service.plan_dependency_upgrade(
            dependency=self.dependency,
        )

        candidate = result["candidates"][0]

        self.assertEqual(
            candidate["upgrade_status"],
            "unverified",
        )
        self.assertTrue(candidate["requires_manual_review"])
        self.assertIn(
            "Dependency impact analysis was not performed.",
            candidate["block_reasons"],
        )
        
    def test_planner_ready_candidate_passes_approval_service(self):

        impact_service = Mock()

        impact_service.analyze_upgrade_impact.return_value = {
            "package": "django",
            "proposed_version": "4.2.11",
            "status": "compatible",
            "total_affected": 0,
            "total_review_required": 0,
            "affected_dependencies": [],
            "review_required": [],
        }

        self.service.impact_service = impact_service

        self.pypi.get_available_versions.return_value = [
            {
                "version": "4.2.11",
                "is_prerelease": False,
                "is_yanked": False,
                "requires_python": [],
                "distribution_files": [],
            }
        ]

        result = self.service.plan_dependency_upgrade(
            dependency=self.dependency,
            dependency_records=[
                {
                    "name": "django",
                    "version_specifier": ">=4.2,<5.0",
                    "group": "runtime",
                    "marker": "",
                    "is_applicable": True,
                }
            ],
        )

        candidate = result["candidates"][0]

        approval_service = UpgradeApprovalService()

        approval = approval_service.evaluate_candidate(candidate)

        self.assertTrue(approval["eligible"])
        self.assertEqual(approval["status"], "eligible")