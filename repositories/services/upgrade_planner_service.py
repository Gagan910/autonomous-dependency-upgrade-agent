
from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.version import InvalidVersion, Version

from repositories.services.pypi_service import PyPIService
from repositories.services.upgrade_impact_service import (
    UpgradeImpactService,
)
from repositories.services.environment_compatibility_service import (
    EnvironmentCompatibilityService,
)
from repositories.services.python_version_service import (
    PythonVersionService,
)


class UpgradePlannerService:

    @staticmethod
    def _evaluate_python_compatibility(
        release,
        target_python_version,
    ):
        if not target_python_version:
            return None

        try:
            target_python = Version(target_python_version)
        except InvalidVersion:
            return None

        distribution_files = release.get("distribution_files")

        if distribution_files is None:
            requires_python = release.get("requires_python", [])

            if not requires_python:
                return None

            results = []

            for requirement in requires_python:
                try:
                    results.append(
                        SpecifierSet(requirement).contains(
                            target_python,
                            prereleases=True,
                        )
                    )
                except InvalidSpecifier:
                    results.append(None)

            if True in results:
                return True

            if None in results:
                return None

            return False

        if not distribution_files:
            return None

        usable_files = [
            file
            for file in distribution_files
            if not file.get("is_yanked", False)
        ]

        if not usable_files:
            return False

        compatibility_results = []

        for file in usable_files:
            requires_python = file.get("requires_python")

            if not requires_python:
                compatibility_results.append(None)
                continue

            try:
                compatible = SpecifierSet(
                    requires_python
                ).contains(
                    target_python,
                    prereleases=True,
                )

                compatibility_results.append(compatible)

            except InvalidSpecifier:
                compatibility_results.append(None)

        if True in compatibility_results:
            return True

        if None in compatibility_results:
            return None

        return False

    def __init__(
        self,
        pypi_service=None,
        python_version_service=None,
        compatibility_service=None,
        impact_service=None,
    ):
        self.pypi_service = pypi_service or PyPIService()

        self.python_version_service = (
            python_version_service or PythonVersionService()
        )

        self.compatibility_service = (
            compatibility_service
            or EnvironmentCompatibilityService()
        )

        self.impact_service = (
            impact_service or UpgradeImpactService()
        )

    def detect_repository_python_version(self, repository):
        return self.python_version_service.detect_repository_version(
            owner=repository.owner,
            repo=repository.name,
        )

    def plan_dependency_upgrade(
        self,
        dependency,
        target_python_version=None,
        target_environment=None,
        dependency_records=None,
    ):
        current_version = (
            dependency.resolved_version
            or dependency.declared_version
        )

        python_version_source = None
        python_detection_error = None

        # Validate an explicitly supplied target environment.
        if target_environment is not None:
            if not isinstance(target_environment, dict):
                raise ValueError(
                    "Target environment must be a dictionary."
                )

            environment_python_version = (
                target_environment.get("python_version")
            )

            if not environment_python_version:
                raise ValueError(
                    "Target environment must include python_version."
                )

            if target_python_version is not None:
                if target_python_version != environment_python_version:
                    raise ValueError(
                        "Target Python version does not match "
                        "the target environment."
                    )

            target_python_version = environment_python_version

        # Automatically detect the repository Python version.
        if target_python_version is None:
            dependency_file = dependency.dependency_file

            repository = getattr(
                dependency_file,
                "repository",
                None,
            )

            if repository is not None:
                try:
                    detection = self.detect_repository_python_version(
                        repository
                    )

                    if not isinstance(detection, dict):
                        raise ValueError(
                            "Python version detection returned invalid data."
                        )

                    detected_version = detection.get("python_version")

                    if detected_version:
                        Version(detected_version)
                        target_python_version = detected_version
                        python_version_source = detection.get("source")

                    else:
                        python_detection_error = (
                            "No Python runtime version could be established "
                            "from the repository configuration files."
                        )

                except Exception as exc:
                    target_python_version = None
                    python_version_source = None
                    python_detection_error = str(exc)

            else:
                python_detection_error = (
                    "Repository information is unavailable for "
                    "Python version detection."
                )

        # Validate the current dependency version.
        if not current_version:
            return {
                "package": dependency.package_name,
                "status": "skipped",
                "reason": "No exact current version is available.",
                "candidates": [],
                "python_detection_error": python_detection_error,
            }

        try:
            current = Version(current_version)

        except InvalidVersion:
            return {
                "package": dependency.package_name,
                "status": "skipped",
                "reason": "Current version is invalid.",
                "candidates": [],
                "python_detection_error": python_detection_error,
            }

        # Retrieve available PyPI releases.
        try:
            releases = self.pypi_service.get_available_versions(
                dependency.package_name
            )

        except Exception as exc:
            return {
                "package": dependency.package_name,
                "status": "error",
                "reason": str(exc),
                "candidates": [],
                "python_detection_error": python_detection_error,
            }

        file_type = dependency.dependency_file.file_type

        is_lockfile = file_type in {
            "poetry.lock",
            "uv.lock",
        }

        # Lockfile versions are resolved versions,
        # not original dependency constraints.
        constraint = None

        if not is_lockfile and dependency.version_specifier:
            try:
                constraint = SpecifierSet(
                    dependency.version_specifier
                )

            except InvalidSpecifier:
                return {
                    "package": dependency.package_name,
                    "status": "skipped",
                    "reason": "Invalid version constraint.",
                    "candidates": [],
                    "python_detection_error": python_detection_error,
                }

        candidates = []

        # Evaluate each available release.
        for release in releases:
            candidate = Version(release["version"])

            if candidate <= current:
                continue

            if release["is_prerelease"] or release["is_yanked"]:
                continue

            python_compatible = (
                self._evaluate_python_compatibility(
                    release,
                    target_python_version,
                )
            )

            constraint_satisfied = (
                constraint.contains(
                    candidate,
                    prereleases=False,
                )
                if constraint is not None
                else None
            )

            artifact_results = []

            if target_environment is not None:
                for distribution_file in release.get(
                    "distribution_files",
                    [],
                ):
                    if distribution_file.get("is_yanked", False):
                        continue

                    filename = distribution_file.get("filename")

                    if not filename:
                        continue

                    artifact_result = (
                        self.compatibility_service
                        .classify_distribution_artifact(
                            filename,
                            target_environment,
                        )
                    )

                    artifact_results.append({
                        "filename": filename,
                        "package_type": distribution_file.get(
                            "package_type"
                        ),
                        **artifact_result,
                    })

            compatible_wheels = [
                item
                for item in artifact_results
                if item["status"] == "wheel_compatible"
            ]

            incompatible_wheels = [
                item
                for item in artifact_results
                if item["status"] == "wheel_incompatible"
            ]

            source_distributions = [
                item
                for item in artifact_results
                if item["artifact_type"] == "source_distribution"
            ]

            if compatible_wheels:
                artifact_status = "compatible_wheel_available"

            elif source_distributions:
                artifact_status = "source_build_required"

            elif incompatible_wheels:
                artifact_status = "no_compatible_wheel"

            else:
                artifact_status = "unknown"

            # Combine Python and distribution artifact compatibility.
            environment_compatible = None

            if target_environment is not None:
                if python_compatible is False:
                    environment_compatible = False

                elif python_compatible is True:
                    if artifact_status in {
                        "compatible_wheel_available",
                        "source_build_required",
                    }:
                        environment_compatible = True

                    elif artifact_status == "no_compatible_wheel":
                        environment_compatible = False

            # Analyze the impact against the complete dependency set.
            upgrade_impact = None

            if dependency_records is not None:
                upgrade_impact = (
                    self.impact_service.analyze_upgrade_impact(
                        dependency_records,
                        dependency.package_name,
                        str(candidate),
                        target_environment=target_environment,
                    )
                )

            # Determine whether this candidate can proceed.
            upgrade_status = "unverified"
            requires_manual_review = True
            block_reasons = []

            # Explicit incompatibility always blocks the candidate.
            if python_compatible is False:
                upgrade_status = "incompatible_python"
                block_reasons.append(
                    "Candidate is incompatible with the target Python version."
                )

            elif environment_compatible is False:
                upgrade_status = "incompatible_environment"
                block_reasons.append(
                    "Candidate is incompatible with the target environment."
                )

            # Missing impact analysis cannot establish readiness.
            elif upgrade_impact is None:
                block_reasons.append(
                    "Dependency impact analysis was not performed."
                )

            # Preserve impact-analysis outcomes when compatibility is unknown.
            # Unknown is not the same as incompatible; explicit incompatibility
            # has already been rejected above.
            elif upgrade_impact["status"] == "conflict":
                upgrade_status = "constraint_change_required"
                requires_manual_review = True

                block_reasons.extend(
                    item.get(
                        "reason",
                        "The proposed version conflicts with a dependency constraint.",
                    )
                    for item in upgrade_impact["affected_dependencies"]
                )

            elif upgrade_impact["status"] == "requires_review":
                upgrade_status = "review_required"

                block_reasons.extend(
                    item.get(
                        "reason",
                        "Manual review is required for this dependency.",
                    )
                    for item in upgrade_impact["review_required"]
                )

            elif upgrade_impact["status"] == "compatible":
                upgrade_status = "ready"
                requires_manual_review = False

            candidates.append({
                **release,
                "upgrade_status": upgrade_status,
                "requires_manual_review": requires_manual_review,
                "block_reasons": block_reasons,
                "constraint_satisfied": constraint_satisfied,
                "requires_constraint_change": (
                    constraint_satisfied is False
                ),
                "python_compatible": python_compatible,
                "environment_compatible": environment_compatible,
                "upgrade_impact": upgrade_impact,
                "artifact_status": artifact_status,
                "compatible_wheels": compatible_wheels,
                "incompatible_wheels": incompatible_wheels,
                "source_distributions": source_distributions,
                "artifact_results": artifact_results,
            })

        # Sort newest versions first.
        candidates.sort(
            key=lambda item: Version(item["version"]),
            reverse=True,
        )

        # Classify candidates using combined compatibility.
        compatibility_key = (
            "environment_compatible"
            if target_environment is not None
            else "python_compatible"
        )

        compatible_candidates = [
            item
            for item in candidates
            if item[compatibility_key] is True
        ]

        incompatible_candidates = [
            item
            for item in candidates
            if item[compatibility_key] is False
        ]

        unknown_compatibility_candidates = [
            item
            for item in candidates
            if item[compatibility_key] is None
        ]

        # Determine the overall planning status.
        # Unknown compatibility is reported separately above; it must not
        # overwrite the dependency/lockfile planning classification.
        if not candidates:
            status = "up_to_date"

        elif (
            target_python_version
            and all(
                item["python_compatible"] is False
                for item in candidates
            )
        ):
            status = "incompatible_python"

        elif (
            target_environment is not None
            and all(
                item["environment_compatible"] is False
                for item in candidates
            )
        ):
            status = "incompatible_environment"

        elif is_lockfile:
            status = "review_required"

        elif constraint is not None and all(
            item["constraint_satisfied"] is False
            for item in candidates
        ):
            status = "constraint_change_required"

        else:
            status = "candidates_found"

        return {
            "package": dependency.package_name,
            "dependency_file_id": getattr(
                dependency,
                "dependency_file_id",
                getattr(dependency.dependency_file, "id", None),
            ),
            "dependency_file_path": getattr(
                dependency.dependency_file,
                "path",
                None,
            ),
            "current_version": str(current),
            "status": status,
            "constraint": dependency.version_specifier,
            "target_python_version": target_python_version,
            "python_version_source": python_version_source,
            "python_detection_error": python_detection_error,
            "compatible_candidates": compatible_candidates,
            "incompatible_candidates": incompatible_candidates,
            "unknown_compatibility_candidates": (
                unknown_compatibility_candidates
            ),
            "candidates": candidates,
        }
