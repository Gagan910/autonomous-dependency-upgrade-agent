
import tomllib

from packaging.requirements import Requirement, InvalidRequirement
from packaging.markers import default_environment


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
