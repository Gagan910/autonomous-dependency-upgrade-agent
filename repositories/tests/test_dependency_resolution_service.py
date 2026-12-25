import tempfile
import json

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from django.test import SimpleTestCase

from repositories.services.dependency_resolution_service import (
    DependencyResolutionService,
)


class DependencyResolutionServiceTests(SimpleTestCase):

    def setUp(self):
        self.service = DependencyResolutionService()

    @patch(
        "repositories.services.dependency_resolution_service.DependencyResolutionService.download_verified_artifacts"
    )
    @patch(
        "repositories.services.dependency_resolution_service.DependencyResolutionService.verify_resolved_artifacts"
    )
    @patch(
        "repositories.services.dependency_resolution_service.DependencyResolutionService.parse_resolution_report"
    )
    @patch("repositories.services.dependency_resolution_service.subprocess.run")
    def test_successful_dependency_resolution(
        self,
        mock_run,
        mock_parse_report,
        mock_verify_artifacts,
        mock_download_artifacts,
    ):
        mock_run.return_value = Mock(
            returncode=0,
            stdout="Dependency resolution completed",
            stderr="",
        )

        resolved_packages = [
            {
                "package_name": "six",
                "version": "1.17.0",
                "download_url": "https://files.pythonhosted.org/packages/six.whl",
                "sha256": "a" * 64,
                "requested": True,
            },
        ]

        verified_artifacts = [
            {
                "package_name": "six",
                "version": "1.17.0",
                "filename": "six-1.17.0-py2.py3-none-any.whl",
                "url": "https://files.pythonhosted.org/packages/six.whl",
                "sha256": "a" * 64,
                "size": 11050,
                "package_type": "bdist_wheel",
                "is_yanked": False,
            },
        ]

        downloaded_artifacts = [
            {
                "package_name": "six",
                "version": "1.17.0",
                "filename": "six-1.17.0-py2.py3-none-any.whl",
                "path": "wheelhouse/six-1.17.0-py2.py3-none-any.whl",
                "sha256": "a" * 64,
                "size": 11050,
            },
        ]

        mock_parse_report.return_value = resolved_packages
        mock_verify_artifacts.return_value = verified_artifacts
        mock_download_artifacts.return_value = downloaded_artifacts

        with TemporaryDirectory() as temp_dir:
            result = self.service.resolve_dependencies(
                "six",
                "1.17.0",
                temp_dir,
            )

        self.assertTrue(result["success"])
        self.assertEqual(result["exit_code"], 0)
        self.assertEqual(result["requirement"], "six==1.17.0")
        self.assertEqual(result["resolved_packages"], resolved_packages)
        self.assertEqual(result["verified_artifacts"], verified_artifacts)
        self.assertEqual(result["downloaded_artifacts"], downloaded_artifacts)

        mock_parse_report.assert_called_once()
        mock_verify_artifacts.assert_called_once_with(resolved_packages)
        mock_download_artifacts.assert_called_once_with(
            verified_artifacts,
            Path(temp_dir).resolve(),
        )
        
    @patch("repositories.services.dependency_resolution_service.subprocess.run")
    def test_docker_command_uses_pip_dry_run_report(self, mock_run):
        mock_run.return_value = Mock(
            returncode=0,
            stdout="",
            stderr="",
        )

        with TemporaryDirectory() as temp_dir:
            self.service.resolve_dependencies(
                "django",
                "5.2",
                temp_dir,
            )

        command = mock_run.call_args.args[0]

        self.assertIn("install", command)
        self.assertIn("--dry-run", command)
        self.assertIn("--ignore-installed", command)
        self.assertIn("--only-binary=:all:", command)
        self.assertIn("--report", command)
        self.assertIn(
            "/wheelhouse/resolution-report.json",
            command,
        )

    def test_empty_package_name_is_rejected(self):
        with TemporaryDirectory() as temp_dir:
            with self.assertRaisesMessage(
                ValueError,
                "Package name must be a non-empty string.",
            ):
                self.service.resolve_dependencies(
                    " ",
                    "5.2",
                    temp_dir,
                )

    def test_non_string_package_name_is_rejected(self):
        with TemporaryDirectory() as temp_dir:
            with self.assertRaisesMessage(
                ValueError,
                "Package name must be a non-empty string.",
            ):
                self.service.resolve_dependencies(
                    None,
                    "5.2",
                    temp_dir,
                )

    def test_empty_version_is_rejected(self):
        with TemporaryDirectory() as temp_dir:
            with self.assertRaisesMessage(
                ValueError,
                "Version must be a non-empty string.",
            ):
                self.service.resolve_dependencies(
                    "django",
                    " ",
                    temp_dir,
                )

    def test_missing_wheelhouse_is_rejected(self):
        with TemporaryDirectory() as temp_dir:
            missing_path = Path(temp_dir) / "missing"

            with self.assertRaisesMessage(
                ValueError,
                "Wheelhouse directory does not exist.",
            ):
                self.service.resolve_dependencies(
                    "django",
                    "5.2",
                    missing_path,
                )

    @patch("repositories.services.dependency_resolution_service.subprocess.run")
    def test_dependency_resolution_failure(self, mock_run):
        mock_run.return_value = Mock(
            returncode=1,
            stdout="",
            stderr="No matching distribution found.",
        )

        with TemporaryDirectory() as temp_dir:
            result = self.service.resolve_dependencies(
                "django",
                "5.2",
                temp_dir,
            )

        self.assertFalse(result["success"])
        self.assertEqual(result["exit_code"], 1)
        self.assertIn(
            "No matching distribution",
            result["stderr"],
        )

    @patch("repositories.services.dependency_resolution_service.subprocess.run")
    def test_dependency_resolution_timeout(self, mock_run):
        import subprocess

        mock_run.side_effect = subprocess.TimeoutExpired(
            cmd="docker",
            timeout=300,
        )

        with TemporaryDirectory() as temp_dir:
            result = self.service.resolve_dependencies(
                "django",
                "5.2",
                temp_dir,
            )

        self.assertFalse(result["success"])
        self.assertIsNone(result["exit_code"])
        self.assertEqual(
            result["stderr"],
            "Dependency resolution timed out.",
        )

    @patch("repositories.services.dependency_resolution_service.subprocess.run")
    def test_docker_executable_not_found(self, mock_run):
        mock_run.side_effect = FileNotFoundError()

        with TemporaryDirectory() as temp_dir:
            result = self.service.resolve_dependencies(
                "django",
                "5.2",
                temp_dir,
            )

        self.assertFalse(result["success"])
        self.assertEqual(
            result["stderr"],
            "Docker executable was not found.",
        )

    @patch("repositories.services.dependency_resolution_service.subprocess.run")
    def test_docker_command_applies_security_restrictions(self, mock_run):
        mock_run.return_value = Mock(
            returncode=0,
            stdout="",
            stderr="",
        )

        with TemporaryDirectory() as temp_dir:
            self.service.resolve_dependencies(
                "django",
                "5.2",
                temp_dir,
            )

        command = mock_run.call_args.args[0]

        self.assertIn("--read-only", command)
        self.assertIn("--security-opt", command)
        self.assertIn("no-new-privileges", command)
        self.assertIn("--cap-drop", command)
        self.assertIn("ALL", command)
        self.assertIn("--tmpfs", command)
        self.assertIn(
            "/tmp:rw,noexec,nosuid,size=128m",
            command,
        )
        
    def test_invalid_package_version_is_rejected(self):
        with TemporaryDirectory() as temp_dir:
            with self.assertRaisesMessage(
                ValueError,
                "Invalid package version.",
            ):
                self.service.resolve_dependencies(
                    "django",
                    "not-a-version",
                    temp_dir,
                )

    @patch("repositories.services.dependency_resolution_service.subprocess.run")
    def test_valid_package_version_is_normalized(self, mock_run):
        mock_run.return_value = Mock(
            returncode=0,
            stdout="",
            stderr="",
        )

        with TemporaryDirectory() as temp_dir:
            result = self.service.resolve_dependencies(
                "django",
                "5.2.0",
                temp_dir,
            )

        self.assertEqual(result["requirement"], "django==5.2.0")
        
    def test_invalid_package_name_is_rejected(self):
        with TemporaryDirectory() as temp_dir:
            with self.assertRaisesMessage(
                ValueError,
                "Invalid package name.",
            ):
                self.service.resolve_dependencies(
                    "django; malicious-package",
                    "5.2",
                    temp_dir,
                )

    def test_package_name_with_spaces_is_rejected(self):
        with TemporaryDirectory() as temp_dir:
            with self.assertRaisesMessage(
                ValueError,
                "Invalid package name.",
            ):
                self.service.resolve_dependencies(
                    "django package",
                    "5.2",
                    temp_dir,
                )
                
    @patch("repositories.services.dependency_resolution_service.subprocess.run")
    def test_wheelhouse_is_mounted_as_download_destination(self, mock_run):
        mock_run.return_value = Mock(
            returncode=0,
            stdout="",
            stderr="",
        )

        with TemporaryDirectory() as temp_dir:
            wheelhouse_path = Path(temp_dir).resolve()

            self.service.resolve_dependencies(
                "django",
                "5.2",
                wheelhouse_path,
            )

        command = mock_run.call_args.args[0]

        mount_argument = next(
            argument
            for argument in command
            if isinstance(argument, str)
            and str(wheelhouse_path) in argument
        )

        self.assertIn(str(wheelhouse_path), mount_argument)
        self.assertIn("/wheelhouse", mount_argument)
        self.assertNotIn("readonly", mount_argument)
        
    @patch("repositories.services.dependency_resolution_service.subprocess.run")
    def test_docker_command_uses_pip_dry_run_report(self, mock_run):
        mock_run.return_value = Mock(
            returncode=0,
            stdout="",
            stderr="",
        )

        with TemporaryDirectory() as temp_dir:
            self.service.resolve_dependencies(
                "django",
                "5.2",
                temp_dir,
            )

        command = mock_run.call_args.args[0]

        self.assertIn("install", command)
        self.assertIn("--dry-run", command)
        self.assertIn("--ignore-installed", command)
        self.assertIn("--report", command)
        self.assertIn(
            "/wheelhouse/resolution-report.json",
            command,
        )
        
    def test_parse_resolution_report_successfully(self):
        report = {
            "install": [
                {
                    "metadata": {
                        "name": "django",
                        "version": "5.2",
                    },
                    "download_info": {
                        "url": "https://files.pythonhosted.org/packages/django.whl",
                        "archive_info": {
                            "hashes": {
                                "sha256": "a" * 64,
                            },
                        },
                    },
                    "requested": True,
                },
                {
                    "metadata": {
                        "name": "asgiref",
                        "version": "3.8.1",
                    },
                    "download_info": {
                        "url": "https://files.pythonhosted.org/packages/asgiref.whl",
                        "archive_info": {
                            "hashes": {
                                "sha256": "b" * 64,
                            },
                        },
                    },
                    "requested": False,
                },
            ],
        }

        with TemporaryDirectory() as temp_dir:
            report_path = Path(temp_dir) / "resolution-report.json"
            report_path.write_text(json.dumps(report), encoding="utf-8")

            result = self.service.parse_resolution_report(report_path)

        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]["package_name"], "django")
        self.assertEqual(result[0]["version"], "5.2")
        self.assertTrue(result[0]["requested"])
        self.assertEqual(result[1]["package_name"], "asgiref")
        self.assertFalse(result[1]["requested"])

    def test_parse_resolution_report_rejects_missing_file(self):
        with TemporaryDirectory() as temp_dir:
            report_path = Path(temp_dir) / "missing.json"

            with self.assertRaises(ValueError):
                self.service.parse_resolution_report(report_path)

    def test_parse_resolution_report_rejects_invalid_json(self):
        with TemporaryDirectory() as temp_dir:
            report_path = Path(temp_dir) / "resolution-report.json"
            report_path.write_text("{invalid json", encoding="utf-8")

            with self.assertRaises(ValueError):
                self.service.parse_resolution_report(report_path)
                
    def test_parse_resolution_report_rejects_missing_package_metadata(self):
        report = {
            "install": [
                {
                    "download_info": {
                        "url": "https://files.pythonhosted.org/packages/example.whl",
                        "archive_info": {
                            "hashes": {"sha256": "a" * 64},
                        },
                    },
                },
            ],
        }

        with TemporaryDirectory() as temp_dir:
            report_path = Path(temp_dir) / "resolution-report.json"
            report_path.write_text(json.dumps(report), encoding="utf-8")

            with self.assertRaises(ValueError):
                self.service.parse_resolution_report(report_path)

    def test_parse_resolution_report_rejects_missing_sha256(self):
        report = {
            "install": [
                {
                    "metadata": {
                        "name": "django",
                        "version": "5.2",
                    },
                    "download_info": {
                        "url": "https://files.pythonhosted.org/packages/django.whl",
                        "archive_info": {
                            "hashes": {},
                        },
                    },
                },
            ],
        }

        with TemporaryDirectory() as temp_dir:
            report_path = Path(temp_dir) / "resolution-report.json"
            report_path.write_text(json.dumps(report), encoding="utf-8")

            with self.assertRaises(ValueError):
                self.service.parse_resolution_report(report_path)
                
    @patch(
        "repositories.services.dependency_resolution_service.DependencyResolutionService.download_verified_artifacts"
    )
    @patch(
        "repositories.services.dependency_resolution_service.DependencyResolutionService.verify_resolved_artifacts"
    )
    @patch(
        "repositories.services.dependency_resolution_service.DependencyResolutionService.parse_resolution_report"
    )
    @patch("repositories.services.dependency_resolution_service.subprocess.run")
    def test_successful_resolution_returns_parsed_packages(
        self,
        mock_run,
        mock_parse_report,
        mock_verify_artifacts,
        mock_download_artifacts,
    ):
        mock_run.return_value = Mock(
            returncode=0,
            stdout="Resolution successful",
            stderr="",
        )

        expected_packages = [
            {
                "package_name": "django",
                "version": "5.2",
                "download_url": "https://files.pythonhosted.org/packages/django.whl",
                "sha256": "a" * 64,
                "requested": True,
            },
        ]

        expected_artifacts = [
            {
                "package_name": "django",
                "version": "5.2",
                "filename": "django-5.2-py3-none-any.whl",
                "url": "https://files.pythonhosted.org/packages/django.whl",
                "sha256": "a" * 64,
                "size": 1024,
                "package_type": "bdist_wheel",
                "is_yanked": False,
            },
        ]

        expected_downloads = [
            {
                "package_name": "django",
                "version": "5.2",
                "filename": "django-5.2-py3-none-any.whl",
                "path": "wheelhouse/django-5.2-py3-none-any.whl",
                "sha256": "a" * 64,
                "size": 1024,
            },
        ]

        mock_parse_report.return_value = expected_packages
        mock_verify_artifacts.return_value = expected_artifacts
        mock_download_artifacts.return_value = expected_downloads

        with TemporaryDirectory() as temp_dir:
            result = self.service.resolve_dependencies(
                "django",
                "5.2",
                temp_dir,
            )

        self.assertTrue(result["success"])
        self.assertEqual(result["resolved_packages"], expected_packages)
        self.assertEqual(result["verified_artifacts"], expected_artifacts)
        self.assertEqual(result["downloaded_artifacts"], expected_downloads)

        mock_parse_report.assert_called_once()
        mock_verify_artifacts.assert_called_once_with(expected_packages)
        mock_download_artifacts.assert_called_once_with(
            expected_artifacts,
            Path(temp_dir).resolve(),
        )
        
    @patch(
        "repositories.services.dependency_resolution_service.DependencyResolutionService.parse_resolution_report"
    )
    @patch("repositories.services.dependency_resolution_service.subprocess.run")
    def test_resolution_fails_when_report_is_invalid(
        self,
        mock_run,
        mock_parse_report,
    ):
        mock_run.return_value = Mock(
            returncode=0,
            stdout="",
            stderr="",
        )

        mock_parse_report.side_effect = ValueError(
            "Resolution report contains invalid JSON."
        )

        with TemporaryDirectory() as temp_dir:
            result = self.service.resolve_dependencies(
                "django",
                "5.2",
                temp_dir,
            )

        self.assertFalse(result["success"])
        self.assertEqual(
            result["stderr"],
            "Resolution report contains invalid JSON.",
        )
        self.assertEqual(result["resolved_packages"], [])
        
    def test_verify_resolved_artifacts_successfully(self):
        mock_pypi_service = Mock()

        mock_pypi_service.match_resolution_artifact.side_effect = [
            {
                "package_name": "django",
                "version": "5.2",
                "filename": "django-5.2-py3-none-any.whl",
                "url": "https://files.pythonhosted.org/django.whl",
                "sha256": "a" * 64,
                "size": 1024,
                "package_type": "bdist_wheel",
                "is_yanked": False,
            },
            {
                "package_name": "asgiref",
                "version": "3.8.1",
                "filename": "asgiref-3.8.1-py3-none-any.whl",
                "url": "https://files.pythonhosted.org/asgiref.whl",
                "sha256": "b" * 64,
                "size": 2048,
                "package_type": "bdist_wheel",
                "is_yanked": False,
            },
        ]

        service = DependencyResolutionService(
            pypi_service=mock_pypi_service,
        )

        resolved_packages = [
            {"package_name": "django", "version": "5.2"},
            {"package_name": "asgiref", "version": "3.8.1"},
        ]

        result = service.verify_resolved_artifacts(resolved_packages)

        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]["package_name"], "django")
        self.assertEqual(result[1]["package_name"], "asgiref")
        self.assertEqual(
            mock_pypi_service.match_resolution_artifact.call_count,
            2,
        )

    def test_verify_resolved_artifacts_stops_on_verification_failure(self):
        mock_pypi_service = Mock()

        mock_pypi_service.match_resolution_artifact.side_effect = ValueError(
            "Resolution artifact does not match official PyPI metadata."
        )

        service = DependencyResolutionService(
            pypi_service=mock_pypi_service,
        )

        resolved_packages = [
            {"package_name": "django", "version": "5.2"},
        ]

        with self.assertRaisesRegex(
            ValueError,
            "does not match official PyPI metadata",
        ):
            service.verify_resolved_artifacts(resolved_packages)
            
    @patch(
        "repositories.services.dependency_resolution_service.DependencyResolutionService.verify_resolved_artifacts"
    )
    @patch(
        "repositories.services.dependency_resolution_service.DependencyResolutionService.parse_resolution_report"
    )
    @patch("repositories.services.dependency_resolution_service.subprocess.run")
    def test_resolution_fails_when_artifact_verification_fails(
        self,
        mock_run,
        mock_parse_report,
        mock_verify_artifacts,
    ):
        mock_run.return_value = Mock(
            returncode=0,
            stdout="Resolution successful",
            stderr="",
        )

        mock_parse_report.return_value = [
            {
                "package_name": "django",
                "version": "5.2",
                "download_url": "https://files.pythonhosted.org/packages/django.whl",
                "sha256": "a" * 64,
                "requested": True,
            },
        ]

        mock_verify_artifacts.side_effect = ValueError(
            "Resolution artifact does not match official PyPI metadata."
        )

        with TemporaryDirectory() as temp_dir:
            result = self.service.resolve_dependencies(
                "django",
                "5.2",
                temp_dir,
            )

        self.assertFalse(result["success"])
        self.assertIn(
            "does not match official PyPI metadata",
            result["stderr"],
        )
        self.assertEqual(result["resolved_packages"], [])
        self.assertNotIn("verified_artifacts", result)
        
    def test_download_verified_artifacts_uses_secure_downloader(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        artifact = {
            "package_name": "requests",
            "version": "2.32.3",
            "filename": "requests-2.32.3-py3-none-any.whl",
            "url": "https://files.pythonhosted.org/packages/example.whl",
            "sha256": "a" * 64,
            "size": 1024,
            "package_type": "bdist_wheel",
            "is_yanked": False,
        }
        
        from unittest.mock import Mock

        mock_downloader = Mock()
        self.service.artifact_download_service = mock_downloader

        with TemporaryDirectory() as temp_dir:
            wheelhouse = Path(temp_dir)

            expected_path = wheelhouse / artifact["filename"]

            mock_downloader.download_wheel.return_value = {
                "success": True,
                "filename": artifact["filename"],
                "path": expected_path,
                "sha256": artifact["sha256"],
                "size": artifact["size"],
            }

            result = self.service.download_verified_artifacts(
                [artifact],
                wheelhouse,
            )

        mock_downloader.download_wheel.assert_called_once_with(
            artifact,
            wheelhouse.resolve(),
        )

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["package_name"], "requests")
        self.assertEqual(result[0]["version"], "2.32.3")
        self.assertEqual(result[0]["filename"], artifact["filename"])
        self.assertEqual(result[0]["path"], str(expected_path))
        self.assertEqual(result[0]["sha256"], artifact["sha256"])
        self.assertEqual(result[0]["size"], artifact["size"])

    def test_download_verified_artifacts_rejects_invalid_wheelhouse(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        
        from unittest.mock import Mock

        mock_downloader = Mock()
        self.service.artifact_download_service = mock_downloader

        with TemporaryDirectory() as temp_dir:
            invalid_path = Path(temp_dir) / "missing"

            with self.assertRaises(ValueError):
                self.service.download_verified_artifacts(
                    [],
                    invalid_path,
                )

        mock_downloader.download_wheel.assert_not_called()
        
    @patch(
        "repositories.services.dependency_resolution_service.DependencyResolutionService.download_verified_artifacts"
    )
    @patch(
        "repositories.services.dependency_resolution_service.DependencyResolutionService.verify_resolved_artifacts"
    )
    @patch(
        "repositories.services.dependency_resolution_service.DependencyResolutionService.parse_resolution_report"
    )
    @patch("repositories.services.dependency_resolution_service.subprocess.run")
    def test_resolution_fails_when_artifact_download_fails(
        self,
        mock_run,
        mock_parse_report,
        mock_verify_artifacts,
        mock_download_artifacts,
    ):
        mock_run.return_value = Mock(
            returncode=0,
            stdout="Resolution successful",
            stderr="",
        )

        mock_parse_report.return_value = [
            {
                "package_name": "django",
                "version": "5.2",
                "download_url": "https://files.pythonhosted.org/packages/django.whl",
                "sha256": "a" * 64,
                "requested": True,
            },
        ]

        mock_verify_artifacts.return_value = [
            {
                "package_name": "django",
                "version": "5.2",
                "filename": "django-5.2-py3-none-any.whl",
                "url": "https://files.pythonhosted.org/packages/django.whl",
                "sha256": "a" * 64,
                "size": 1024,
                "package_type": "bdist_wheel",
                "is_yanked": False,
            },
        ]

        mock_download_artifacts.side_effect = ValueError(
            "Downloaded artifact failed SHA-256 verification."
        )

        with TemporaryDirectory() as temp_dir:
            result = self.service.resolve_dependencies(
                "django",
                "5.2",
                temp_dir,
            )

        self.assertFalse(result["success"])
        self.assertIn(
            "SHA-256 verification",
            result["stderr"],
        )
        self.assertEqual(result["resolved_packages"], [])
        
        
    def test_default_runtime_image_is_preserved(self):
        self.assertEqual(
            self.service.get_runtime_image(None),
            None,
        )

    def test_runtime_image_is_selected(self):
        self.assertEqual(
            self.service.get_runtime_image("3.11"),
            "python:3.11-slim",
        )

    def test_patch_runtime_image_is_selected(self):
        self.assertEqual(
            self.service.get_runtime_image("3.11.8"),
            "python:3.11.8-slim",
        )

    def test_invalid_runtime_version_is_rejected(self):
        with self.assertRaisesMessage(
            ValueError,
            "Invalid Python runtime version.",
        ):
            self.service.get_runtime_image("latest")

    def test_non_string_runtime_version_is_rejected(self):
        with self.assertRaisesMessage(
            ValueError,
            "Python version must be a valid version string.",
        ):
            self.service.get_runtime_image(3.11)
            
    @patch("repositories.services.dependency_resolution_service.subprocess.run")
    def test_docker_command_uses_selected_python_runtime(self, mock_run):
        mock_run.return_value = Mock(
            returncode=1,
            stdout="",
            stderr="Test completed",
        )

        with TemporaryDirectory() as temp_dir:
            self.service.resolve_dependencies(
                "django",
                "5.2",
                temp_dir,
                python_version="3.11",
            )

        command = mock_run.call_args.args[0]

        self.assertIn("python:3.11-slim", command)
        self.assertNotIn("python:3.12-slim", command)
        

    def test_requirements_file_missing_is_rejected(self):
        with TemporaryDirectory() as temp_dir:
            missing_file = Path(temp_dir) / "requirements.txt"

            with self.assertRaisesMessage(
                ValueError,
                "Requirements file does not exist.",
            ):
                self.service.resolve_requirements_file(
                    missing_file,
                    temp_dir,
                )

    def test_requirements_file_missing_wheelhouse_is_rejected(self):
        with TemporaryDirectory() as temp_dir:
            requirements_file = Path(temp_dir) / "requirements.txt"
            requirements_file.write_text(
                "requests==2.32.5\n",
                encoding="utf-8",
            )

            missing_wheelhouse = Path(temp_dir) / "missing"

            with self.assertRaisesMessage(
                ValueError,
                "Wheelhouse directory does not exist.",
            ):
                self.service.resolve_requirements_file(
                    requirements_file,
                    missing_wheelhouse,
                )

    @patch(
        "repositories.services.dependency_resolution_service.DependencyResolutionService.download_verified_artifacts"
    )
    @patch(
        "repositories.services.dependency_resolution_service.DependencyResolutionService.verify_resolved_artifacts"
    )
    @patch(
        "repositories.services.dependency_resolution_service.DependencyResolutionService.parse_resolution_report"
    )
    @patch(
        "repositories.services.dependency_resolution_service.subprocess.run"
    )
    def test_successful_requirements_file_resolution(
        self,
        mock_run,
        mock_parse_report,
        mock_verify_artifacts,
        mock_download_artifacts,
    ):
        mock_run.return_value = Mock(
            returncode=0,
            stdout="Resolution completed",
            stderr="",
        )

        resolved_packages = [
            {
                "package_name": "requests",
                "version": "2.32.5",
                "download_url": "https://files.pythonhosted.org/packages/requests.whl",
                "sha256": "a" * 64,
                "requested": True,
            },
        ]

        verified_artifacts = [{"package_name": "requests"}]
        downloaded_artifacts = [{"package_name": "requests"}]

        mock_parse_report.return_value = resolved_packages
        mock_verify_artifacts.return_value = verified_artifacts
        mock_download_artifacts.return_value = downloaded_artifacts

        with TemporaryDirectory() as temp_dir:
            requirements_file = Path(temp_dir) / "requirements.txt"
            requirements_file.write_text(
                "requests==2.32.5\n",
                encoding="utf-8",
            )

            wheelhouse = Path(temp_dir) / "wheelhouse"
            wheelhouse.mkdir()

            result = self.service.resolve_requirements_file(
                requirements_file,
                wheelhouse,
            )

        self.assertTrue(result["success"])
        self.assertEqual(
            result["resolved_packages"],
            resolved_packages,
        )
        self.assertEqual(
            result["verified_artifacts"],
            verified_artifacts,
        )
        self.assertEqual(
            result["downloaded_artifacts"],
            downloaded_artifacts,
        )

        mock_parse_report.assert_called_once()
        mock_verify_artifacts.assert_called_once_with(
            resolved_packages
        )
        mock_download_artifacts.assert_called_once_with(
            verified_artifacts,
            wheelhouse.resolve(),
        )

    @patch(
        "repositories.services.dependency_resolution_service.subprocess.run"
    )
    def test_requirements_file_resolution_failure(self, mock_run):
        mock_run.return_value = Mock(
            returncode=1,
            stdout="",
            stderr="No matching distribution found.",
        )

        with TemporaryDirectory() as temp_dir:
            requirements_file = Path(temp_dir) / "requirements.txt"
            requirements_file.write_text(
                "requests==2.32.5\n",
                encoding="utf-8",
            )

            wheelhouse = Path(temp_dir) / "wheelhouse"
            wheelhouse.mkdir()

            result = self.service.resolve_requirements_file(
                requirements_file,
                wheelhouse,
            )

        self.assertFalse(result["success"])
        self.assertEqual(result["exit_code"], 1)
        self.assertIn(
            "No matching distribution",
            result["stderr"],
        )

    @patch(
        "repositories.services.dependency_resolution_service.subprocess.run"
    )
    def test_requirements_file_resolution_timeout(self, mock_run):
        import subprocess

        mock_run.side_effect = subprocess.TimeoutExpired(
            cmd="docker",
            timeout=300,
        )

        with TemporaryDirectory() as temp_dir:
            requirements_file = Path(temp_dir) / "requirements.txt"
            requirements_file.write_text(
                "requests==2.32.5\n",
                encoding="utf-8",
            )

            wheelhouse = Path(temp_dir) / "wheelhouse"
            wheelhouse.mkdir()

            result = self.service.resolve_requirements_file(
                requirements_file,
                wheelhouse,
            )

        self.assertFalse(result["success"])
        self.assertIsNone(result["exit_code"])
        self.assertEqual(
            result["stderr"],
            "Requirements resolution timed out.",
        )

    @patch(
        "repositories.services.dependency_resolution_service.subprocess.run"
    )
    def test_requirements_file_resolution_docker_not_found(
        self,
        mock_run,
    ):
        mock_run.side_effect = FileNotFoundError()

        with TemporaryDirectory() as temp_dir:
            requirements_file = Path(temp_dir) / "requirements.txt"
            requirements_file.write_text(
                "requests==2.32.5\n",
                encoding="utf-8",
            )

            wheelhouse = Path(temp_dir) / "wheelhouse"
            wheelhouse.mkdir()

            result = self.service.resolve_requirements_file(
                requirements_file,
                wheelhouse,
            )

        self.assertFalse(result["success"])
        self.assertEqual(
            result["stderr"],
            "Docker executable was not found.",
        )


    def test_requirements_validator_accepts_valid_requirements(self):
        with TemporaryDirectory() as temp_dir:
            requirements_file = Path(temp_dir) / "requirements.txt"

            requirements_file.write_text(
                "requests>=2.32,<3.0\n"
                "django[async]==5.2\n"
                "six==1.17.0; python_version >= '3.10'\n"
                "# This is a comment\n",
                encoding="utf-8",
            )

            result = self.service.validate_requirements_file(
                requirements_file
            )

        self.assertTrue(result)

    def test_requirements_validator_rejects_empty_file(self):
        with TemporaryDirectory() as temp_dir:
            requirements_file = Path(temp_dir) / "requirements.txt"
            requirements_file.write_text("", encoding="utf-8")

            with self.assertRaisesMessage(
                ValueError,
                "Requirements file is empty.",
            ):
                self.service.validate_requirements_file(
                    requirements_file
                )

    def test_requirements_validator_rejects_pip_directives(self):
        unsafe_lines = [
            "--index-url https://example.com/simple",
            "--extra-index-url https://example.com/simple",
            "--trusted-host example.com",
            "-r other-requirements.txt",
            "-c constraints.txt",
            "-e .",
        ]

        for line in unsafe_lines:
            with self.subTest(line=line):
                with TemporaryDirectory() as temp_dir:
                    requirements_file = (
                        Path(temp_dir) / "requirements.txt"
                    )
                    requirements_file.write_text(
                        line + "\n",
                        encoding="utf-8",
                    )

                    with self.assertRaisesRegex(
                        ValueError,
                        "Unsupported requirements directive",
                    ):
                        self.service.validate_requirements_file(
                            requirements_file
                        )

    def test_requirements_validator_rejects_direct_urls(self):
        unsafe_lines = [
            "package @ https://example.com/package.whl",
            "git+https://github.com/example/package.git",
        ]

        for line in unsafe_lines:
            with self.subTest(line=line):
                with TemporaryDirectory() as temp_dir:
                    requirements_file = (
                        Path(temp_dir) / "requirements.txt"
                    )
                    requirements_file.write_text(
                        line + "\n",
                        encoding="utf-8",
                    )

                    with self.assertRaises(ValueError):
                        self.service.validate_requirements_file(
                            requirements_file
                        )

    def test_requirements_validator_rejects_local_paths(self):
        unsafe_lines = [
            "./local-package",
            "/tmp/local-package",
            "../another-package",
        ]

        for line in unsafe_lines:
            with self.subTest(line=line):
                with TemporaryDirectory() as temp_dir:
                    requirements_file = (
                        Path(temp_dir) / "requirements.txt"
                    )
                    requirements_file.write_text(
                        line + "\n",
                        encoding="utf-8",
                    )

                    with self.assertRaises(ValueError):
                        self.service.validate_requirements_file(
                            requirements_file
                        )

    @patch(
        "repositories.services.dependency_resolution_service.subprocess.run"
    )
    def test_unsafe_requirements_never_start_docker(self, mock_run):
        with TemporaryDirectory() as temp_dir:
            requirements_file = Path(temp_dir) / "requirements.txt"
            requirements_file.write_text(
                "--index-url https://example.com/simple\n",
                encoding="utf-8",
            )

            wheelhouse = Path(temp_dir) / "wheelhouse"
            wheelhouse.mkdir()

            with self.assertRaises(ValueError):
                self.service.resolve_requirements_file(
                    requirements_file,
                    wheelhouse,
                )

        mock_run.assert_not_called()

    def test_requirements_validator_rejects_invalid_environment_marker(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            requirements_path = Path(temp_dir) / "requirements.txt"
            requirements_path.write_text(
                "requests>=2.32; invalid marker syntax",
                encoding="utf-8",
            )

            with self.assertRaises(ValueError):
                self.service.validate_requirements_file(
                    requirements_path
                )