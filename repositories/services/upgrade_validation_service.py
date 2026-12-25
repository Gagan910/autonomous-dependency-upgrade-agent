
import os
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path

from repositories.services.artifact_download_service import (
    ArtifactDownloadService,
)
from repositories.services.dependency_artifact_service import (
    DependencyArtifactService,
)
from repositories.services.dependency_resolution_service import (
    DependencyResolutionService,
)


class UpgradeValidationService:

    EXCLUDED_DIRECTORIES = {
        ".git",
        ".venv",
        "venv",
        "__pycache__",
        ".pytest_cache",
        ".mypy_cache",
        ".tox",
        "node_modules",
    }

    def __init__(
        self,
        image="python:3.12-slim",
        memory_limit="512m",
        cpu_limit="1.0",
        timeout=300,
        workspace_root=None,
        artifact_download_service=None,
        dependency_artifact_service=None,
        dependency_resolution_service=None,
    ):
        """
        Executes dependency validation inside isolated Docker containers.
        """
        self.image = image
        self.memory_limit = memory_limit
        self.cpu_limit = cpu_limit
        self.timeout = timeout

        self.artifact_download_service = (
            artifact_download_service
            or ArtifactDownloadService()
        )

        self.dependency_artifact_service = (
            dependency_artifact_service
            or DependencyArtifactService(
                artifact_download_service=self.artifact_download_service
            )
        )

        self.workspace_root = (
            Path(workspace_root or tempfile.gettempdir())
            / "dependency-agent-validation"
        )

        self.workspace_root.mkdir(
            parents=True,
            exist_ok=True,
        )

        self.dependency_resolution_service = (
            dependency_resolution_service
            or DependencyResolutionService(
                image=self.image,
                timeout=self.timeout,
                memory_limit=self.memory_limit,
                cpu_limit=self.cpu_limit,
                artifact_download_service=self.artifact_download_service,
            )
        )
        
    def create_workspace(self):
        workspace_id = uuid.uuid4().hex

        workspace_path = self.workspace_root / workspace_id
        workspace_path.mkdir(
            parents=True,
            exist_ok=False,
        )

        wheelhouse_path = workspace_path / "wheelhouse"
        wheelhouse_path.mkdir()

        return {
            "workspace_id": workspace_id,
            "workspace_path": workspace_path,
            "wheelhouse_path": wheelhouse_path,
        }

    def download_validation_artifact(self, artifact, workspace_path):
        workspace_path = Path(workspace_path).resolve()
        workspace_root = self.workspace_root.resolve()

        if workspace_path.parent != workspace_root:
            raise ValueError(
                "Workspace must be inside the configured workspace root."
            )

        if not workspace_path.is_dir():
            raise ValueError("Workspace does not exist.")

        wheelhouse_path = workspace_path / "wheelhouse"

        if not wheelhouse_path.is_dir():
            raise ValueError("Wheelhouse directory does not exist.")

        return self.artifact_download_service.download_wheel(
            artifact,
            wheelhouse_path,
        )

    def download_dependency_artifact(
        self,
        package_name,
        version,
        target_environment,
        workspace_path,
    ):
        workspace_path = Path(workspace_path).resolve()

        if workspace_path.parent != self.workspace_root.resolve():
            raise ValueError(
                "Workspace is outside the configured workspace root."
            )

        if not workspace_path.is_dir():
            raise ValueError("Workspace does not exist.")

        wheelhouse_path = workspace_path / "wheelhouse"

        if not wheelhouse_path.is_dir():
            raise ValueError("Workspace wheelhouse does not exist.")

        return self.dependency_artifact_service.download_dependency_wheel(
            package_name,
            version,
            target_environment,
            wheelhouse_path,
        )

    def build_install_command(self, packages):
        if isinstance(packages, str):
            packages = [packages]

        if not isinstance(packages, list) or not packages:
            raise ValueError("Package name must be a non-empty string.")

        validated_packages = []

        for package in packages:
            if not isinstance(package, str) or not package.strip():
                raise ValueError("Package name must be a non-empty string.")

            validated_packages.append(package.strip())

        return [
            "python",
            "-m",
            "pip",
            "install",
            "--no-index",
            "--find-links=/wheelhouse",
            "--target=/tmp/dependency-agent-packages",
            *validated_packages,
        ]

    def build_dependency_check_command(self):
        return [
            "python",
            "-m",
            "pip",
            "check",
        ]

    def validate_package_installation(
        self,
        packages,
        workspace_path,
        image=None,
    ):
        install_command = self.build_install_command(packages)

        install_result = self.run_container_command(
            install_command,
            workspace_path=workspace_path,
            image=image,
        )

        if not install_result["success"]:
            return {
                "success": False,
                "stage": "installation",
                "installation": install_result,
                "dependency_check": None,
            }

        dependency_check = self.run_container_command(
            self.build_dependency_check_command(),
            workspace_path=workspace_path,
            image=image,
            environment={
                "PYTHONPATH": "/tmp/dependency-agent-packages",
            },
        )

        return {
            "success": dependency_check["success"],
            "stage": (
                "completed"
                if dependency_check["success"]
                else "dependency_check"
            ),
            "installation": install_result,
            "dependency_check": dependency_check,
        }
        
    def resolve_and_validate_dependencies(
        self,
        package_name,
        version,
        cleanup_after_validation=False,
        python_version=None,
    ):
        workspace = self.create_workspace()
        workspace_path = workspace["workspace_path"]
        wheelhouse_path = workspace["wheelhouse_path"]

        try:
            resolution_result = (
                self.dependency_resolution_service.resolve_dependencies(
                    package_name,
                    version,
                    wheelhouse_path,
                    python_version=python_version,
                )
            )

            if not resolution_result["success"]:
                return {
                    "success": False,
                    "stage": "resolution",
                    "workspace": workspace,
                    "resolution": resolution_result,
                    "validation": None,
                }

            resolved_packages = resolution_result["resolved_packages"]

            package_requirements = [
                f"{package['package_name']}=={package['version']}"
                for package in resolved_packages
            ]

            runtime_image = (
                self.dependency_resolution_service.get_runtime_image(
                    python_version
                )
                or self.image
            )

            validation_result = self.validate_package_installation(
                package_requirements,
                workspace_path,
                image=runtime_image,
            )

            return {
                "success": validation_result["success"],
                "stage": validation_result["stage"],
                "workspace": workspace,
                "resolution": resolution_result,
                "validation": validation_result,
            }

        finally:
            if cleanup_after_validation:
                self.cleanup_workspace(workspace_path)
                
    def cleanup_validation_result(self, result):
            
        workspace = result.get("workspace")

        if not workspace:
            raise ValueError(
                "Validation result does not contain workspace information."
            )

        workspace_path = workspace.get("workspace_path")

        if not workspace_path:
            raise ValueError("Workspace path is missing.")

        self.cleanup_workspace(workspace_path)

        return {
            "success": True,
            "workspace_id": workspace.get("workspace_id"),
            "cleaned_path": str(workspace_path),
        }
        
    def _validate_source_tree(self, source_path):
        for root, directories, files in os.walk(
            source_path,
            followlinks=False,
        ):
            directories[:] = [
                name
                for name in directories
                if name not in self.EXCLUDED_DIRECTORIES
            ]

            root_path = Path(root)

            for name in directories + files:
                item = root_path / name

                if item.is_symlink():
                    raise ValueError(
                        f"Symbolic links are not allowed: {item}"
                    )

    def copy_repository_source(self, source_path, workspace_path):
        source_path = Path(source_path).resolve()
        workspace_path = Path(workspace_path).resolve()

        workspace_root = self.workspace_root.resolve()

        if not source_path.is_dir():
            raise ValueError(
                "Repository source must be an existing directory."
            )

        if workspace_path.parent != workspace_root:
            raise ValueError(
                "Workspace must be inside the configured workspace root."
            )

        if not workspace_path.is_dir():
            raise ValueError("Workspace does not exist.")

        destination = workspace_path / "source"

        if destination.exists():
            raise ValueError(
                "Repository source has already been copied."
            )

        self._validate_source_tree(source_path)
        destination.mkdir()

        for item in source_path.iterdir():
            if item.name in self.EXCLUDED_DIRECTORIES:
                continue

            target = destination / item.name

            if item.is_dir():
                shutil.copytree(
                    item,
                    target,
                    ignore=shutil.ignore_patterns(
                        *self.EXCLUDED_DIRECTORIES
                    ),
                )

            elif item.is_file():
                shutil.copy2(item, target)

        return destination

    def cleanup_workspace(self, workspace_path):
        workspace_path = Path(workspace_path).resolve()
        workspace_root = self.workspace_root.resolve()

        if workspace_path.parent != workspace_root:
            raise ValueError(
                "Workspace must be a direct child of the configured root."
            )

        if not workspace_path.exists():
            return False

        if not workspace_path.is_dir():
            raise ValueError("Workspace path must be a directory.")

        shutil.rmtree(workspace_path)

        return True

    def run_container_command(
        self,
        command,
        workspace_path=None,
        network_enabled=False,
        image=None,
        environment=None,
    ):
        if not isinstance(command, list) or not command:
            raise ValueError("Command must be a non-empty list.")

        docker_command = [
            "docker",
            "run",
            "--rm",
            "--memory",
            self.memory_limit,
            "--cpus",
            self.cpu_limit,
            "--pids-limit",
            "128",
            "--read-only",
            "--security-opt",
            "no-new-privileges",
            "--cap-drop",
            "ALL",
            "--tmpfs",
            "/tmp:rw,noexec,nosuid,size=128m",
        ]


        if environment is not None:
            if not isinstance(environment, dict):
                raise ValueError("Environment must be a dictionary.")

            for key, value in environment.items():
                if not isinstance(key, str) or not key:
                    raise ValueError("Environment variable name is invalid.")

                if not isinstance(value, str):
                    raise ValueError("Environment variable value must be a string.")

                docker_command.extend([
                    "--env",
                    f"{key}={value}",
                ])

        if network_enabled:
            docker_command.extend(["--network", "bridge"])
        else:
            docker_command.extend(["--network", "none"])

        if workspace_path is not None:
            workspace_path = Path(workspace_path).resolve()
            workspace_root = self.workspace_root.resolve()

            if workspace_path.parent != workspace_root:
                raise ValueError(
                    "Workspace must be inside the configured workspace root."
                )

            if not workspace_path.is_dir():
                raise ValueError("Workspace does not exist.")

            source_path = workspace_path / "source"

            wheelhouse_path = workspace_path / "wheelhouse"

            if not wheelhouse_path.is_dir():
                raise ValueError("Wheelhouse directory does not exist.")

            docker_command.extend([
                "--mount",
                f"type=bind,source={wheelhouse_path},target=/wheelhouse,readonly",
            ])

            if source_path.is_dir():
                docker_command.extend([
                    "--mount",
                    f"type=bind,source={source_path},target=/workspace,readonly",
                    "--workdir",
                    "/workspace",
                ])

        docker_command.extend([
            image or self.image,
            *command,
        ])

        try:
            result = subprocess.run(
                docker_command,
                capture_output=True,
                text=True,
                timeout=self.timeout,
                check=False,
            )

            return {
                "success": result.returncode == 0,
                "exit_code": result.returncode,
                "stdout": result.stdout,
                "stderr": result.stderr,
            }

        except subprocess.TimeoutExpired:
            return {
                "success": False,
                "exit_code": None,
                "stdout": "",
                "stderr": "Validation timed out.",
            }

        except FileNotFoundError:
            return {
                "success": False,
                "exit_code": None,
                "stdout": "",
                "stderr": "Docker executable was not found.",
            }

    def validate_resolved_dependency_set(
        self,
        resolution_result,
        workspace_path,
        python_version=None,
    ):
        if not isinstance(resolution_result, dict):
            raise ValueError("Resolution result must be a dictionary.")

        if not resolution_result.get("success"):
            return {
                "success": False,
                "stage": "resolution",
                "reason": "Dependency resolution was unsuccessful.",
                "validation": None,
            }

        resolved_packages = resolution_result.get("resolved_packages")

        if not isinstance(resolved_packages, list) or not resolved_packages:
            raise ValueError(
                "Resolved package list must be a non-empty list."
            )

        package_requirements = []

        for package in resolved_packages:
            if not isinstance(package, dict):
                raise ValueError("Invalid resolved package record.")

            package_name = package.get("package_name")
            version = package.get("version")

            if not package_name or not version:
                raise ValueError(
                    "Resolved package name and version are required."
                )

            package_requirements.append(
                f"{package_name}=={version}"
            )

        runtime_image = (
            DependencyResolutionService.get_runtime_image(
                python_version
            )
            or self.image
        )

        validation_result = self.validate_package_installation(
            package_requirements,
            workspace_path,
            image=runtime_image,
        )

        return {
            "success": validation_result["success"],
            "stage": validation_result["stage"],
            "resolved_package_count": len(package_requirements),
            "validation": validation_result,
        }
