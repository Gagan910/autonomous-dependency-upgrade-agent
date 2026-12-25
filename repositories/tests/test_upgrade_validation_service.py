import os
import shutil

import tempfile
from pathlib import Path

from unittest.mock import Mock, patch

from django.test import SimpleTestCase

from tempfile import TemporaryDirectory

from repositories.services.upgrade_validation_service import (
    UpgradeValidationService,
)


class UpgradeValidationServiceTests(SimpleTestCase):

    def setUp(self):
        self.mock_artifact_downloader = Mock()
        self.mock_dependency_artifact_service = Mock()
        self.mock_dependency_resolution_service = Mock()

        self.service = UpgradeValidationService(
            artifact_download_service=self.mock_artifact_downloader,
            dependency_artifact_service=self.mock_dependency_artifact_service,
            dependency_resolution_service=(
                self.mock_dependency_resolution_service
            ),
        )

    def test_download_validation_artifact_uses_workspace_wheelhouse(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            service = UpgradeValidationService(
                workspace_root=temp_dir,
                artifact_download_service=self.mock_artifact_downloader,
            )

            workspace = service.create_workspace()

            artifact = {
                "filename": "example-1.0.0-py3-none-any.whl",
            }

            expected_result = {
                "success": True,
                "filename": artifact["filename"],
            }

            self.mock_artifact_downloader.download_wheel.return_value = (
                expected_result
            )

            result = service.download_validation_artifact(
                artifact,
                workspace["workspace_path"],
            )

            self.assertEqual(result, expected_result)

            self.mock_artifact_downloader.download_wheel.assert_called_once()

            actual_call = (
                self.mock_artifact_downloader.download_wheel.call_args
            )

            self.assertEqual(actual_call.args[0], artifact)

            self.assertTrue(
                actual_call.args[1].samefile(
                    workspace["wheelhouse_path"]
                )
            )
            
    def test_download_dependency_artifact_uses_workspace_wheelhouse(self):
        workspace = self.service.create_workspace()

        expected_result = {
            "success": True,
            "filename": "django-5.2-py3-none-any.whl",
        }

        self.mock_dependency_artifact_service.download_dependency_wheel.return_value = (
            expected_result
        )

        target_environment = {
            "python_version": "3.12",
            "implementation": "cpython",
            "interpreter": "cp312",
            "abi_tags": ["cp312"],
            "platform_tags": ["win_amd64"],
        }

        result = self.service.download_dependency_artifact(
            "django",
            "5.2",
            target_environment,
            workspace["workspace_path"],
        )

        self.assertEqual(result, expected_result)

        self.mock_dependency_artifact_service.download_dependency_wheel.assert_called_once_with(
            "django",
            "5.2",
            target_environment,
            workspace["wheelhouse_path"].resolve(),
        )

        self.service.cleanup_workspace(workspace["workspace_path"])

    def test_build_install_command_uses_local_wheelhouse(self):
        command = self.service.build_install_command(["django"])

        self.assertEqual(
            command,
            [
                "python",
                "-m",
                "pip",
                "install",
                "--no-index",
                "--find-links=/wheelhouse",
                "--target=/tmp/dependency-agent-packages",
                "django",
            ],
        )

    def test_build_install_command_rejects_empty_package_name(self):
        with self.assertRaisesRegex(
            ValueError,
            "Package name must be a non-empty string",
        ):
            self.service.build_install_command(" ")

    def test_build_install_command_rejects_non_string_package_name(self):
        with self.assertRaisesRegex(
            ValueError,
            "Package name must be a non-empty string",
        ):
            self.service.build_install_command(None)

    def test_build_dependency_check_command(self):
        command = self.service.build_dependency_check_command()

        self.assertEqual(
            command,
            [
                "python",
                "-m",
                "pip",
                "check",
            ],
        )

    @patch.object(UpgradeValidationService, "run_container_command")
    def test_validate_package_installation_success(
        self,
        mock_run,
    ):
        mock_run.side_effect = [
            {
                "success": True,
                "exit_code": 0,
                "stdout": "Successfully installed django",
                "stderr": "",
            },
            {
                "success": True,
                "exit_code": 0,
                "stdout": "No broken requirements found.",
                "stderr": "",
            },
        ]

        with tempfile.TemporaryDirectory() as temp_dir:
            service = UpgradeValidationService(
                workspace_root=temp_dir,
            )

            workspace = service.create_workspace()

            result = service.validate_package_installation(
                "django",
                workspace["workspace_path"],
            )

        self.assertTrue(result["success"])
        self.assertEqual(result["stage"], "completed")
        self.assertTrue(result["installation"]["success"])
        self.assertTrue(result["dependency_check"]["success"])
        self.assertEqual(mock_run.call_count, 2)

    @patch.object(UpgradeValidationService, "run_container_command")
    def test_validate_package_installation_stops_after_install_failure(
        self,
        mock_run,
    ):
        mock_run.return_value = {
            "success": False,
            "exit_code": 1,
            "stdout": "",
            "stderr": "No matching distribution found.",
        }

        with tempfile.TemporaryDirectory() as temp_dir:
            service = UpgradeValidationService(
                workspace_root=temp_dir,
            )

            workspace = service.create_workspace()

            result = service.validate_package_installation(
                "django",
                workspace["workspace_path"],
            )

        self.assertFalse(result["success"])
        self.assertEqual(result["stage"], "installation")
        self.assertIsNone(result["dependency_check"])
        mock_run.assert_called_once()

    @patch.object(UpgradeValidationService, "run_container_command")
    def test_validate_package_installation_reports_dependency_conflict(
        self,
        mock_run,
    ):
        mock_run.side_effect = [
            {
                "success": True,
                "exit_code": 0,
                "stdout": "Successfully installed django",
                "stderr": "",
            },
            {
                "success": False,
                "exit_code": 1,
                "stdout": "",
                "stderr": "django requires asgiref, which is not installed.",
            },
        ]

        with tempfile.TemporaryDirectory() as temp_dir:
            service = UpgradeValidationService(
                workspace_root=temp_dir,
            )

            workspace = service.create_workspace()

            result = service.validate_package_installation(
                "django",
                workspace["workspace_path"],
            )

        self.assertFalse(result["success"])
        self.assertEqual(result["stage"], "dependency_check")
        self.assertTrue(result["installation"]["success"])
        self.assertFalse(result["dependency_check"]["success"])
        self.assertEqual(mock_run.call_count, 2)

    def test_download_validation_artifact_rejects_external_workspace(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            service = UpgradeValidationService(
                workspace_root=temp_dir,
                artifact_download_service=self.mock_artifact_downloader,
            )

            outside_workspace = Path(temp_dir) / "outside"
            outside_workspace.mkdir()

            with self.assertRaisesRegex(
                ValueError,
                "Workspace must be inside the configured workspace root",
            ):
                service.download_validation_artifact(
                    {"filename": "example.whl"},
                    outside_workspace,
                )

            self.mock_artifact_downloader.download_wheel.assert_not_called()

    def test_download_validation_artifact_rejects_missing_workspace(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            service = UpgradeValidationService(
                workspace_root=temp_dir,
                artifact_download_service=self.mock_artifact_downloader,
            )

            missing_workspace = (
                service.workspace_root / "missing"
            )

            with self.assertRaisesRegex(
                ValueError,
                "Workspace does not exist",
            ):
                service.download_validation_artifact(
                    {"filename": "example.whl"},
                    missing_workspace,
                )

            self.mock_artifact_downloader.download_wheel.assert_not_called()

    def test_download_validation_artifact_rejects_missing_wheelhouse(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            service = UpgradeValidationService(
                workspace_root=temp_dir,
                artifact_download_service=self.mock_artifact_downloader,
            )

            workspace = service.create_workspace()

            wheelhouse_path = workspace["wheelhouse_path"]
            shutil.rmtree(wheelhouse_path)

            with self.assertRaisesRegex(
                ValueError,
                "Wheelhouse directory does not exist",
            ):
                service.download_validation_artifact(
                    {"filename": "example.whl"},
                    workspace["workspace_path"],
                )

            self.mock_artifact_downloader.download_wheel.assert_not_called()

    @patch("repositories.services.upgrade_validation_service.subprocess.run")
    def test_container_mounts_source_read_only_without_network(
        self,
        mock_run,
    ):
        mock_run.return_value = Mock(
            returncode=0,
            stdout="Tests passed",
            stderr="",
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            service = UpgradeValidationService(
                workspace_root=temp_dir
            )

            workspace = service.create_workspace()

            source_path = (
                workspace["workspace_path"] / "source"
            )
            source_path.mkdir()

            service.run_container_command(
                ["python", "-m", "pytest"],
                workspace_path=workspace["workspace_path"],
            )

            docker_command = mock_run.call_args.args[0]

            self.assertIn("--network", docker_command)

            network_index = docker_command.index("--network")

            self.assertEqual(
                docker_command[network_index + 1],
                "none",
            )

            mount_arguments = [
                docker_command[index + 1]
                for index, argument in enumerate(docker_command)
                if argument == "--mount"
            ]

            self.assertTrue(
                any(
                    "target=/workspace,readonly" in mount
                    for mount in mount_arguments
                )
            )

            self.assertTrue(
                any(
                    "target=/wheelhouse,readonly" in mount
                    for mount in mount_arguments
                )
            )

            workdir_index = docker_command.index("--workdir")

            self.assertEqual(
                docker_command[workdir_index + 1],
                "/workspace",
            )

    @patch("repositories.services.upgrade_validation_service.subprocess.run")
    def test_container_mounts_wheelhouse_read_only(
        self,
        mock_run,
    ):
        mock_run.return_value = Mock(
            returncode=0,
            stdout="Installation ready",
            stderr="",
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            service = UpgradeValidationService(
                workspace_root=temp_dir
            )

            workspace = service.create_workspace()

            source_path = (
                workspace["workspace_path"] / "source"
            )
            source_path.mkdir()

            service.run_container_command(
                ["python", "--version"],
                workspace_path=workspace["workspace_path"],
            )

            docker_command = mock_run.call_args.args[0]

            mount_arguments = [
                docker_command[index + 1]
                for index, argument in enumerate(docker_command)
                if argument == "--mount"
            ]

            wheelhouse_mount = next(
                (
                    mount
                    for mount in mount_arguments
                    if "target=/wheelhouse" in mount
                ),
                None,
            )

            self.assertIsNotNone(wheelhouse_mount)
            self.assertIn("readonly", wheelhouse_mount)

    @patch("repositories.services.upgrade_validation_service.subprocess.run")
    def test_container_network_can_be_enabled_explicitly(
        self,
        mock_run,
    ):
        mock_run.return_value = Mock(
            returncode=0,
            stdout="Network enabled",
            stderr="",
        )

        result = self.service.run_container_command(
            ["python", "--version"],
            network_enabled=True,
        )

        self.assertTrue(result["success"])

        docker_command = mock_run.call_args.args[0]

        self.assertIn("--network", docker_command)

        network_index = docker_command.index("--network")

        self.assertEqual(
            docker_command[network_index + 1],
            "bridge",
        )

    @patch("repositories.services.upgrade_validation_service.subprocess.run")
    def test_successful_container_execution(self, mock_run):

        mock_run.return_value = Mock(
            returncode=0,
            stdout="Python 3.12.14",
            stderr="",
        )

        result = self.service.run_container_command(
            ["python", "--version"]
        )

        self.assertTrue(result["success"])
        self.assertEqual(result["exit_code"], 0)
        self.assertEqual(result["stdout"], "Python 3.12.14")

    @patch("repositories.services.upgrade_validation_service.subprocess.run")
    def test_failed_container_execution(self, mock_run):

        mock_run.return_value = Mock(
            returncode=1,
            stdout="",
            stderr="Execution failed.",
        )

        result = self.service.run_container_command(
            ["python", "-c", "raise SystemExit(1)"]
        )

        self.assertFalse(result["success"])
        self.assertEqual(result["exit_code"], 1)

    @patch("repositories.services.upgrade_validation_service.subprocess.run")
    def test_container_execution_timeout(self, mock_run):

        from subprocess import TimeoutExpired

        mock_run.side_effect = TimeoutExpired(
            cmd="docker",
            timeout=300,
        )

        result = self.service.run_container_command(
            ["python", "--version"]
        )

        self.assertFalse(result["success"])
        self.assertIsNone(result["exit_code"])
        self.assertEqual(result["stderr"], "Validation timed out.")

    @patch("repositories.services.upgrade_validation_service.subprocess.run")
    def test_docker_executable_not_found(self, mock_run):

        mock_run.side_effect = FileNotFoundError()

        result = self.service.run_container_command(
            ["python", "--version"]
        )

        self.assertFalse(result["success"])
        self.assertIsNone(result["exit_code"])
        self.assertEqual(
            result["stderr"],
            "Docker executable was not found.",
        )

    def test_empty_command_is_rejected(self):

        with self.assertRaises(ValueError):
            self.service.run_container_command([])

    def test_non_list_command_is_rejected(self):

        with self.assertRaises(ValueError):
            self.service.run_container_command("python --version")

    def test_real_docker_python_execution(self):

        result = self.service.run_container_command(
            ["python", "--version"]
        )

        self.assertTrue(
            result["success"],
            msg=result["stderr"],
        )

        self.assertIn(
            "Python 3.12",
            result["stdout"],
        )
        
    def test_create_workspace_returns_unique_directory(self):

        with tempfile.TemporaryDirectory() as temp_dir:

            service = UpgradeValidationService(
                workspace_root=temp_dir
            )

            first = service.create_workspace()
            second = service.create_workspace()

            self.assertNotEqual(
                first["workspace_id"],
                second["workspace_id"],
            )

            self.assertTrue(
                first["workspace_path"].is_dir()
            )

            self.assertTrue(
                second["workspace_path"].is_dir()
            )
            
            self.assertTrue(
                first["wheelhouse_path"].is_dir()
            )

            self.assertTrue(
                second["wheelhouse_path"].is_dir()
            )

    def test_workspace_is_created_inside_configured_root(self):

        with tempfile.TemporaryDirectory() as temp_dir:

            service = UpgradeValidationService(
                workspace_root=temp_dir
            )

            workspace = service.create_workspace()

            self.assertEqual(
                workspace["workspace_path"].parent,
                Path(temp_dir) / "dependency-agent-validation",
            )
            
    def test_cleanup_workspace_removes_workspace(self):

        with tempfile.TemporaryDirectory() as temp_dir:

            service = UpgradeValidationService(
                workspace_root=temp_dir
            )

            workspace = service.create_workspace()

            result = service.cleanup_workspace(
                workspace["workspace_path"]
            )

            self.assertTrue(result)
            self.assertFalse(
                workspace["workspace_path"].exists()
            )

    def test_cleanup_nonexistent_workspace_returns_false(self):

        with tempfile.TemporaryDirectory() as temp_dir:

            service = UpgradeValidationService(
                workspace_root=temp_dir
            )

            workspace = service.create_workspace()

            service.cleanup_workspace(
                workspace["workspace_path"]
            )

            result = service.cleanup_workspace(
                workspace["workspace_path"]
            )

            self.assertFalse(result)

    def test_cleanup_rejects_path_outside_workspace_root(self):

        with tempfile.TemporaryDirectory() as temp_dir:

            service = UpgradeValidationService(
                workspace_root=temp_dir
            )

            outside_path = Path(temp_dir) / "outside"

            outside_path.mkdir()

            with self.assertRaises(ValueError):
                service.cleanup_workspace(outside_path)

            self.assertTrue(outside_path.exists())
            
            
    
    def test_copy_repository_source_copies_files(self):

        with tempfile.TemporaryDirectory() as temp_dir:

            root = Path(temp_dir)
            source = root / "repository"
            workspace_root = root / "workspaces"

            source.mkdir()
            workspace_root.mkdir()

            (source / "requirements.txt").write_text(
                "django==5.2\n",
                encoding="utf-8",
            )

            (source / "README.md").write_text(
                "# Test project",
                encoding="utf-8",
            )

            service = UpgradeValidationService(
                workspace_root=workspace_root
            )

            workspace = service.create_workspace()

            destination = service.copy_repository_source(
                source,
                workspace["workspace_path"],
            )

            self.assertTrue(
                (destination / "requirements.txt").is_file()
            )

            self.assertTrue(
                (destination / "README.md").is_file()
            )

    def test_copy_repository_source_excludes_unnecessary_directories(self):

        with tempfile.TemporaryDirectory() as temp_dir:

            root = Path(temp_dir)
            source = root / "repository"
            workspace_root = root / "workspaces"

            source.mkdir()
            workspace_root.mkdir()

            for directory in [
                ".git",
                ".venv",
                "__pycache__",
                "node_modules",
            ]:
                (source / directory).mkdir()

            (source / "main.py").write_text(
                "print('hello')",
                encoding="utf-8",
            )

            service = UpgradeValidationService(
                workspace_root=workspace_root
            )

            workspace = service.create_workspace()

            destination = service.copy_repository_source(
                source,
                workspace["workspace_path"],
            )

            self.assertTrue((destination / "main.py").exists())

            for directory in [
                ".git",
                ".venv",
                "__pycache__",
                "node_modules",
            ]:
                self.assertFalse(
                    (destination / directory).exists()
                )

    def test_copy_repository_source_rejects_missing_source(self):

        with tempfile.TemporaryDirectory() as temp_dir:

            root = Path(temp_dir)
            workspace_root = root / "workspaces"
            workspace_root.mkdir()

            service = UpgradeValidationService(
                workspace_root=workspace_root
            )

            workspace = service.create_workspace()

            with self.assertRaises(ValueError):
                service.copy_repository_source(
                    root / "missing",
                    workspace["workspace_path"],
                )

    def test_copy_repository_source_rejects_duplicate_copy(self):

        with tempfile.TemporaryDirectory() as temp_dir:

            root = Path(temp_dir)
            source = root / "repository"
            workspace_root = root / "workspaces"

            source.mkdir()
            workspace_root.mkdir()

            (source / "main.py").write_text(
                "print('hello')",
                encoding="utf-8",
            )

            service = UpgradeValidationService(
                workspace_root=workspace_root
            )

            workspace = service.create_workspace()

            service.copy_repository_source(
                source,
                workspace["workspace_path"],
            )

            with self.assertRaises(ValueError):
                service.copy_repository_source(
                    source,
                    workspace["workspace_path"],
                )

    def test_copy_repository_source_rejects_nested_symbolic_links(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            service = UpgradeValidationService(workspace_root=temp_dir)

            source = Path(temp_dir) / "source"
            nested = source / "nested"
            nested.mkdir(parents=True)

            link_path = nested / "external.txt"
            link_path.write_text("Test file content", encoding="utf-8")

            workspace = service.create_workspace()

            with patch.object(
                Path,
                "is_symlink",
                autospec=True,
                side_effect=lambda path: path.name == "external.txt",
            ):
                with self.assertRaisesRegex(
                   ValueError,
                    "Symbolic links are not allowed",
             ):
                    service.copy_repository_source(
                        source,
                        workspace["workspace_path"],
                    )

            destination = Path(workspace["workspace_path"]) / "source"
            self.assertFalse(destination.exists())
            
    def test_copy_repository_source_rejects_top_level_symbolic_links(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            service = UpgradeValidationService(workspace_root=temp_dir)

            source = Path(temp_dir) / "source"
            source.mkdir()

            link_path = source / "external.txt"
            link_path.write_text("Test file content", encoding="utf-8")

            workspace = service.create_workspace()

            with patch.object(
                Path,
                "is_symlink",
                autospec=True,
                side_effect=lambda path: path.name == "external.txt",
            ):
                with self.assertRaisesRegex(
                    ValueError,
                    "Symbolic links are not allowed",
                ):
                    service.copy_repository_source(
                        source,
                        workspace["workspace_path"],
                    )

            destination = Path(workspace["workspace_path"]) / "source"
            self.assertFalse(destination.exists())
            
    def test_copy_repository_source_preserves_original_files(self):

        with tempfile.TemporaryDirectory() as temp_dir:

            root = Path(temp_dir)
            source = root / "repository"
            workspace_root = root / "workspaces"

            source.mkdir()
            workspace_root.mkdir()

            original_content = "django==5.2\n"

            original_file = source / "requirements.txt"

            original_file.write_text(
                original_content,
                encoding="utf-8",
            )

            service = UpgradeValidationService(
                workspace_root=workspace_root
            )

            workspace = service.create_workspace()

            destination = service.copy_repository_source(
                source,
                workspace["workspace_path"],
            )

            copied_file = destination / "requirements.txt"

            self.assertEqual(
                copied_file.read_text(encoding="utf-8"),
                original_content,
            )

            self.assertEqual(
                original_file.read_text(encoding="utf-8"),
                original_content,
            )

            self.assertTrue(original_file.exists())
            
    def test_download_dependency_artifact_rejects_external_workspace(self):
        with TemporaryDirectory() as external_dir:
            with self.assertRaisesMessage(
                ValueError,
                "Workspace is outside the configured workspace root.",
            ):
                self.service.download_dependency_artifact(
                    "django",
                    "5.2",
                    {
                        "python_version": "3.12",
                        "implementation": "cpython",
                        "interpreter": "cp312",
                        "abi_tags": ["cp312"],
                        "platform_tags": ["win_amd64"],
                    },
                    external_dir,
                )

        self.mock_dependency_artifact_service.download_dependency_wheel.assert_not_called()
        

    def test_resolve_and_validate_dependencies_successfully(self):
        self.mock_dependency_resolution_service.resolve_dependencies.return_value = {
            "success": True,
            "resolved_packages": [
                {"package_name": "six", "version": "1.17.0"},
                {"package_name": "django", "version": "5.2"},
            ],
            "downloaded_artifacts": [],
        }

        self.service.validate_package_installation = Mock(
            return_value={
                "success": True,
                "stage": "completed",
                "installation": {"success": True},
                "dependency_check": {"success": True},
            }
        )

        result = self.service.resolve_and_validate_dependencies(
            "django",
            "5.2",
        )

        self.assertTrue(result["success"])
        self.assertEqual(result["stage"], "completed")
        self.assertIn("workspace", result)
        self.assertTrue(result["workspace"]["workspace_path"].exists())

        self.mock_dependency_resolution_service.resolve_dependencies.assert_called_once()

        validation_args = (
            self.service.validate_package_installation.call_args.args
        )

        self.assertEqual(
            validation_args[0],
            ["six==1.17.0", "django==5.2"],
        )
        self.assertEqual(
            validation_args[1],
            result["workspace"]["workspace_path"],
        )

        self.service.cleanup_validation_result(result)

    def test_resolve_and_validate_dependencies_stops_on_resolution_failure(self):
        self.mock_dependency_resolution_service.resolve_dependencies.return_value = {
            "success": False,
            "stderr": "No compatible distribution found.",
            "resolved_packages": [],
        }

        self.service.validate_package_installation = Mock()

        result = self.service.resolve_and_validate_dependencies(
            "django",
            "5.2",
        )

        self.assertFalse(result["success"])
        self.assertEqual(result["stage"], "resolution")
        self.assertIsNone(result["validation"])
        self.assertIn("workspace", result)
        self.assertTrue(result["workspace"]["workspace_path"].exists())

        self.service.validate_package_installation.assert_not_called()

        self.mock_dependency_resolution_service.resolve_dependencies.assert_called_once()

        self.service.cleanup_validation_result(result)

    def test_resolve_and_validate_dependencies_reports_installation_failure(self):
        self.mock_dependency_resolution_service.resolve_dependencies.return_value = {
            "success": True,
            "resolved_packages": [
                {"package_name": "django", "version": "5.2"},
            ],
            "downloaded_artifacts": [],
        }

        self.service.validate_package_installation = Mock(
            return_value={
                "success": False,
                "stage": "installation",
                "installation": {
                    "success": False,
                    "stderr": "Package installation failed.",
                },
                "dependency_check": None,
            }
        )

        result = self.service.resolve_and_validate_dependencies(
            "django",
            "5.2",
        )

        self.assertFalse(result["success"])
        self.assertEqual(result["stage"], "installation")
        self.assertFalse(result["validation"]["installation"]["success"])
        self.assertTrue(result["workspace"]["workspace_path"].exists())

        self.service.cleanup_validation_result(result)

    def test_resolve_and_validate_dependencies_cleans_workspace(self):
        self.mock_dependency_resolution_service.resolve_dependencies.return_value = {
            "success": False,
            "stderr": "Resolution failed.",
            "resolved_packages": [],
        }

        result = self.service.resolve_and_validate_dependencies(
            "django",
            "5.2",
        )

        workspace_path = result["workspace"]["workspace_path"]

        self.assertTrue(workspace_path.exists())

        cleanup_result = self.service.cleanup_validation_result(result)

        self.assertTrue(cleanup_result["success"])
        self.assertFalse(workspace_path.exists())

    def test_resolve_and_validate_dependencies_reports_dependency_check_failure(self):
        self.mock_dependency_resolution_service.resolve_dependencies.return_value = {
            "success": True,
            "resolved_packages": [
                {"package_name": "django", "version": "5.2"},
            ],
            "downloaded_artifacts": [],
        }

        self.service.validate_package_installation = Mock(
            return_value={
                "success": False,
                "stage": "dependency_check",
                "installation": {
                    "success": True,
                    "exit_code": 0,
                },
                "dependency_check": {
                    "success": False,
                    "stderr": "Has requirement conflict.",
                },
            }
        )

        result = self.service.resolve_and_validate_dependencies(
            "django",
            "5.2",
        )

        self.assertFalse(result["success"])
        self.assertEqual(result["stage"], "dependency_check")
        self.assertTrue(result["validation"]["installation"]["success"])
        self.assertFalse(result["validation"]["dependency_check"]["success"])
        self.assertTrue(result["workspace"]["workspace_path"].exists())

        self.service.cleanup_validation_result(result)

    def test_run_container_command_uses_custom_python_image(self):
        with patch(
            "repositories.services.upgrade_validation_service.subprocess.run"
        ) as mock_run:
            mock_run.return_value = Mock(
                returncode=0,
                stdout="Python 3.11",
                stderr="",
            )

            self.service.run_container_command(
                ["python", "--version"],
                image="python:3.11-slim",
            )

            docker_command = mock_run.call_args.args[0]

            self.assertIn("python:3.11-slim", docker_command)
            self.assertNotIn("python:3.12-slim", docker_command)

    @patch.object(UpgradeValidationService, "run_container_command")
    def test_validation_uses_same_image_for_install_and_dependency_check(
        self,
        mock_run,
    ):
        mock_run.side_effect = [
            {"success": True, "exit_code": 0, "stdout": "", "stderr": ""},
            {"success": True, "exit_code": 0, "stdout": "", "stderr": ""},
        ]

        with TemporaryDirectory() as temp_dir:
            service = UpgradeValidationService(workspace_root=temp_dir)
            workspace = service.create_workspace()

            service.validate_package_installation(
                ["django==5.2"],
                workspace["workspace_path"],
                image="python:3.11-slim",
            )

        self.assertEqual(mock_run.call_count, 2)

        for call in mock_run.call_args_list:
            self.assertEqual(
                call.kwargs["image"],
                "python:3.11-slim",
            )

    def test_runtime_image_is_passed_to_resolution_and_validation(self):
        self.mock_dependency_resolution_service.get_runtime_image.return_value = (
            "python:3.11-slim"
        )

        self.mock_dependency_resolution_service.resolve_dependencies.return_value = {
            "success": True,
            "resolved_packages": [
                {"package_name": "django", "version": "5.2"},
            ],
        }

        self.service.validate_package_installation = Mock(
            return_value={
                "success": True,
                "stage": "completed",
                "installation": {"success": True},
                "dependency_check": {"success": True},
            }
        )

        result = self.service.resolve_and_validate_dependencies(
            "django",
            "5.2",
            python_version="3.11",
        )

        self.mock_dependency_resolution_service.resolve_dependencies.assert_called_once_with(
            "django",
            "5.2",
            result["workspace"]["wheelhouse_path"],
            python_version="3.11",
        )

        self.service.validate_package_installation.assert_called_once_with(
            ["django==5.2"],
            result["workspace"]["workspace_path"],
            image="python:3.11-slim",
        )

        self.service.cleanup_validation_result(result)


    def test_validate_resolved_dependency_set_successfully(self):
        resolution_result = {
            "success": True,
            "resolved_packages": [
                {"package_name": "django", "version": "5.2"},
                {"package_name": "asgiref", "version": "3.8.1"},
            ],
        }

        self.service.validate_package_installation = Mock(
            return_value={
                "success": True,
                "stage": "completed",
                "installation": {"success": True},
                "dependency_check": {"success": True},
            }
        )

        workspace = self.service.create_workspace()

        result = self.service.validate_resolved_dependency_set(
            resolution_result,
            workspace["workspace_path"],
            python_version="3.11",
        )

        self.assertTrue(result["success"])
        self.assertEqual(result["stage"], "completed")
        self.assertEqual(result["resolved_package_count"], 2)

        self.service.validate_package_installation.assert_called_once_with(
            ["django==5.2", "asgiref==3.8.1"],
            workspace["workspace_path"],
            image="python:3.11-slim",
        )

        self.service.cleanup_workspace(workspace["workspace_path"])


    def test_validate_resolved_dependency_set_stops_on_resolution_failure(self):
        resolution_result = {
            "success": False,
            "resolved_packages": [],
        }

        self.service.validate_package_installation = Mock()

        workspace = self.service.create_workspace()

        result = self.service.validate_resolved_dependency_set(
            resolution_result,
            workspace["workspace_path"],
        )

        self.assertFalse(result["success"])
        self.assertEqual(result["stage"], "resolution")
        self.assertIsNone(result["validation"])

        self.service.validate_package_installation.assert_not_called()

        self.service.cleanup_workspace(workspace["workspace_path"])


    def test_validate_resolved_dependency_set_rejects_empty_packages(self):
        resolution_result = {
            "success": True,
            "resolved_packages": [],
        }

        workspace = self.service.create_workspace()

        with self.assertRaisesMessage(
            ValueError,
            "Resolved package list must be a non-empty list.",
        ):
            self.service.validate_resolved_dependency_set(
                resolution_result,
                workspace["workspace_path"],
            )

        self.service.cleanup_workspace(workspace["workspace_path"])


    def test_validate_resolved_dependency_set_reports_installation_failure(self):
        resolution_result = {
            "success": True,
            "resolved_packages": [
                {"package_name": "django", "version": "5.2"},
            ],
        }

        self.service.validate_package_installation = Mock(
            return_value={
                "success": False,
                "stage": "installation",
                "installation": {"success": False},
                "dependency_check": None,
            }
        )

        workspace = self.service.create_workspace()

        result = self.service.validate_resolved_dependency_set(
            resolution_result,
            workspace["workspace_path"],
        )

        self.assertFalse(result["success"])
        self.assertEqual(result["stage"], "installation")

        self.service.cleanup_workspace(workspace["workspace_path"])


    def test_validate_resolved_dependency_set_reports_dependency_check_failure(self):
        resolution_result = {
            "success": True,
            "resolved_packages": [
                {"package_name": "django", "version": "5.2"},
            ],
        }

        self.service.validate_package_installation = Mock(
            return_value={
                "success": False,
                "stage": "dependency_check",
                "installation": {"success": True},
                "dependency_check": {"success": False},
            }
        )

        workspace = self.service.create_workspace()

        result = self.service.validate_resolved_dependency_set(
            resolution_result,
            workspace["workspace_path"],
        )

        self.assertFalse(result["success"])
        self.assertEqual(result["stage"], "dependency_check")

        self.service.cleanup_workspace(workspace["workspace_path"])


    def test_dependency_check_receives_pythonpath_environment(self):
        with patch.object(
            UpgradeValidationService,
            "run_container_command",
            side_effect=[
                {
                    "success": True,
                    "exit_code": 0,
                    "stdout": "Installation successful",
                    "stderr": "",
                },
                {
                    "success": True,
                    "exit_code": 0,
                    "stdout": "No broken requirements found.",
                    "stderr": "",
                },
            ],
        ) as mock_run:
            workspace = self.service.create_workspace()

            result = self.service.validate_package_installation(
                ["six==1.17.0"],
                workspace["workspace_path"],
            )

            self.assertTrue(result["success"])

            dependency_check_call = mock_run.call_args_list[1]

            self.assertEqual(
                dependency_check_call.kwargs["environment"],
                {
                    "PYTHONPATH": "/tmp/dependency-agent-packages",
                },
            )

            self.service.cleanup_workspace(
                workspace["workspace_path"]
            )
