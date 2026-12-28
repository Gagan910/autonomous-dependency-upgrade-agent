from repositories.services.upgrade_validation_service import (
    UpgradeValidationService,
)

from repositories.services.upgrade_approval_service import (
    UpgradeApprovalService,
)

from repositories.services.upgrade_planner_service import (
    UpgradePlannerService,
)

from repositories.services.dependency_conflict_service import (
    DependencyConflictService,
)

from repositories.agents.state import DependencyAgentState
from repositories.services.constraint_change_service import ConstraintChangeService

from repositories.models import (
    Repository,
    Dependency,
    DependencyVulnerability,
)
from django.core.exceptions import ObjectDoesNotExist
from repositories.models import ConstraintChangeApproval

from repositories.models import (
    Repository,
    Dependency,
    DependencyFile,
    DependencyVulnerability,
    ConstraintChangeApproval,
)

from repositories.services.github_service import GitHubService

from repositories.services.constraint_approval_service import (
    ConstraintApprovalService,
)

from repositories.services.dynamic_upgrade_planning_service import (
    DynamicUpgradePlanningService,
)

def validate_repository_input(
    state: DependencyAgentState,
) -> dict:
    """
    Validate the repository information before analysis begins.
    """

    repository_id = state.get("repository_id")
    errors = list(state.get("errors", []))

    if (
        not isinstance(repository_id, int)
        or isinstance(repository_id, bool)
        or repository_id <= 0
    ):
        errors.append(
            "A valid positive repository ID is required."
        )

        return {
            "analysis_status": "failed",
            "requires_upgrade": False,
            "errors": errors,
        }

    return {
        "analysis_status": "input_validated",
        "errors": errors,
    }


def route_after_validation(state: DependencyAgentState) -> str:
    """
    Decide the next graph node based on repository validation.
    """

    if state.get("analysis_status") == "input_validated":
        return "continue"

    return "error"


def load_repository(state: DependencyAgentState) -> dict:
    """
    Retrieve repository metadata from the Django database.
    """

    repository_id = state.get("repository_id")

    try:
        repository = Repository.objects.get(
            id=repository_id,
            is_active=True,
        )

    except Repository.DoesNotExist:
        return {
            "analysis_status": "failed",
            "errors": [
                *state.get("errors", []),
                f"Active repository with ID {repository_id} was not found.",
            ],
        }

    return {
        "repository_name": repository.full_name,
        "analysis_status": "repository_loaded",
        "errors": state.get("errors", []),
    }


def load_repository_dependencies(
    state: DependencyAgentState,
) -> dict:
    """
    Retrieve parsed dependencies belonging to the selected repository.
    """

    repository_id = state.get("repository_id")

    dependencies = (
        Dependency.objects
        .filter(
            dependency_file__repository_id=repository_id
        )
        .select_related("dependency_file")
        .order_by("package_name")
    )

    dependency_records = []

    for dependency in dependencies:
        dependency_records.append({
            "package_name": dependency.package_name,
            "version_specifier": dependency.version_specifier,
            "declared_version": dependency.declared_version,
            "resolved_version": dependency.resolved_version,
            "extras": dependency.extras,
            "marker": dependency.marker,
            "resolution_markers": dependency.resolution_markers,
            "is_applicable": dependency.is_applicable,
            "dependency_group": dependency.dependency_group,
            "dependency_file": dependency.dependency_file.path,
        })

    return {
        "dependencies": dependency_records,
        "analysis_status": "dependencies_loaded",
        "errors": state.get("errors", []),
    }


def load_repository_vulnerabilities(
    state: DependencyAgentState,
) -> dict:
    """
    Retrieve vulnerability findings associated with repository dependencies.
    """

    repository_id = state.get("repository_id")

    vulnerability_links = (
        DependencyVulnerability.objects
        .filter(
            dependency__dependency_file__repository_id=repository_id,
            is_resolved=False,
        )
        .select_related(
            "dependency",
            "dependency__dependency_file",
            "vulnerability",
        )
        .order_by("vulnerability__osv_id")
    )

    vulnerability_records = []

    for link in vulnerability_links:
        vulnerability_records.append({
            "package_name": link.dependency.package_name,
            "detected_version": link.detected_version,
            "fixed_version": link.fixed_version,
            "dependency_group": link.dependency.dependency_group,
            "dependency_file": link.dependency.dependency_file.path,
            "osv_id": link.vulnerability.osv_id,
            "summary": link.vulnerability.summary,
            "severity": link.vulnerability.severity,
            "cvss_score": link.vulnerability.cvss_score,
            "aliases": link.vulnerability.aliases,
            "affected_ranges": link.affected_ranges,
            "references": link.vulnerability.references,
            "source": link.vulnerability.source,
        })

    return {
        "vulnerabilities": vulnerability_records,
        "analysis_status": "vulnerabilities_loaded",
        "errors": state.get("errors", []),
    }

def analyze_dependency_conflicts(
    state: DependencyAgentState,
) -> dict:
    """
    Analyze repository dependencies for version constraint conflicts.
    """

    dependencies = []

    for dependency in state.get("dependencies", []):
        dependencies.append({
            "name": dependency.get("package_name"),
            "version_specifier": dependency.get("version_specifier", ""),
            "group": dependency.get("dependency_group"),
            "marker": dependency.get("marker", ""),
            "is_applicable": dependency.get("is_applicable", True),
        })

    conflict_results = DependencyConflictService.analyze_dependencies(
        dependencies
    )

    return {
        "dependency_conflicts": conflict_results.get("conflicts", []),
        "conflict_analysis": conflict_results,
        "analysis_status": "conflicts_analyzed",
        "errors": state.get("errors", []),
    }

def plan_repository_upgrades(
    state: DependencyAgentState,
) -> dict:
    """
    Generate upgrade plans for repository dependencies.
    """

    repository_id = state.get("repository_id")

    dependencies = list(
        Dependency.objects
        .filter(
            dependency_file__repository_id=repository_id,
            is_applicable=True,
        )
        .select_related(
            "dependency_file",
            "dependency_file__repository",
        )
        .order_by("package_name")
    )

    dependency_records = []

    for dependency in dependencies:
        dependency_records.append({
            "name": dependency.package_name,
            "version_specifier": dependency.version_specifier,
            "declared_version": dependency.declared_version,
            "resolved_version": dependency.resolved_version,
            "group": dependency.dependency_group,
            "marker": dependency.marker,
            "is_applicable": dependency.is_applicable,
        })

    planner = UpgradePlannerService()

    upgrade_candidates = []

    for dependency in dependencies:
        try:
            plan = planner.plan_dependency_upgrade(
                dependency=dependency,
                dependency_records=dependency_records,
            )

            upgrade_candidates.append(plan)

        except Exception as exc:
            upgrade_candidates.append({
                "package": dependency.package_name,
                "status": "error",
                "reason": str(exc),
                "candidates": [],
            })

    dynamic_planner = DynamicUpgradePlanningService()

    dynamic_plan = dynamic_planner.build_plan(
        upgrade_candidates=upgrade_candidates,
        vulnerabilities=state.get("vulnerabilities", []),
        dependency_conflicts=state.get("dependency_conflicts", []),
    )

    return {
        "upgrade_candidates": upgrade_candidates,
        "dynamic_upgrade_plan": dynamic_plan["steps"],
        "dynamic_plan_summary": dynamic_plan["summary"],
        "analysis_status": "upgrades_planned",
        "errors": state.get("errors", []),
    }

def evaluate_upgrade_approvals(
    state: DependencyAgentState,
) -> dict:
    """
    Evaluate upgrade candidates for automated validation eligibility.
    """

    approval_service = UpgradeApprovalService()

    approved_candidates = []
    rejected_candidates = []
    constraint_change_candidates = []

    for plan in state.get("upgrade_candidates", []):
        for candidate in plan.get("candidates", []):
            decision = approval_service.evaluate_candidate(candidate)

            evaluation = {
                "package": plan.get("package"),
                "dependency_file_id": plan.get("dependency_file_id"),
                "dependency_file_path": plan.get("dependency_file_path"),
                "version": candidate.get("version"),
                "current_constraint": plan.get("constraint"),
                "candidate": candidate,
                "decision": decision,
            }

            if decision["eligible"]:
                approved_candidates.append(evaluation)
            elif decision["status"] == "requires_constraint_change":
                constraint_change_candidates.append(evaluation)
            else:
                rejected_candidates.append(evaluation)

    return {
        "constraint_change_candidates": constraint_change_candidates,
        "approved_candidates": approved_candidates,
        "rejected_candidates": rejected_candidates,
        "approval_summary": {
            "total_evaluated": (
                len(approved_candidates) + len(rejected_candidates)
            ),
            "eligible": len(approved_candidates),
            "rejected": len(rejected_candidates),
        },
        "analysis_status": "approvals_evaluated",
        "errors": state.get("errors", []),
    }


def propose_constraint_changes(state: DependencyAgentState) -> dict:
    """
    Create proposed dependency constraint changes.
    Proposals require manual approval and do not modify repository files.
    """

    service = ConstraintChangeService()
    proposals = []

    for item in state.get("constraint_change_candidates", []):
        try:
            proposal = service.propose_constraint_change(
                package_name=item.get("package"),
                current_constraint=item.get("current_constraint"),
                proposed_version=item.get("version"),
            )

            proposals.append({
                "package": item.get("package"),
                "version": item.get("version"),
                "dependency_file_id": item.get("dependency_file_id"),
                "dependency_file_path": item.get("dependency_file_path"),
                "success": True,
                "proposal": proposal,
                "decision": item.get("decision"),
            })

        except Exception as exc:
            proposals.append({
                "package": item.get("package"),
                "version": item.get("version"),
                "dependency_file_id": item.get("dependency_file_id"),
                "dependency_file_path": item.get("dependency_file_path"),
                "success": False,
                "reason": str(exc),
            })

    successful = sum(
        1 for item in proposals if item.get("success") is True
    )

    failed = len(proposals) - successful

    return {
        "constraint_change_proposals": proposals,
        "constraint_change_summary": {
            "total": len(proposals),
            "successful": successful,
            "failed": failed,
            "awaiting_approval": successful,
        },
        "analysis_status": "constraint_changes_proposed",
        "errors": state.get("errors", []),
    }


def persist_constraint_proposals(
    state: DependencyAgentState,
) -> dict:
    """
    Persist constraint proposals before human approval.
    """

    repository_id = state.get("repository_id")
    analysis_run_id = state.get("analysis_run_id")

    if not repository_id:
        raise ValueError("Repository ID is required.")

    if not analysis_run_id:
        raise ValueError("Analysis run ID is required.")

    proposals = state.get(
        "constraint_change_proposals",
        [],
    )

    successful_proposals = [
        item
        for item in proposals
        if item.get("success") is True
    ]

    if not successful_proposals:
        return {
            "approval_record_ids": [],
            "analysis_status": "no_proposals_to_approve",
            "errors": state.get("errors", []),
        }

    source_contents = {}

    dependency_file_ids = {
        item.get("dependency_file_id")
        for item in successful_proposals
        if item.get("dependency_file_id") is not None
    }

    for file_id in dependency_file_ids:
        try:
            dependency_file = DependencyFile.objects.get(
                id=file_id,
                repository_id=repository_id,
            )
        except DependencyFile.DoesNotExist:
            raise ValueError(
                f"Dependency file {file_id} was not found."
            )

        if not dependency_file.download_url:
            raise ValueError(
                f"Download URL missing for "
                f"{dependency_file.path}."
            )

        file_content = GitHubService.download_dependency_file(
            dependency_file.download_url
        )

        source_contents[file_id] = file_content

    saved_approvals = ConstraintApprovalService.save_proposals(
        repository_id=repository_id,
        proposals=successful_proposals,
        source_content=source_contents,
        analysis_run_id=analysis_run_id,
    )

    return {
        "approval_record_ids": [
            approval.id for approval in saved_approvals
        ],
        "analysis_status": "constraint_proposals_persisted",
        "errors": state.get("errors", []),
    }


def load_constraint_approval_decisions(
    state: DependencyAgentState,
) -> dict:
    """
    Load persisted human approval decisions for the current analysis run.
    """
    repository_id = state.get("repository_id")
    analysis_run_id = state.get("analysis_run_id")

    if not repository_id:
        raise ValueError("Repository ID is required.")

    if not analysis_run_id:
        raise ValueError("Analysis run ID is required.")

    approvals = (
        ConstraintChangeApproval.objects.filter(
            repository_id=repository_id,
            analysis_run_id=analysis_run_id,
        )
        .distinct()
        .order_by("id")
    )

    approved = []
    rejected = []
    pending = []

    for approval in approvals:
        record = {
            "approval_id": approval.id,
            "package": approval.package_name,
            "current_constraint": approval.current_constraint,
            "proposed_constraint": approval.proposed_constraint,
            "version": approval.proposed_version,
            "status": approval.status,
            "reviewed_by": approval.reviewed_by,
            "review_comment": approval.review_comment,
        }

        if approval.status == "approved":
            approved.append(record)

        elif approval.status == "rejected":
            rejected.append(record)

        elif approval.status == "pending":
            pending.append(record)

    return {
        "approved_constraint_changes": approved,
        "rejected_constraint_changes": rejected,
        "pending_constraint_changes": pending,
        "analysis_status": "approval_decisions_loaded",
        "errors": state.get("errors", []),
    }


def validate_approved_upgrades(
    state: DependencyAgentState,
) -> dict:
    """
    Validate only human-approved constraint changes
    inside isolated Docker containers.
    """

    validation_service = UpgradeValidationService()

    validation_results = []

    approved_changes = state.get(
        "approved_constraint_changes",
        [],
    )

    for approved in approved_changes:
        package_name = approved.get("package")
        version = approved.get("version")

        try:
            result = validation_service.resolve_and_validate_dependencies(
                package_name=package_name,
                version=version,
                cleanup_after_validation=True,
            )

            workspace = result.get("workspace") or {}

            resolution = result.get("resolution") or {}
            validation = result.get("validation") or {}

            failure_reason = None

            if not result.get("success", False):
                failure_reason = (
                    resolution.get("error")
                    or resolution.get("reason")
                    or validation.get("error")
                    or validation.get("reason")
                    or result.get("error")
                    or result.get("reason")
                )

                if not failure_reason:
                    stderr = (
                        resolution.get("stderr")
                        or validation.get("stderr")
                        or ""
                    )

                    stdout = (
                        resolution.get("stdout")
                        or validation.get("stdout")
                        or ""
                    )

                    failure_reason = (
                        stderr.strip()
                        or stdout.strip()
                        or "Validation failed without a reported reason."
                    )


            validation_results.append({
                "approval_id": approved.get("approval_id"),
                "package": package_name,
                "version": version,
                "success": result.get("success", False),
                "stage": result.get("stage"),
                "reason": failure_reason,
                "resolution": resolution,
                "validation": validation,
                "workspace_id": workspace.get("workspace_id"),
                "workspace_path": (
                    str(workspace.get("workspace_path"))
                    if workspace.get("workspace_path")
                    else None
                ),
            })

        except Exception as exc:
            validation_results.append({
                "approval_id": approved.get("approval_id"),
                "package": package_name,
                "version": version,
                "success": False,
                "stage": "error",
                "reason": str(exc),
            })

    successful = sum(
        1 for item in validation_results if item["success"]
    )

    return {
        "validation_results": validation_results,
        "validation_summary": {
            "total": len(validation_results),
            "successful": successful,
            "failed": len(validation_results) - successful,
        },
        "analysis_status": "validations_completed",
        "errors": state.get("errors", []),
    }
