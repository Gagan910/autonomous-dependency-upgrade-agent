from typing import TypedDict, List, Dict, Any


class DependencyAgentState(TypedDict, total=False):
    repository_id: int
    repository_name: str
    analysis_run_id: int

    dependencies: List[Dict[str, Any]]

    vulnerabilities: List[Dict[str, Any]]

    dependency_conflicts: List[Dict[str, Any]]
    conflict_analysis: Dict[str, Any]

    upgrade_candidates: List[Dict[str, Any]]

    dynamic_upgrade_plan: Dict[str, Any]
    dynamic_plan_summary: Dict[str, Any]

    approved_candidates: List[Dict[str, Any]]
    rejected_candidates: List[Dict[str, Any]]
    constraint_change_candidates: List[Dict[str, Any]]
    constraint_change_proposals: List[Dict[str, Any]]
    constraint_change_summary: Dict[str, Any]
    approval_record_ids: List[int]


    approved_constraint_changes: List[Dict[str, Any]]
    rejected_constraint_changes: List[Dict[str, Any]]
    pending_constraint_changes: List[Dict[str, Any]]
    approval_summary: Dict[str, Any]

    validation_results: List[Dict[str, Any]]
    validation_summary: Dict[str, Any]

    analysis_status: str
    requires_upgrade: bool

    errors: List[str]

    agent_status: Dict[str, str]
    agent_outputs: Dict[str, Dict[str, Any]]
    execution_trace: List[Dict[str, Any]]

    retry_counts: Dict[str, int]
    agent_error: str

    security_assessment: Dict[str, Any]
    security_assessment_validation: Dict[str, Any]
    security_reasoning_status: str

    conflict_assessment: Dict[str, Any]
    conflict_assessment_validation: Dict[str, Any]
    conflict_reasoning_status: str

    upgrade_assessment: Dict[str, Any]
    upgrade_assessment_validation: Dict[str, Any]
    upgrade_reasoning_status: str

    approval_assessment: Dict[str, Any]
    approval_assessment_validation: Dict[str, Any]
    approval_reasoning_status: str

    validation_assessment: Dict[str, Any]
    validation_assessment_validation: Dict[str, Any]
    validation_reasoning_status: str

    next_agent: str
    pending_agents: List[str]
    completed_agents: List[str]
    supervisor_decision: Dict[str, Any]