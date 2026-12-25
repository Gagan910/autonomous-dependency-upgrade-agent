from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.version import InvalidVersion, Version


class ConstraintChangeService:
    """
    Generates proposed dependency constraint changes
    without modifying repository files.
    """

    def propose_constraint_change(
        self,
        package_name,
        current_constraint,
        proposed_version,
    ):
        if not isinstance(package_name, str) or not package_name.strip():
            raise ValueError("Package name is required.")

        try:
            proposed = Version(proposed_version)
        except (InvalidVersion, TypeError) as exc:
            raise ValueError("Proposed version is invalid.") from exc

        current_constraint = current_constraint or ""

        try:
            SpecifierSet(current_constraint)
        except InvalidSpecifier as exc:
            raise ValueError("Current constraint is invalid.") from exc

        proposed_constraint = f"=={proposed}"

        return {
            "package": package_name,
            "current_constraint": current_constraint,
            "proposed_constraint": proposed_constraint,
            "proposed_version": str(proposed),
            "requires_approval": True,
            "approved": False,
            "repository_modified": False,
        }