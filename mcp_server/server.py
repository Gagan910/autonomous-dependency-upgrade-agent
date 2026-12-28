
import requests
import os

from mcp.server import MCPServer

os.environ.setdefault(
    "DJANGO_SETTINGS_MODULE",
    "config.settings",
)

import django

django.setup()

from repositories.agents.approval_agent import ApprovalAgent
from repositories.agents.validation_agent import ValidationAgent
from repositories.agents.conflict_agent import ConflictAgent
from repositories.agents.repository_agent import RepositoryAgent
from repositories.agents.security_agent import SecurityAgent
from repositories.services.osv_service import OSVService
from repositories.services.repository_vulnerability_service import (
    RepositoryVulnerabilityService,
)
from repositories.agents.nodes import (
    plan_repository_upgrades as run_repository_upgrade_planning,
    validate_repository_input,
)


mcp_server = MCPServer(
    name="Autonomous Dependency Upgrade Agent",
)


@mcp_server.tool()
def health_check() -> dict:
    """
    Check whether the dependency upgrade MCP server is running.
    """
    return {
        "status": "healthy",
        "service": "dependency-upgrade-agent",
        "mcp_server": "running",
    }


@mcp_server.tool()
def get_repository_metadata(repository_id: int) -> dict:
    """
    Retrieve metadata for an active repository using its database ID.
    """
    state = {
        "repository_id": repository_id,
        "errors": [],
    }

    validation = validate_repository_input(state)

    if validation.get("analysis_status") == "failed":
        return validation

    result = RepositoryAgent.load_repository_metadata(state)

    return result

@mcp_server.tool()
def discover_repository_dependencies(repository_id: int) -> dict:
    """
    Retrieve parsed dependencies for an active repository.
    """
    state = {
        "repository_id": repository_id,
        "errors": [],
    }

    validation = validate_repository_input(state)

    if validation.get("analysis_status") == "failed":
        return validation

    repository_result = RepositoryAgent.load_repository_metadata(state)

    if repository_result.get("analysis_status") != "repository_loaded":
        return repository_result

    result = RepositoryAgent.discover_dependencies(state)

    return {
        "repository_name": repository_result["repository_name"],
        **result,
    }

@mcp_server.tool()
def analyze_repository_security(repository_id: int) -> dict:
    """
    Analyze unresolved security vulnerabilities for an active repository.
    """
    state = {
        "repository_id": repository_id,
        "errors": [],
    }

    validation = validate_repository_input(state)

    if validation.get("analysis_status") == "failed":
        return validation

    repository_result = RepositoryAgent.load_repository_metadata(state)

    if repository_result.get("analysis_status") != "repository_loaded":
        return repository_result

    result = SecurityAgent.analyze_repository_vulnerabilities(state)

    return {
        "repository_name": repository_result["repository_name"],
        **result,
    }

@mcp_server.tool()
def query_osv_package_vulnerabilities(
    package_name: str,
    version: str,
    ecosystem: str = "PyPI",
) -> dict:
    """
    Query the official OSV database for vulnerabilities
    affecting an exact package version.
    """
    try:
        result = OSVService.query_package_version(
            package_name=package_name,
            version=version,
            ecosystem=ecosystem,
        )

        return {
            "success": True,
            "package_name": package_name,
            "version": version,
            "ecosystem": ecosystem,
            "osv_result": result,
        }

    except (ValueError, requests.exceptions.RequestException) as exc:
        return {
            "success": False,
            "package_name": package_name,
            "version": version,
            "error": str(exc),
        }

@mcp_server.tool()
def scan_repository_vulnerabilities(repository_id: int) -> dict:
    """
    Scan all applicable dependencies in an active repository
    against the official OSV vulnerability database.
    """
    state = {
        "repository_id": repository_id,
        "errors": [],
    }

    validation = validate_repository_input(state)

    if validation.get("analysis_status") == "failed":
        return validation

    repository_result = RepositoryAgent.load_repository_metadata(state)

    if repository_result.get("analysis_status") != "repository_loaded":
        return repository_result

    from repositories.models import Repository

    repository = Repository.objects.get(id=repository_id)

    try:
        result = RepositoryVulnerabilityService.scan_repository(
            repository
        )

        return {
            "success": True,
            "repository_name": repository.full_name,
            **result,
        }

    except (ValueError, requests.exceptions.RequestException) as exc:
        return {
            "success": False,
            "repository_name": repository.full_name,
            "error": str(exc),
        }


@mcp_server.tool()
def plan_repository_upgrades(repository_id: int) -> dict:
    """
    Generate upgrade plans for applicable dependencies
    in an active repository.
    """
    state = {
        "repository_id": repository_id,
        "errors": [],
    }

    validation = validate_repository_input(state)

    if validation.get("analysis_status") == "failed":
        return validation

    repository_result = RepositoryAgent.load_repository_metadata(state)

    if repository_result.get("analysis_status") != "repository_loaded":
        return repository_result

    result = run_repository_upgrade_planning(state)

    return {
        "success": True,
        "repository_name": repository_result["repository_name"],
        **result,
    }

@mcp_server.tool()
def analyze_repository_conflicts(repository_id: int) -> dict:
    """
    Analyze dependency version conflicts in an active repository.
    """

    state = {
        "repository_id": repository_id,
        "errors": [],
    }

    validation = validate_repository_input(state)

    if validation.get("analysis_status") == "failed":
        return validation

    repository_result = RepositoryAgent.load_repository_metadata(state)

    if repository_result.get("analysis_status") != "repository_loaded":
        return repository_result

    dependency_result = RepositoryAgent.discover_dependencies(state)

    if dependency_result.get("analysis_status") != "dependencies_loaded":
        return dependency_result

    conflict_state = {
        **state,
        **dependency_result,
    }

    result = ConflictAgent.analyze_conflicts(conflict_state)

    return {
        "success": True,
        "repository_name": repository_result["repository_name"],
        **result,
    }

@mcp_server.tool()
def evaluate_repository_upgrade_approvals(repository_id: int) -> dict:
    """
    Evaluate dependency upgrade candidates against approval rules.
    This does not authorize installation or repository modifications.
    """

    state = {
        "repository_id": repository_id,
        "errors": [],
    }

    validation = validate_repository_input(state)

    if validation.get("analysis_status") == "failed":
        return validation

    repository_result = RepositoryAgent.load_repository_metadata(state)

    if repository_result.get("analysis_status") != "repository_loaded":
        return repository_result

    dependency_result = RepositoryAgent.discover_dependencies(state)

    if dependency_result.get("analysis_status") != "dependencies_loaded":
        return dependency_result

    upgrade_state = {
        **state,
        **repository_result,
        **dependency_result,
    }

    upgrade_result = run_repository_upgrade_planning(upgrade_state)

    if upgrade_result.get("analysis_status") != "upgrades_planned":
        return upgrade_result

    approval_state = {
        **upgrade_state,
        **upgrade_result,
    }

    result = ApprovalAgent.evaluate_upgrades(approval_state)

    return {
        "success": True,
        "repository_name": repository_result["repository_name"],
        **result,
    }

@mcp_server.tool()
def validate_approved_repository_upgrades(
    repository_id: int,
    analysis_run_id: int,
) -> dict:
    """
    Validate only human-approved dependency constraint changes
    for a specific analysis run in isolated Docker environments.
    """

    from repositories.models import DependencyAnalysisRun

    state = {
        "repository_id": repository_id,
        "analysis_run_id": analysis_run_id,
        "errors": [],
    }

    validation = validate_repository_input(state)

    if validation.get("analysis_status") == "failed":
        return validation

    analysis_run = DependencyAnalysisRun.objects.filter(
        id=analysis_run_id,
        repository_id=repository_id,
    ).first()

    if analysis_run is None:
        return {
            "success": False,
            "analysis_status": "analysis_run_not_found",
            "error": (
                "Analysis run does not exist or does not belong "
                "to the specified repository."
            ),
        }

    repository_result = RepositoryAgent.load_repository_metadata(state)

    if repository_result.get("analysis_status") != "repository_loaded":
        return repository_result

    dependency_result = RepositoryAgent.discover_dependencies(state)

    if dependency_result.get("analysis_status") != "dependencies_loaded":
        return dependency_result

    approval_state = {
        **state,
        **repository_result,
        **dependency_result,
    }

    approval_result = ApprovalAgent.load_approval_decisions(
        approval_state
    )

    if approval_result.get("analysis_status") != "approval_decisions_loaded":
        return approval_result

    validation_state = {
        **approval_state,
        **approval_result,
    }

    approved_changes = validation_state.get(
        "approved_constraint_changes",
        [],
    )

    if not approved_changes:
        return {
            "success": True,
            "repository_name": repository_result["repository_name"],
            "analysis_run_id": analysis_run_id,
            "analysis_status": "no_approved_changes",
            "message": (
                "No human-approved constraint changes are available "
                "for this analysis run."
            ),
            "approved": 0,
            "pending": len(
                approval_result.get("pending_constraint_changes", [])
            ),
            "rejected": len(
                approval_result.get("rejected_constraint_changes", [])
            ),
            "validation_results": [],
        }

    result = ValidationAgent.validate_approved_upgrades(
        validation_state
    )

    return {
        "success": True,
        "repository_name": repository_result["repository_name"],
        "analysis_run_id": analysis_run_id,
        **result,
    }

if __name__ == "__main__":
    mcp_server.run(transport="stdio")