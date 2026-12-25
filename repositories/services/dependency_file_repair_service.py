
from packaging.requirements import Requirement, InvalidRequirement
from packaging.utils import canonicalize_name
from packaging.version import InvalidVersion, Version

from repositories.services.constraint_approval_service import (
    ConstraintApprovalService,
)


class DependencyFileRepairService:

    @staticmethod
    def update_requirements_file(
        content: str,
        package_name: str,
        proposed_version: str,
        repository_id: int,
    ) -> dict:

        if not isinstance(content, str):
            raise ValueError("File content must be a string.")

        if not isinstance(package_name, str) or not package_name.strip():
            raise ValueError("Package name is required.")

        try:
            proposed = Version(proposed_version)
        except (InvalidVersion, TypeError) as exc:
            raise ValueError("Proposed version is invalid.") from exc

        target_name = canonicalize_name(package_name)
        lines = content.splitlines(keepends=True)
        matching_lines = []

        for index, raw_line in enumerate(lines):
            stripped = raw_line.strip()

            if not stripped or stripped.startswith("#"):
                continue

            if stripped.startswith(("-", "--")):
                continue

            requirement_text = stripped.split("#", 1)[0].strip()

            try:
                requirement = Requirement(requirement_text)
            except InvalidRequirement as exc:
                raise ValueError(
                    f"Unsupported requirement on line {index + 1}."
                ) from exc

            if canonicalize_name(requirement.name) == target_name:
                matching_lines.append((index, raw_line, requirement))

        if len(matching_lines) != 1:
            raise ValueError(
                "Expected exactly one matching package declaration."
            )

        index, raw_line, requirement = matching_lines[0]

        if requirement.url:
            raise ValueError(
                "Direct URL requirements cannot be modified automatically."
            )

        current_constraint = str(requirement.specifier)

        ConstraintApprovalService.verify_approved_proposal(
            repository_id=repository_id,
            package_name=requirement.name,
            current_constraint=current_constraint,
            proposed_version=str(proposed),
            source_content=content,
        )

        extras = (
            f"[{','.join(sorted(requirement.extras))}]"
            if requirement.extras else ""
        )

        marker = ""
        if ";" in requirement_text:
            marker = ";" + requirement_text.split(";", 1)[1]

        newline = (
            "\r\n" if raw_line.endswith("\r\n")
            else "\n" if raw_line.endswith("\n")
            else ""
        )

        comment = ""
        if "#" in raw_line:
            comment = " #" + raw_line.split("#", 1)[1].rstrip("\r\n")

        updated_line = (
            f"{requirement.name}{extras}=={proposed}{marker}"
            f"{comment}{newline}"
        )

        updated_lines = lines.copy()
        updated_lines[index] = updated_line

        return {
            "package": requirement.name,
            "old_requirement": raw_line.rstrip("\r\n"),
            "new_requirement": updated_line.rstrip("\r\n"),
            "updated_content": "".join(updated_lines),
            "repository_modified": False,
        }
