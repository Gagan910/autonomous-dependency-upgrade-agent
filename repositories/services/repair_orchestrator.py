
import requests
from urllib.parse import quote
from repositories.services.constraint_approval_service import (
    ConstraintApprovalService,
)

from repositories.services.github_service import GitHubService
from repositories.services.dependency_file_repair_service import (
    DependencyFileRepairService,
)
from repositories.services.upgrade_validation_service import (
    UpgradeValidationService,
)
from repositories.services.constraint_approval_service import (
    ConstraintApprovalService,
)

class RepairOrchestrator:

    @staticmethod
    def verify_file_unchanged(
        owner: str,
        repo: str,
        branch: str,
        file_path: str,
        original_sha: str,
    ) -> bool:

        if not original_sha:
            raise ValueError("Original file SHA is required.")

        current_metadata = GitHubService.get_file_metadata(
            owner=owner,
            repo=repo,
            path=file_path,
            branch=branch,
        )

        current_sha = current_metadata.get("sha")

        if not current_sha:
            raise ValueError("Unable to verify current GitHub file SHA.")

        if current_sha != original_sha:
            raise ValueError(
                "Dependency file changed after repair preparation."
            )

        return True

    @staticmethod
    def reconcile_github_write(
        owner: str,
        repo: str,
        branch: str,
        file_path: str,
        original_sha: str,
        updated_content: str,
    ) -> bool:

        current_metadata = GitHubService.get_file_metadata(
            owner=owner,
            repo=repo,
            path=file_path,
            branch=branch,
        )

        if current_metadata["sha"] == original_sha:
            return False

        current_content = GitHubService.get_file_content(
            owner=owner,
            repo=repo,
            path=file_path,
            branch=branch,
        )

        if current_content != updated_content:
            return None

        return GitHubService.get_latest_file_commit(
            owner=owner,
            repo=repo,
            path=file_path,
            branch=branch,
            expected_file_sha=current_metadata["sha"],
        )

    @staticmethod
    def commit_repair(
        repair_result: dict,
        validation_result: dict,
    ) -> dict:

        if not validation_result.get("success"):
            raise ValueError(
                "Repair cannot be committed because validation failed."
            )

        required_fields = [
            "repository",
            "branch",
            "file_path",
            "original_sha",
            "updated_content",
        ]

        if not all(repair_result.get(field) for field in required_fields):
            raise ValueError(
                "Repair result is missing required information."
            )

        if repair_result.get("status") != "validated":
            raise ValueError(
                "Only validated repairs can be committed."
            )

        owner, repo = repair_result["repository"].split("/", 1)

        RepairOrchestrator.verify_file_unchanged(
            owner=owner,
            repo=repo,
            branch=repair_result["branch"],
            file_path=repair_result["file_path"],
            original_sha=repair_result["original_sha"],
        )

        try:
            github_result = GitHubService.update_file(
                owner=owner,
                repo=repo,
                path=repair_result["file_path"],
                branch=repair_result["branch"],
                content=repair_result["updated_content"],
                sha=repair_result["original_sha"],
                commit_message=(
                    f"Upgrade {repair_result['package']} dependency to "
                    f"{repair_result['new_requirement']}"
                ),
            )

        except (
            requests.exceptions.Timeout,
            requests.exceptions.ConnectionError,
        ) as exc:
            try:
                reconciled = RepairOrchestrator.reconcile_github_write(
                    owner=owner,
                    repo=repo,
                    branch=repair_result["branch"],
                    file_path=repair_result["file_path"],
                    original_sha=repair_result["original_sha"],
                    updated_content=repair_result["updated_content"],
                )
            except Exception as reconciliation_error:
                raise RuntimeError(
                    "GitHub write outcome is uncertain. "
                    "Remote state could not be verified; do not retry automatically."
                ) from reconciliation_error

            if not reconciled:
                raise RuntimeError(
                    "GitHub write outcome is uncertain. "
                    "The intended content was not found; do not retry automatically."
                ) from exc

            github_result = {
                "path": repair_result["file_path"],
                "file_sha": None,
                "commit_sha": reconciled["commit_sha"],
                "commit_url": reconciled["commit_url"],
            }

        repair_result["status"] = "committed"
        repair_result["repository_modified"] = True

        return {
            "status": "committed",
            "repository_modified": True,
            "file_path": repair_result["file_path"],
            "commit_sha": github_result["commit_sha"],
            "commit_url": github_result["commit_url"],
        }

    @staticmethod
    def validate_repair(
        updated_content: str,
        python_version: str = None,
    ) -> dict:

        validation_service = UpgradeValidationService()
        workspace = validation_service.create_workspace()

        try:
            requirements_path = (
                workspace["workspace_path"] / "requirements.txt"
            )

            requirements_path.write_text(
                updated_content,
                encoding="utf-8",
            )

            resolution_result = (
                validation_service.dependency_resolution_service
                .resolve_requirements_file(
                    requirements_path=requirements_path,
                    wheelhouse_path=workspace["wheelhouse_path"],
                    python_version=python_version,
                )
            )

            if not resolution_result["success"]:
                return {
                    "success": False,
                    "stage": "resolution",
                    "resolution": resolution_result,
                    "validation": None,
                    "repair_status": "validation_failed",
                }

            validation_result = (
                validation_service.validate_resolved_dependency_set(
                    resolution_result,
                    workspace["workspace_path"],
                    python_version=python_version,
                )
            )

            return {
                "success": validation_result["success"],
                "stage": validation_result["stage"],
                "resolution": resolution_result,
                "validation": validation_result,
                "repair_status": (
                    "validated"
                    if validation_result["success"]
                    else "validation_failed"
                ),
            }

        finally:
            validation_service.cleanup_workspace(
                workspace["workspace_path"]
            )

    @staticmethod
    def validate_prepared_repair(
        repair_result: dict,
        python_version: str = None,
    ) -> dict:

        if repair_result.get("status") != "prepared":
            raise ValueError(
                "Only prepared repairs can be validated."
            )

        validation_result = RepairOrchestrator.validate_repair(
            updated_content=repair_result["updated_content"],
            python_version=python_version,
        )

        repair_result["status"] = validation_result["repair_status"]

        return {
            "repair": repair_result,
            "validation": validation_result,
        }

    @staticmethod
    def verify_repair_approval(
        repository_id: int,
        package_name: str,
        current_constraint: str,
        proposed_version: str,
        source_content: str,
    ) -> dict:

        approval = ConstraintApprovalService.verify_approved_proposal(
            repository_id=repository_id,
            package_name=package_name,
            current_constraint=current_constraint,
            proposed_version=proposed_version,
            source_content=source_content,
        )

        return {
            "approved": True,
            "approval_id": approval.id,
            "package_name": approval.package_name,
            "proposed_version": approval.proposed_version,
        }

    @staticmethod
    def prepare_repair(
        owner: str,
        repo: str,
        branch: str,
        file_path: str,
        package_name: str,
        proposed_version: str,
        repository_id: int,
    ) -> dict:

        metadata = GitHubService.get_file_metadata(
            owner=owner,
            repo=repo,
            path=file_path,
            branch=branch,
        )

        download_url = (
            f"https://raw.githubusercontent.com/"
            f"{owner}/{repo}/{branch}/{file_path}"
        )

        source_content = GitHubService.download_dependency_file(
            download_url
        )

        repair_result = (
            DependencyFileRepairService.update_requirements_file(
                content=source_content,
                package_name=package_name,
                proposed_version=proposed_version,
                repository_id=repository_id,
            )
        )

        approval_result = {
            "approved": True,
            "package": repair_result["package"],
            "proposed_version": proposed_version,
        }

        return {
            "repository": f"{owner}/{repo}",
            "branch": branch,
            "file_path": file_path,
            "original_sha": metadata["sha"],
            "package": repair_result["package"],
            "old_requirement": repair_result["old_requirement"],
            "new_requirement": repair_result["new_requirement"],
            "original_content": source_content,
            "updated_content": repair_result["updated_content"],
            "status": "prepared",
            "approval": approval_result,
            "repository_modified": False,
        }


    @staticmethod
    def execute_repair(
        owner: str,
        repo: str,
        branch: str,
        file_path: str,
        package_name: str,
        proposed_version: str,
        repository_id: int,
        python_version: str = None,
    ) -> dict:

        repair_result = RepairOrchestrator.prepare_repair(
            owner=owner,
            repo=repo,
            branch=branch,
            file_path=file_path,
            package_name=package_name,
            proposed_version=proposed_version,
            repository_id=repository_id,
        )

        workflow_result = RepairOrchestrator.validate_prepared_repair(
            repair_result=repair_result,
            python_version=python_version,
        )

        repair_result = workflow_result["repair"]
        validation_result = workflow_result["validation"]

        if not validation_result["success"]:
            return {
                "status": "validation_failed",
                "repository_modified": False,
                "repair": repair_result,
                "validation": validation_result,
            }

        commit_result = RepairOrchestrator.commit_repair(
            repair_result=repair_result,
            validation_result=validation_result,
        )

        return {
            "status": commit_result["status"],
            "repository_modified": commit_result["repository_modified"],
            "repair": repair_result,
            "validation": validation_result,
            "commit": commit_result,
        }