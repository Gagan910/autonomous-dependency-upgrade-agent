
import requests

from packaging.version import InvalidVersion, Version

from repositories.services.environment_compatibility_service import (
    EnvironmentCompatibilityService,
)


class PyPIService:
    BASE_URL = "https://pypi.org/pypi"

    def __init__(self, timeout: int = 15):
        self.timeout = timeout

    def get_package_metadata(self, package_name: str) -> dict:
        if not package_name or not package_name.strip():
            raise ValueError("Package name cannot be empty.")

        url = f"{self.BASE_URL}/{package_name.strip()}/json"

        response = requests.get(
            url,
            headers={
                "Accept": "application/json",
                "User-Agent": "dependency-upgrade-agent/1.0",
            },
            timeout=self.timeout,
        )

        if response.status_code == 404:
            raise ValueError(
                f"Package '{package_name}' was not found on PyPI."
            )

        response.raise_for_status()

        return response.json()

    def get_available_versions(self, package_name: str) -> list[dict]:
        metadata = self.get_package_metadata(package_name)

        releases = metadata.get("releases", {})
        available_versions = []

        for version_string, files in releases.items():
            try:
                parsed_version = Version(version_string)
            except InvalidVersion:
                continue

            if not files:
                continue

            distribution_files = [
                {
                    "filename": file.get("filename"),
                    "package_type": file.get("packagetype"),
                    "requires_python": file.get("requires_python"),
                    "is_yanked": file.get("yanked", False),
                    "url": file.get("url"),
                    "sha256": file.get("digests", {}).get("sha256"),
                    "size": file.get("size"),
                }
                for file in files
            ]

            available_versions.append({
                "version": str(parsed_version),
                "is_prerelease": parsed_version.is_prerelease,
                "is_yanked": all(
                    file.get("yanked", False) for file in files
                ),
                "requires_python": list({
                    file["requires_python"]
                    for file in distribution_files
                    if file["requires_python"]
                }),
                "distribution_files": distribution_files,
            })

        return sorted(
            available_versions,
            key=lambda item: Version(item["version"]),
        )

    def match_resolution_artifact(self, resolved_package):
        if not isinstance(resolved_package, dict):
            raise ValueError("Resolved package must be a dictionary.")

        package_name = resolved_package.get("package_name")
        package_version = resolved_package.get("version")
        expected_url = resolved_package.get("download_url")
        expected_sha256 = resolved_package.get("sha256")

        if not all(
            isinstance(value, str) and value.strip()
            for value in (
                package_name,
                package_version,
                expected_url,
                expected_sha256,
            )
        ):
            raise ValueError("Resolved package contains missing fields.")

        try:
            requested_version = Version(package_version)
        except InvalidVersion:
            raise ValueError("Resolved package has an invalid version.")

        available_versions = self.get_available_versions(package_name)

        matching_release = next(
            (
                release
                for release in available_versions
                if Version(release["version"]) == requested_version
            ),
            None,
        )

        if matching_release is None:
            raise ValueError("Resolved package release was not found on PyPI.")

        if matching_release["is_yanked"]:
            raise ValueError("Resolved package release is yanked on PyPI.")

        matching_artifact = next(
            (
                artifact
                for artifact in matching_release["distribution_files"]
                if artifact.get("url") == expected_url
                and artifact.get("sha256") == expected_sha256
                and artifact.get("package_type") == "bdist_wheel"
            ),
            None,
        )

        if matching_artifact is None:
            raise ValueError(
                "Resolution artifact does not match official PyPI metadata."
            )

        required_fields = (
            "filename",
            "url",
            "sha256",
            "size",
        )

        if not all(matching_artifact.get(field) for field in required_fields):
            raise ValueError("PyPI artifact metadata is incomplete.")

        return {
            "package_name": package_name,
            "version": str(requested_version),
            "filename": matching_artifact["filename"],
            "url": matching_artifact["url"],
            "sha256": matching_artifact["sha256"],
            "size": matching_artifact["size"],
            "package_type": matching_artifact["package_type"],
            "is_yanked": matching_artifact["is_yanked"],
        }

    def get_compatible_wheel(
        self,
        package_name,
        version,
        target_environment,
    ):
        available_versions = self.get_available_versions(
            package_name
        )

        requested_version = Version(version)

        release = next(
            (
                item
                for item in available_versions
                if Version(item["version"]) == requested_version
            ),
            None,
        )

        if release is None:
            raise ValueError(
                f"Version '{version}' was not found for "
                f"package '{package_name}'."
            )

        if release["is_yanked"]:
            raise ValueError(
                "Cannot select artifacts from a fully yanked release."
            )

        wheel = (
            EnvironmentCompatibilityService
            .select_compatible_wheel(
                release["distribution_files"],
                target_environment,
            )
        )

        if wheel is None:
            raise ValueError(
                f"No compatible wheel found for "
                f"{package_name}=={version}."
            )

        return wheel
