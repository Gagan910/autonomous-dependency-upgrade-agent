
import tomllib

from packaging.requirements import Requirement, InvalidRequirement

from packaging.markers import Marker, default_environment
from packaging.utils import canonicalize_name

class DependencyParser:

    @staticmethod
    def _parse_requirement_list(
        requirement_strings: list[str],
        source: str,
        group: str,
    ) -> list[dict]:

        dependencies = []

        for raw_requirement in requirement_strings:

            try:
                requirement = Requirement(raw_requirement)
                exact_version = None

                specifier_parts = list(requirement.specifier)

                if len(specifier_parts) == 1:
                    specifier = specifier_parts[0]

                    if specifier.operator == "==":
                        exact_version = specifier.version

                dependencies.append({
                    "name": requirement.name,
                    "version_specifier": str(requirement.specifier),
                    "exact_version": exact_version,
                    "extras": sorted(requirement.extras),
                    "marker": (
                        str(requirement.marker)
                        if requirement.marker else None
                    ),
                    "is_applicable": (
                        requirement.marker.evaluate(default_environment())
                        if requirement.marker else True
                    ),
                    "source": source,
                    "group": group,
                })

            except InvalidRequirement as error:

                dependencies.append({
                    "raw_requirement": raw_requirement,
                    "error": str(error),
                    "source": source,
                    "group": group,
                })

        return dependencies

    @staticmethod
    def parse_requirements(content: str) -> list[dict]:

        dependencies = []

        for raw_line in content.splitlines():

            line = raw_line.strip()

            if not line or line.startswith("#"):
                continue

            if line.startswith((
                "-e ",
                "--editable ",
                "-r ",
                "--requirement ",
            )):
                continue

            parsed = DependencyParser._parse_requirement_list(
                [line],
                source="requirements.txt",
                group="runtime",
            )

            dependencies.extend(parsed)

        return dependencies

    @staticmethod
    def parse_pyproject(content: str) -> list[dict]:

        data = tomllib.loads(content)

        dependencies = []
        project = data.get("project", {})

        # Runtime dependencies
        runtime_dependencies = project.get("dependencies", [])

        dependencies.extend(
            DependencyParser._parse_requirement_list(
                runtime_dependencies,
                source="pyproject.toml",
                group="runtime",
            )
        )

        # Optional dependency groups
        optional_dependencies = project.get(
            "optional-dependencies",
            {},
        )

        for group_name, requirements in optional_dependencies.items():

            dependencies.extend(
                DependencyParser._parse_requirement_list(
                    requirements,
                    source="pyproject.toml",
                    group=f"optional:{group_name}",
                )
            )

        # Build-system dependencies
        build_system = data.get("build-system", {})
        build_dependencies = build_system.get("requires", [])

        dependencies.extend(
            DependencyParser._parse_requirement_list(
                build_dependencies,
                source="pyproject.toml",
                group="build-system",
            )
        )

        return dependencies



    @staticmethod
    def parse_poetry_lock(content: str) -> list[dict]:

        data = tomllib.loads(content)

        dependencies = []

        for package in data.get("package", []):

            name = package.get("name")
            version = package.get("version")

            if not name or not version:
                continue

            # Modern Poetry lockfiles use the groups field.
            groups = package.get("groups")

            # Support older lockfiles using category.
            if not groups:
                category = package.get("category")

                if category == "main":
                    groups = ["main"]
                elif category == "dev":
                    groups = ["dev"]
                else:
                    groups = ["unknown"]

            # Preserve each group independently.
            for group_name in groups:

                if group_name == "main":
                    dependency_group = "runtime"

                elif group_name == "dev":
                    dependency_group = "development"

                elif group_name == "unknown":
                    dependency_group = "unknown"

                else:
                    dependency_group = f"optional:{group_name}"

                dependencies.append({
                    "name": name,
                    "version_specifier": f"=={version}",
                    "exact_version": version,
                    "extras": [],
                    "marker": None,
                    "is_applicable": True,
                    "source": "poetry.lock",
                    "group": dependency_group,
                })

        return dependencies
    
    @staticmethod
    def parse_uv_lock(content: str) -> list[dict]:
        data = tomllib.loads(content)
        packages = data.get("package", [])
        dependencies = []

        environment = default_environment()

        def normalize_name(name: str) -> str:
            return str(canonicalize_name(name))

        def marker_applies(marker: str | None) -> bool:
            if not marker:
                return True

            return Marker(marker).evaluate(environment)

        def combine_markers(
            parent_marker: str | None,
            child_marker: str | None,
        ) -> str | None:
            if parent_marker and child_marker:
                return f"({parent_marker}) and ({child_marker})"

            return parent_marker or child_marker

        def resolution_applies(markers: list[str]) -> bool:
            if not markers:
                return True

            return any(
                marker_applies(marker)
                for marker in markers
            )

        packages_by_name = {}

        for package in packages:
            name = package.get("name")
            version = package.get("version")

            if not name or not version:
                continue

            packages_by_name.setdefault(
                normalize_name(name), []
            ).append(package)

        def find_locked_package(reference: dict) -> list[dict]:
            candidates = packages_by_name.get(
                normalize_name(reference["name"]), []
            )

            matched = []

            for candidate in candidates:
                if (
                    reference.get("version")
                    and candidate.get("version") != reference["version"]
                ):
                    continue

                if (
                    reference.get("source")
                    and candidate.get("source", {}) != reference["source"]
                ):
                    continue

                matched.append(candidate)

            return matched

        def add_package(
            package: dict,
            group: str,
            marker: str | None,
            parent_applicable: bool,
        ) -> None:

            resolution_markers = package.get(
                "resolution-markers", []
            )

            is_applicable = (
                parent_applicable
                and marker_applies(marker)
                and resolution_applies(resolution_markers)
            )

            dependencies.append({
                "name": package["name"],
                "version_specifier": f"=={package['version']}",
                "exact_version": package["version"],
                "extras": [],
                "marker": marker,
                "is_applicable": is_applicable,
                "resolution_markers": resolution_markers,
                "lock_source": package.get("source", {}),
                "source": "uv.lock",
                "group": group,
            })

        root_packages = [
            package
            for package in packages
            if package.get("source", {}).get("editable") == "."
        ]

        visited = set()

        def traverse(
            reference: dict,
            group: str,
            parent_marker: str | None = None,
            parent_applicable: bool = True,
        ) -> None:

            marker = combine_markers(
                parent_marker,
                reference.get("marker"),
            )

            for package in find_locked_package(reference):

                resolution_markers = package.get(
                    "resolution-markers", []
                )

                package_applicable = (
                    parent_applicable
                    and marker_applies(marker)
                    and resolution_applies(resolution_markers)
                )

                identity = (
                    normalize_name(package["name"]),
                    package["version"],
                    str(package.get("source", {})),
                    group,
                    marker or "",
                )

                if identity in visited:
                    continue

                visited.add(identity)

                add_package(
                    package,
                    group,
                    marker,
                    parent_applicable,
                )

                for child in package.get("dependencies", []):
                    traverse(
                        child,
                        group,
                        marker,
                        package_applicable,
                    )

        for root in root_packages:

            for reference in root.get("dependencies", []):
                traverse(reference, "runtime")

            for group_name, references in root.get(
                "dev-dependencies", {}
            ).items():

                for reference in references:
                    traverse(
                        reference,
                        f"development:{group_name}",
                    )

        root_package_ids = {
            (
                normalize_name(package["name"]),
                package["version"],
                str(package.get("source", {})),
            )
            for package in root_packages
        }

        known_packages = {
            (
                normalize_name(item["name"]),
                item["exact_version"],
                str(item["lock_source"]),
            )
            for item in dependencies
        }

        for package in packages:

            name = package.get("name")
            version = package.get("version")

            if not name or not version:
                continue

            identity = (
                normalize_name(name),
                version,
                str(package.get("source", {})),
            )

            if identity in root_package_ids:
                continue

            if identity not in known_packages:
                add_package(
                    package,
                    "unknown",
                    None,
                    True,
                )
                known_packages.add(identity)

        return dependencies
