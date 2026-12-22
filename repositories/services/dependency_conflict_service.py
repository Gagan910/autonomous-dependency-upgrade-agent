
from itertools import combinations

from packaging.markers import InvalidMarker, Marker
from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.utils import canonicalize_name
from packaging.version import InvalidVersion, Version


class DependencyConflictService:


    @staticmethod
    def _candidate_versions(specifiers):
        candidates = {
            Version("0"),
            Version("1"),
        }

        for specifier_set in specifiers:
            for item in specifier_set:
                raw_version = item.version.rstrip(".*")

                try:
                    version = Version(raw_version)
                except InvalidVersion:
                    continue

                candidates.add(version)

                release = list(version.release)

                # Include a nearby patch version.
                candidates.add(
                    Version(".".join(map(str, release + [1])))
                )

                for index in range(len(release)):
                    modified = release.copy()
                    modified[index] += 1
                    candidates.add(
                        Version(".".join(map(str, modified)))
                    )

        return sorted(candidates)


    
    @classmethod
    def _check_constraint_intersection(cls, specifiers):
        """Conservative PEP 440 constraint intersection analysis."""

        candidates = cls._candidate_versions(specifiers)

        # A shared candidate proves compatibility.
        for candidate in candidates:
            if all(
                specifier.contains(candidate, prereleases=True)
                for specifier in specifiers
            ):
                return "compatible"

        # Different exact pins cannot overlap.
        exact_versions = []

        for specifier_set in specifiers:
            for item in specifier_set:
                if item.operator == "==" and "*" not in item.version:
                    try:
                        exact_versions.append(Version(item.version))
                    except InvalidVersion:
                        return "unknown"

        if exact_versions:
            if len(set(exact_versions)) > 1:
                return "conflict"

            exact = exact_versions[0]

            if all(
                specifier.contains(exact, prereleases=True)
                for specifier in specifiers
            ):
                return "compatible"

            return "conflict"

        # Analyze simple lower and upper bounds.
        lower_bound = None
        lower_inclusive = True
        upper_bound = None
        upper_inclusive = True

        for specifier_set in specifiers:
            for item in specifier_set:
                if item.operator not in {">", ">=", "<", "<="}:
                    continue

                try:
                    version = Version(item.version)
                except InvalidVersion:
                    return "unknown"

                if item.operator in {">", ">="}:
                    inclusive = item.operator == ">="

                    if (
                        lower_bound is None
                        or version > lower_bound
                        or (
                            version == lower_bound
                            and not inclusive
                        )
                    ):
                        lower_bound = version
                        lower_inclusive = inclusive

                else:
                    inclusive = item.operator == "<="

                    if (
                        upper_bound is None
                        or version < upper_bound
                        or (
                            version == upper_bound
                            and not inclusive
                        )
                    ):
                        upper_bound = version
                        upper_inclusive = inclusive

        if lower_bound is not None and upper_bound is not None:
            if lower_bound > upper_bound:
                return "conflict"

            if lower_bound == upper_bound:
                if not (lower_inclusive and upper_inclusive):
                    return "conflict"

                return "compatible"

        # Handle exact wildcard exclusions against simple bounds.
        for specifier_set in specifiers:
            for item in specifier_set:
                if item.operator != "==" or "*" not in item.version:
                    continue

                try:
                    prefix = Version(item.version.rstrip(".*"))
                except InvalidVersion:
                    return "unknown"

                release = list(prefix.release)
                release[-1] += 1
                wildcard_upper = Version(".".join(map(str, release)))

                if (
                    lower_bound is not None
                    and lower_bound >= wildcard_upper
                ):
                    return "conflict"

                if (
                    upper_bound is not None
                    and upper_bound <= prefix
                ):
                    return "conflict"

        return "unknown"


    @staticmethod
    def _markers_can_overlap(first_marker, second_marker):
        """
        Determine whether two environment markers can overlap.

        Uses representative Python environments for common
        Python-version and operating-system conditions.
        """

        if not first_marker and not second_marker:
            return True

        try:
            first = Marker(first_marker) if first_marker else None
            second = Marker(second_marker) if second_marker else None
        except InvalidMarker:
            return None

        environments = []

        for major, minor in [
            (3, 9),
            (3, 10),
            (3, 11),
            (3, 12),
            (3, 13),
            (3, 14),
        ]:
            for system in ["Windows", "Linux", "Darwin"]:
                environments.append({
                    "python_version": f"{major}.{minor}",
                    "python_full_version": f"{major}.{minor}.0",
                    "os_name": (
                        "nt" if system == "Windows" else "posix"
                    ),
                    "sys_platform": {
                        "Windows": "win32",
                        "Linux": "linux",
                        "Darwin": "darwin",
                    }[system],
                    "platform_system": system,
                    "platform_machine": "x86_64",
                    "platform_python_implementation": "CPython",
                    "implementation_name": "cpython",
                    "implementation_version": f"{major}.{minor}.0",
                    "extra": "",
                })

        for environment in environments:
            try:
                first_matches = (
                    first.evaluate(environment) if first else True
                )
                second_matches = (
                    second.evaluate(environment) if second else True
                )
            except Exception:
                return None

            if first_matches and second_matches:
                return True

        return False

    @classmethod
    def analyze_dependencies(cls, dependencies):

        grouped_dependencies = {}

        for dependency in dependencies:
            if dependency.get("error"):
                continue

            if not dependency.get("is_applicable", True):
                continue

            name = dependency.get("name")

            if not name:
                continue

            normalized_name = canonicalize_name(name)

            grouped_dependencies.setdefault(
                normalized_name,
                [],
            ).append(dependency)

        conflicts = []
        review_required = []
        analyzed_packages = []

        for package_name, package_dependencies in (
            grouped_dependencies.items()
        ):
            constraints = []
            invalid_constraints = []

            for dependency in package_dependencies:
                raw_constraint = dependency.get(
                    "version_specifier",
                    "",
                )

                try:
                    specifier = SpecifierSet(raw_constraint)
                except InvalidSpecifier:
                    invalid_constraints.append({
                        "group": dependency.get("group"),
                        "specifier": raw_constraint,
                    })
                    continue

                constraints.append({
                    "group": dependency.get("group"),
                    "specifier": raw_constraint,
                    "marker": dependency.get("marker"),
                    "specifier_set": specifier,
                })

            proven_conflicts = []
            uncertain_pairs = []

            for first, second in combinations(constraints, 2):
                first_marker = first.get("marker")
                second_marker = second.get("marker")

                # Different marker expressions are not automatically
                # mutually exclusive. Their overlap needs review.
                marker_overlap = cls._markers_can_overlap(
                    first_marker,
                    second_marker,
                )

                if marker_overlap is False:
                    # No shared environment: no conflict.
                    continue

                if first_marker != second_marker and (
                    first_marker or second_marker
                ):
                    # Overlap exists, but marker compatibility is not
                    # fully established across every supported environment.
                    result = "unknown"

                elif marker_overlap is None:
                    result = "unknown"

                else:
                    result = cls._check_constraint_intersection([
                        first["specifier_set"],
                        second["specifier_set"],
                    ])

                pair = [
                    {
                        "group": first["group"],
                        "specifier": first["specifier"],
                    },
                    {
                        "group": second["group"],
                        "specifier": second["specifier"],
                    },
                ]

                if result == "conflict":
                    proven_conflicts.append(pair)

                elif result == "unknown":
                    uncertain_pairs.append(pair)

            if invalid_constraints:
                status = "invalid_constraint"

            elif proven_conflicts:
                status = "conflict"

            elif uncertain_pairs:
                status = "requires_review"

            else:
                status = "compatible"

            if proven_conflicts:
                conflicts.append({
                    "package": package_name,
                    "status": "conflict",
                    "constraints": proven_conflicts,
                    "reason": (
                        "The specified version ranges have no "
                        "common version."
                    ),
                })

            if uncertain_pairs or invalid_constraints:
                review_required.append({
                    "package": package_name,
                    "status": "requires_review",
                    "constraints": uncertain_pairs,
                    "invalid_constraints": invalid_constraints,
                    "reason": (
                        "The constraints require additional "
                        "analysis before compatibility can be confirmed."
                    ),
                })

            analyzed_packages.append({
                "package": package_name,
                "constraint_count": len(package_dependencies),
                "status": status,
            })

        return {
            "total_packages_analyzed": len(analyzed_packages),
            "total_conflicts": len(conflicts),
            "total_review_required": len(review_required),
            "conflicts": conflicts,
            "review_required": review_required,
            "packages": analyzed_packages,
        }
