from typing import TypedDict, List, Dict, Any


class DependencyAgentState(TypedDict, total=False):
    repository_id: int
    repository_name: str

    dependencies: List[Dict[str, Any]]

    vulnerabilities: List[Dict[str, Any]]

    dependency_conflicts: List[Dict[str, Any]]
    conflict_analysis: Dict[str, Any]

    upgrade_candidates: List[Dict[str, Any]]

    approved_candidates: List[Dict[str, Any]]
    rejected_candidates: List[Dict[str, Any]]
    constraint_change_candidates: List[Dict[str, Any]]
    constraint_change_proposals: List[Dict[str, Any]]
    constraint_change_summary: Dict[str, Any]
    approved_constraint_changes: List[Dict[str, Any]]
    rejected_constraint_changes: List[Dict[str, Any]]
    pending_constraint_changes: List[Dict[str, Any]]
    approval_summary: Dict[str, Any]

    validation_results: List[Dict[str, Any]]
    validation_summary: Dict[str, Any]

    analysis_status: str
    requires_upgrade: bool

    errors: List[str]
