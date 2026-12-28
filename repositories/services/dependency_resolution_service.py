
import os
import re
import json

import subprocess
from pathlib import Path
from packaging.version import InvalidVersion, Version
from repositories.services.artifact_download_service import (
    ArtifactDownloadService,
)

from repositories.services.pypi_service import PyPIService
from packaging.requirements import InvalidRequirement, Requirement

class DependencyResolutionService:

    def __init__(
        self,
        image="python:3.12-slim",
        timeout=300,
        memory_limit="512m",
        cpu_limit="1.0",
        artifact_download_service=None,
        pypi_service=None,
    ):
        self.image = image
        self.timeout = timeout
        self.memory_limit = memory_limit
        self.cpu_limit = cpu_limit

        self.artifact_download_service = (
            artifact_download_service
            or ArtifactDownloadService()
        )
        self.pypi_service = pypi_service or PyPIService()

    @staticmethod
    def get_runtime_image(python_version):
        if python_version is None:
            return None

        if not isinstance(python_version, str):
            raise ValueError("Python version must be a valid version string.")

        python_version = python_version.strip()

        if not re.fullmatch(r"\d+\.\d+(?:\.\d+)?", python_version):
            raise ValueError("Invalid Python runtime version.")

        try:
            Version(python_version)
        except InvalidVersion:
            raise ValueError("Invalid Python runtime version.")

        return f"python:{python_version}-slim"

    @staticmethod
    def parse_resolution_report(report_path):
        report_path = Path(report_path)

        if not report_path.is_file():
            raise ValueError("Resolution report does not exist.")

        try:
            with report_path.open("r", encoding="utf-8") as report_file:
                report = json.load(report_file)
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise ValueError("Resolution report contains invalid JSON.")

        if not isinstance(report, dict):
            raise ValueError("Resolution report must be a JSON object.")

        install_records = report.get("install")

        if not isinstance(install_records, list):
            raise ValueError("Resolution report must contain an install list.")

        resolved_packages = []

        for record in install_records:
            if not isinstance(record, dict):
                raise ValueError("Invalid package record in resolution report.")

            metadata = record.get("metadata")
            download_info = record.get("download_info")

            if not isinstance(metadata, dict):
                raise ValueError("Package metadata is missing.")

            if not isinstance(download_info, dict):
                raise ValueError("Package download information is missing.")

            package_name = metadata.get("name")
            package_version = metadata.get("version")
            download_url = download_info.get("url")

            archive_info = download_info.get("archive_info")
            if not isinstance(archive_info, dict):
                raise ValueError("Package archive information is missing.")

            hashes = archive_info.get("hashes")
            if not isinstance(hashes, dict):
                raise ValueError("Package hashes are missing.")

            sha256 = hashes.get("sha256")

            if not all(
                isinstance(value, str) and value.strip()
                for value in (package_name, package_version, download_url, sha256)
            ):
                raise ValueError("Package record contains missing or invalid fields.")

            resolved_packages.append({
                "package_name": package_name,
                "version": package_version,
                "download_url": download_url,
                "sha256": sha256,
                "requested": record.get("requested", False),
            })

        return resolved_packages
    
    def verify_resolved_artifacts(self, resolved_packages):
        if not isinstance(resolved_packages, list):
            raise ValueError("Resolved packages must be a list.")

        verified_artifacts = []

        for package in resolved_packages:
            artifact = self.pypi_service.match_resolution_artifact(package)
            verified_artifacts.append(artifact)

        return verified_artifacts
    
    def download_verified_artifacts(
        self,
        verified_artifacts,
        wheelhouse_path,
    ):
        if not isinstance(verified_artifacts, list):
            raise ValueError("Verified artifacts must be a list.")

        wheelhouse_path = Path(wheelhouse_path).resolve()

        if not wheelhouse_path.is_dir():
            raise ValueError("Wheelhouse directory does not exist.")

        downloaded_artifacts = []

        for artifact in verified_artifacts:
            download_result = self.artifact_download_service.download_wheel(
                artifact,
                wheelhouse_path,
            )

            if not isinstance(download_result, dict):
                raise ValueError("Artifact download returned an invalid result.")

            if not download_result.get("success"):
                raise ValueError("Artifact download failed.")

            downloaded_path = download_result.get("path")

            if not downloaded_path:
                raise ValueError("Downloaded artifact path is missing.")

            downloaded_artifacts.append({
                "package_name": artifact["package_name"],
                "version": artifact["version"],
                "filename": download_result["filename"],
                "path": str(downloaded_path),
                "sha256": download_result["sha256"],
                "size": download_result["size"],
            })

        return downloaded_artifacts

    def resolve_dependencies(
        self,
        package_name,
        version,
        wheelhouse_path,
        python_version=None,
    ):
        if not isinstance(package_name, str) or not package_name.strip():
            raise ValueError("Package name must be a non-empty string.")

        normalized_package_name = package_name.strip()

        if not re.fullmatch(
            r"[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?",
            normalized_package_name,
        ):
            raise ValueError("Invalid package name.")

        if not isinstance(version, str) or not version.strip():
            raise ValueError("Version must be a non-empty string.")

        try:
            parsed_version = Version(version.strip())
        except InvalidVersion:
            raise ValueError("Invalid package version.")

        wheelhouse_path = Path(wheelhouse_path).resolve()

        if not wheelhouse_path.is_dir():
            raise ValueError("Wheelhouse directory does not exist.")

        requirement = f"{normalized_package_name}=={parsed_version}"
        report_path = wheelhouse_path / "resolution-report.json"

        if report_path.exists():
            report_path.unlink()
            
        runtime_image = (
            self.get_runtime_image(python_version)
            or self.image
        )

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
            "--network",
            "bridge",
            "-v",
            f"{wheelhouse_path}:/wheelhouse",
            runtime_image,
            "python",
            "-m",
            "pip",
            "install",
            "--dry-run",
            "--ignore-installed",
            "--only-binary=:all:",
            "--report",
            "/wheelhouse/resolution-report.json",
            requirement,
        ]
        
        if os.name == "posix" and hasattr(os, "getuid"):
            docker_command[3:3] = [
                "--user",
                f"{os.getuid()}:{os.getgid()}",
            ]

        try:
            result = subprocess.run(
                docker_command,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self.timeout,
                check=False,
            )

            if result.returncode != 0:
                return {
                    "success": False,
                    "exit_code": result.returncode,
                    "stdout": result.stdout,
                    "stderr": result.stderr,
                    "requirement": requirement,
                    "resolved_packages": [],
                }

            resolved_packages = self.parse_resolution_report(report_path)
            verified_artifacts = self.verify_resolved_artifacts(resolved_packages)

            downloaded_artifacts = self.download_verified_artifacts(
                verified_artifacts,
                wheelhouse_path,
            )

            return {
                "success": True,
                "exit_code": result.returncode,
                "stdout": result.stdout,
                "stderr": result.stderr,
                "requirement": requirement,
                "resolved_packages": resolved_packages,
                "verified_artifacts": verified_artifacts,
                "downloaded_artifacts": downloaded_artifacts,
            }   

        except subprocess.TimeoutExpired:
            return {
                "success": False,
                "exit_code": None,
                "stdout": "",
                "stderr": "Dependency resolution timed out.",
                "requirement": requirement,
                "resolved_packages": [],
            }

        except FileNotFoundError:
            return {
                "success": False,
                "exit_code": None,
                "stdout": "",
                "stderr": "Docker executable was not found.",
                "requirement": requirement,
                "resolved_packages": [],
            }

        except ValueError as exc:
            return {
                "success": False,
                "exit_code": None,
                "stdout": "",
                "stderr": str(exc),
                "requirement": requirement,
                "resolved_packages": [],
            }
            


    @staticmethod
    def validate_requirements_file(requirements_path):
        requirements_path = Path(requirements_path)

        if not requirements_path.is_file():
            raise ValueError("Requirements file does not exist.")

        try:
            content = requirements_path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            raise ValueError("Requirements file cannot be read as UTF-8.")

        if not content.strip():
            raise ValueError("Requirements file is empty.")

        for line_number, raw_line in enumerate(
            content.splitlines(),
            start=1,
        ):
            line = raw_line.strip()

            if not line or line.startswith("#"):
                continue

            if line.startswith("-") or line.startswith("@"):
                raise ValueError(
                    f"Unsupported requirements directive at line {line_number}."
                )

            if "\\" in line:
                raise ValueError(
                    f"Line continuation is not allowed at line {line_number}."
                )

            if "://" in line or line.startswith(
                ("git+", "hg+", "svn+", "bzr+")
            ):
                raise ValueError(
                    f"Direct URLs and VCS dependencies are not allowed at line {line_number}."
                )

            if line.startswith((".", "/")):
                raise ValueError(
                    f"Local paths are not allowed at line {line_number}."
                )

            try:
                requirement = Requirement(line)
            except InvalidRequirement:
                raise ValueError(
                    f"Unsupported requirement syntax at line {line_number}."
                )

            if requirement.url:
                raise ValueError(
                    f"Direct URLs are not allowed at line {line_number}."
                )

        return True


    def resolve_requirements_file(
        self,
        requirements_path,
        wheelhouse_path,
        python_version=None,
    ):
        requirements_path = Path(requirements_path).resolve()
        wheelhouse_path = Path(wheelhouse_path).resolve()
        self.validate_requirements_file(requirements_path)

        if not requirements_path.is_file():
            raise ValueError("Requirements file does not exist.")

        if not wheelhouse_path.is_dir():
            raise ValueError("Wheelhouse directory does not exist.")

        runtime_image = (
            self.get_runtime_image(python_version)
            or self.image
        )

        report_path = wheelhouse_path / "resolution-report.json"

        if report_path.exists():
            report_path.unlink()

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
            "--network",
            "bridge",
            "-v",
            f"{requirements_path}:/requirements.txt:ro",
            "-v",
            f"{wheelhouse_path}:/wheelhouse",
            runtime_image,
            "python",
            "-m",
            "pip",
            "install",
            "--dry-run",
            "--ignore-installed",
            "--only-binary=:all:",
            "--report",
            "/wheelhouse/resolution-report.json",
            "-r",
            "/requirements.txt",
        ]
        
        if os.name == "posix" and hasattr(os, "getuid"):
            docker_command[3:3] = [
                "--user",
                f"{os.getuid()}:{os.getgid()}",
            ]

        try:
            result = subprocess.run(
                docker_command,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self.timeout,
                check=False,
            )

            if result.returncode != 0:
                return {
                    "success": False,
                    "exit_code": result.returncode,
                    "stdout": result.stdout,
                    "stderr": result.stderr,
                    "resolved_packages": [],
                }

            resolved_packages = self.parse_resolution_report(
                report_path
            )

            verified_artifacts = self.verify_resolved_artifacts(
                resolved_packages
            )

            downloaded_artifacts = self.download_verified_artifacts(
                verified_artifacts,
                wheelhouse_path,
            )

            return {
                "success": True,
                "exit_code": result.returncode,
                "stdout": result.stdout,
                "stderr": result.stderr,
                "resolved_packages": resolved_packages,
                "verified_artifacts": verified_artifacts,
                "downloaded_artifacts": downloaded_artifacts,
            }

        except subprocess.TimeoutExpired:
            return {
                "success": False,
                "exit_code": None,
                "stdout": "",
                "stderr": "Requirements resolution timed out.",
                "resolved_packages": [],
            }

        except FileNotFoundError:
            return {
                "success": False,
                "exit_code": None,
                "stdout": "",
                "stderr": "Docker executable was not found.",
                "resolved_packages": [],
            }

        except ValueError as exc:
            return {
                "success": False,
                "exit_code": None,
                "stdout": "",
                "stderr": str(exc),
                "resolved_packages": [],
            }
