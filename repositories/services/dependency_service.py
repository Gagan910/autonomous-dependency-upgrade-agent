
from django.db import transaction

from repositories.models import Dependency, DependencyFile
from repositories.services.dependency_parser import DependencyParser
from repositories.services.github_service import GitHubService


class DependencyService:

    @staticmethod
    def parse_and_save(dependency_file: DependencyFile) -> list[Dependency]:

        content = GitHubService.download_dependency_file(
            dependency_file.download_url
        )

        if dependency_file.file_type == "requirements.txt":

            parsed_dependencies = DependencyParser.parse_requirements(
                content
            )

        elif dependency_file.file_type == "pyproject.toml":

            parsed_dependencies = DependencyParser.parse_pyproject(
                content
            )
            
        elif dependency_file.file_type == "poetry.lock":

            parsed_dependencies = DependencyParser.parse_poetry_lock(
                content
            )

        else:
            raise ValueError(
                f"Unsupported dependency file type: "
                f"{dependency_file.file_type}"
            )

        # Reject incomplete or malformed parsing.
        errors = [
            item for item in parsed_dependencies
            if "error" in item
        ]

        if errors:
            raise ValueError(
                f"Parsing failed for {len(errors)} declaration(s). "
                "Existing dependency records were not modified."
            )

        # Build the identity set before touching the database.
        incoming = {}

        for item in parsed_dependencies:

            identity = (
                item["name"].strip().lower(),
                item.get("group", "runtime"),
                item.get("marker") or "",
            )

            if identity in incoming:
                raise ValueError(
                    f"Duplicate dependency identity: {identity}"
                )

            incoming[identity] = item

        saved_dependencies = []

        with transaction.atomic():

            existing_dependencies = list(
                Dependency.objects.select_for_update().filter(
                    dependency_file=dependency_file
                )
            )

            existing_by_identity = {
                (
                    dependency.package_name.strip().lower(),
                    dependency.dependency_group,
                    dependency.marker,
                ): dependency
                for dependency in existing_dependencies
            }

            for identity, item in incoming.items():

                dependency = existing_by_identity.get(identity)

                if dependency is None:

                    dependency = Dependency(
                        dependency_file=dependency_file,
                        package_name=item["name"],
                        dependency_group=item.get("group", "runtime"),
                        marker=item.get("marker") or "",
                        version_specifier=item["version_specifier"],
                        declared_version=(
                            item.get("exact_version") or ""
                            if dependency_file.file_type != "poetry.lock"
                            else ""
                        ),
                        resolved_version=(
                            item.get("exact_version", "")
                            if dependency_file.file_type == "poetry.lock"
                            else ""
                        ),
                        extras=item["extras"],
                        is_applicable=item["is_applicable"],
                    )

                else:

                    dependency.package_name = item["name"]
                    dependency.version_specifier = item["version_specifier"]
                    if dependency_file.file_type == "poetry.lock":
                        dependency.resolved_version = item.get("exact_version") or ""
                    else:
                        dependency.declared_version = item.get("exact_version") or ""
                    dependency.extras = item["extras"]
                    dependency.is_applicable = item["is_applicable"]

                dependency.save()

                saved_dependencies.append(dependency)

            # Delete records whose complete identities disappeared.
            stale_ids = [
                dependency.id
                for identity, dependency in existing_by_identity.items()
                if identity not in incoming
            ]

            if stale_ids:
                Dependency.objects.filter(
                    id__in=stale_ids
                ).delete()

        return saved_dependencies
