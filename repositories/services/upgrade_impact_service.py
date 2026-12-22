
from packaging.markers import InvalidMarker, Marker, default_environment
from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.utils import canonicalize_name
from packaging.version import InvalidVersion, Version


class UpgradeImpactService:

    @staticmethod
    def _evaluate_marker(marker, target_environment=None):
        """
        Evaluate a dependency marker against a known environment.

        Without an explicit target environment, marker applicability
        cannot be established safely.
        """
        if not marker:
            return True

        if target_environment is None:
            return None

        try:
            parsed_marker = Marker(marker)

            environment = default_environment()
            environment.update(target_environment)

            return parsed_marker.evaluate(environment)

        except (InvalidMarker, KeyError, TypeError, ValueError):
            return None

    def analyze_upgrade_impact(
        self,
        dependencies,
        package_name,
        proposed_version,
        target_environment=None,
    ):
        """
        Evaluate the impact of upgrading one package version
        against the dependency constraints in a repository.
        """

        if not package_name:
            raise ValueError("Package name is required.")

        try:
            normalized_name = canonicalize_name(package_name)
            proposed = Version(proposed_version)
        except (InvalidVersion, TypeError, ValueError) as exc:
            raise ValueError(
                "Package name or proposed version is invalid."
            ) from exc

        if target_environment is not None:
            if not isinstance(target_environment, dict):
                raise ValueError(
                    "Target environment must be a dictionary."
                )

        affected_dependencies = []
        review_required = []

        for dependency in dependencies:
            if dependency.get("error"):
                continue

            if not dependency.get("is_applicable", True):
                continue

            name = dependency.get("name")

            if not name:
                continue

            if canonicalize_name(name) != normalized_name:
                continue

            marker_result = self._evaluate_marker(
                dependency.get("marker"),
                target_environment,
            )

            if marker_result is False:
                continue

            raw_constraint = dependency.get(
                "version_specifier",
                "",
            )

            try:
                constraint = SpecifierSet(raw_constraint)
            except InvalidSpecifier:
                review_required.append({
                    "package": normalized_name,
                    "group": dependency.get("group"),
                    "specifier": raw_constraint,
                    "reason": "Invalid dependency constraint.",
                })
                continue

            constraint_satisfied = constraint.contains(
                proposed,
                prereleases=True,
            )

            if marker_result is None:
                if not constraint_satisfied:
                    review_required.append({
                        "package": normalized_name,
                        "group": dependency.get("group"),
                        "specifier": raw_constraint,
                        "proposed_version": str(proposed),
                        "reason": (
                            "The dependency marker could not be "
                            "evaluated for the target environment."
                        ),
                    })
                continue

            if not constraint_satisfied:
                affected_dependencies.append({
                    "package": normalized_name,
                    "group": dependency.get("group"),
                    "specifier": raw_constraint,
                    "proposed_version": str(proposed),
                    "reason": (
                        "The proposed version violates this "
                        "dependency constraint."
                    ),
                })

        if affected_dependencies:
            status = "conflict"
        elif review_required:
            status = "requires_review"
        else:
            status = "compatible"

        return {
            "package": normalized_name,
            "proposed_version": str(proposed),
            "status": status,
            "total_affected": len(affected_dependencies),
            "total_review_required": len(review_required),
            "affected_dependencies": affected_dependencies,
            "review_required": review_required,
        }
