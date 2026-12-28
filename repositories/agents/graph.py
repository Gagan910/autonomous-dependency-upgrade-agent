
from langgraph.graph import StateGraph, START, END
from langgraph.types import interrupt

from repositories.agents.state import DependencyAgentState

from repositories.agents.nodes import (
    validate_repository_input,
    route_after_validation,
    propose_constraint_changes,
    persist_constraint_proposals,
    load_constraint_approval_decisions,
)

from repositories.agents.repository_agent import RepositoryAgent
from repositories.agents.security_agent import SecurityAgent
from repositories.agents.conflict_agent import ConflictAgent
from repositories.agents.upgrade_agent import UpgradeAgent
from repositories.agents.approval_agent import ApprovalAgent
from repositories.agents.validation_agent import ValidationAgent
from repositories.agents.supervisor_agent import SupervisorAgent


def track_agent_result(
    state: DependencyAgentState,
    agent_name: str,
    agent_function,
) -> dict:
    try:
        result = agent_function(state)

        tracking = SupervisorAgent.record_agent_result(
            state,
            agent_name,
            result,
        )

        return {
            **result,
            **tracking,
        }

    except Exception as exc:
        tracking = SupervisorAgent.record_agent_failure(
            state,
            agent_name,
            exc,
        )

        return {
            **tracking,
            "analysis_status": "agent_failed",
            "agent_error": str(exc),
        }


def route_after_agent_execution(
    state: DependencyAgentState,
    agent_name: str,
) -> str:
    agent_status = state.get("agent_status", {})
    agent_outputs = state.get("agent_outputs", {})
    retry_counts = state.get("retry_counts", {})

    if agent_status.get(agent_name) == "completed":
        return "success"

    failure_type = agent_outputs.get(
        agent_name,
        {},
    ).get("failure_type")

    if failure_type != "transient":
        return "error"

    if retry_counts.get(agent_name, 0) > SupervisorAgent.MAX_RETRIES:
        return "error"

    return "retry"


def supervisor_decision_node(
    state: DependencyAgentState,
) -> dict:
    next_agent = SupervisorAgent.get_next_agent_dynamically(state)

    completed_agents = [
        agent
        for agent in SupervisorAgent.AGENT_SEQUENCE
        if state.get("agent_status", {}).get(agent) == "completed"
    ]

    pending_agents = [
        agent
        for agent in SupervisorAgent.AGENT_SEQUENCE
        if agent not in completed_agents
    ]

    return {
        "next_agent": next_agent,
        "completed_agents": completed_agents,
        "pending_agents": pending_agents,
        "supervisor_decision": {
            "next_agent": next_agent,
            "completed_count": len(completed_agents),
            "pending_count": len(pending_agents),
        },
    }


def route_after_supervisor_decision(
    state: DependencyAgentState,
) -> str:
    next_agent = state.get("next_agent")

    agent_node_mapping = {
        "repository_metadata": "load_repository",
        "dependency_discovery": "load_dependencies",
        "security_analysis": "load_vulnerabilities",
        "conflict_analysis": "analyze_conflicts",
        "upgrade_planning": "plan_upgrades",
        "approval_evaluation": "evaluate_approvals",
        "constraint_proposals": "propose_constraint_changes",
        "approval_decisions": "load_constraint_decisions",
        "upgrade_validation": "validate_upgrades",
    }

    if next_agent == "completed":
        return "completed"

    if next_agent == "waiting_for_approval":
        return "waiting_for_approval"

    if next_agent == "failed":
        return "error"

    return agent_node_mapping.get(next_agent, "error")


def route_after_proposal_persistence(
    state: DependencyAgentState,
) -> str:
    approval_record_ids = state.get(
        "approval_record_ids",
        [],
    )

    if approval_record_ids:
        return "waiting_for_approval"

    return "load_constraint_decisions"


def wait_for_human_approval(
    state: DependencyAgentState,
) -> dict:
    """
    Pause execution until the human approval API resumes this graph.
    """

    approval_response = interrupt({
        "type": "constraint_change_approval",
        "repository_id": state.get("repository_id"),
        "analysis_run_id": state.get("analysis_run_id"),
        "approval_record_ids": state.get(
            "approval_record_ids",
            [],
        ),
        "message": "Human approval is required.",
    })

    return {
        "analysis_status": "approval_received",
        "approval_response": approval_response,
    }


def build_dependency_graph(checkpointer=None):
    graph = StateGraph(DependencyAgentState)

    # Repository validation
    graph.add_node(
        "validate_repository",
        validate_repository_input,
    )

    # Repository metadata
    graph.add_node(
        "load_repository",
        lambda state: track_agent_result(
            state,
            "repository_metadata",
            RepositoryAgent.load_repository_metadata,
        ),
    )

    # Dependency discovery
    graph.add_node(
        "load_dependencies",
        lambda state: track_agent_result(
            state,
            "dependency_discovery",
            RepositoryAgent.discover_dependencies,
        ),
    )

    # Security analysis
    graph.add_node(
        "load_vulnerabilities",
        lambda state: track_agent_result(
            state,
            "security_analysis",
            SecurityAgent.analyze_repository_vulnerabilities,
        ),
    )

    # Conflict analysis
    graph.add_node(
        "analyze_conflicts",
        lambda state: track_agent_result(
            state,
            "conflict_analysis",
            ConflictAgent.analyze_conflicts,
        ),
    )

    # Upgrade planning
    graph.add_node(
        "plan_upgrades",
        lambda state: track_agent_result(
            state,
            "upgrade_planning",
            UpgradeAgent.plan_upgrades,
        ),
    )

    # Automatic approval evaluation
    graph.add_node(
        "evaluate_approvals",
        lambda state: track_agent_result(
            state,
            "approval_evaluation",
            ApprovalAgent.evaluate_upgrades,
        ),
    )

    # Generate constraint proposals
    graph.add_node(
        "propose_constraint_changes",
        lambda state: track_agent_result(
            state,
            "constraint_proposals",
            propose_constraint_changes,
        ),
    )

    # Persist proposals before interrupting
    graph.add_node(
        "persist_constraint_proposals",
        persist_constraint_proposals,
    )

    # Human approval interrupt
    graph.add_node(
        "waiting_for_approval",
        wait_for_human_approval,
    )

    # Load human decisions from PostgreSQL
    graph.add_node(
        "load_constraint_decisions",
        lambda state: track_agent_result(
            state,
            "approval_decisions",
            load_constraint_approval_decisions,
        ),
    )

    # Validate approved upgrades
    graph.add_node(
        "validate_upgrades",
        lambda state: track_agent_result(
            state,
            "upgrade_validation",
            ValidationAgent.validate_approved_upgrades,
        ),
    )

    # Error handling
    graph.add_node(
        "handle_error",
        lambda state: {
            "analysis_status": "failed",
        },
    )

    # Supervisor
    graph.add_node(
        "supervisor",
        supervisor_decision_node,
    )

    # Continue analysis
    graph.add_node(
        "continue_analysis",
        lambda state: {
            "analysis_status": "ready_for_analysis",
        },
    )

    # Initial workflow
    graph.add_edge(
        START,
        "validate_repository",
    )

    graph.add_conditional_edges(
        "validate_repository",
        route_after_validation,
        {
            "continue": "supervisor",
            "error": "handle_error",
        },
    )

    # Supervisor routing
    graph.add_conditional_edges(
        "supervisor",
        route_after_supervisor_decision,
        {
            "load_repository": "load_repository",
            "load_dependencies": "load_dependencies",
            "load_vulnerabilities": "load_vulnerabilities",
            "analyze_conflicts": "analyze_conflicts",
            "plan_upgrades": "plan_upgrades",
            "evaluate_approvals": "evaluate_approvals",
            "propose_constraint_changes": "propose_constraint_changes",
            "load_constraint_decisions": "load_constraint_decisions",
            "validate_upgrades": "validate_upgrades",
            "waiting_for_approval": "waiting_for_approval",
            "completed": "continue_analysis",
            "error": "handle_error",
        },
    )

    # Repository metadata routing
    graph.add_conditional_edges(
        "load_repository",
        lambda state: route_after_agent_execution(
            state,
            "repository_metadata",
        ),
        {
            "success": "supervisor",
            "retry": "load_repository",
            "error": "handle_error",
        },
    )

    # Dependency discovery routing
    graph.add_conditional_edges(
        "load_dependencies",
        lambda state: route_after_agent_execution(
            state,
            "dependency_discovery",
        ),
        {
            "success": "supervisor",
            "retry": "load_dependencies",
            "error": "handle_error",
        },
    )

    # Security analysis routing
    graph.add_conditional_edges(
        "load_vulnerabilities",
        lambda state: route_after_agent_execution(
            state,
            "security_analysis",
        ),
        {
            "success": "supervisor",
            "retry": "load_vulnerabilities",
            "error": "handle_error",
        },
    )

    # Conflict analysis routing
    graph.add_conditional_edges(
        "analyze_conflicts",
        lambda state: route_after_agent_execution(
            state,
            "conflict_analysis",
        ),
        {
            "success": "supervisor",
            "retry": "analyze_conflicts",
            "error": "handle_error",
        },
    )

    # Upgrade planning routing
    graph.add_conditional_edges(
        "plan_upgrades",
        lambda state: route_after_agent_execution(
            state,
            "upgrade_planning",
        ),
        {
            "success": "supervisor",
            "retry": "plan_upgrades",
            "error": "handle_error",
        },
    )

    # Approval evaluation routing
    graph.add_conditional_edges(
        "evaluate_approvals",
        lambda state: route_after_agent_execution(
            state,
            "approval_evaluation",
        ),
        {
            "success": "supervisor",
            "retry": "evaluate_approvals",
            "error": "handle_error",
        },
    )

    # Proposal generation routing
    graph.add_conditional_edges(
        "propose_constraint_changes",
        lambda state: route_after_agent_execution(
            state,
            "constraint_proposals",
        ),
        {
            "success": "persist_constraint_proposals",
            "retry": "propose_constraint_changes",
            "error": "handle_error",
        },
    )

    # Persist proposals, then pause if approval records exist
    graph.add_conditional_edges(
        "persist_constraint_proposals",
        route_after_proposal_persistence,
        {
            "waiting_for_approval": "waiting_for_approval",
            "load_constraint_decisions": "load_constraint_decisions",
        },
    )

    # Resume from the interrupt and load persisted decisions
    graph.add_edge(
        "waiting_for_approval",
        "load_constraint_decisions",
    )

    # Approval decision routing
    graph.add_conditional_edges(
        "load_constraint_decisions",
        lambda state: route_after_agent_execution(
            state,
            "approval_decisions",
        ),
        {
            "success": "supervisor",
            "retry": "load_constraint_decisions",
            "error": "handle_error",
        },
    )

    # Upgrade validation routing
    graph.add_conditional_edges(
        "validate_upgrades",
        lambda state: route_after_agent_execution(
            state,
            "upgrade_validation",
        ),
        {
            "success": "supervisor",
            "retry": "validate_upgrades",
            "error": "handle_error",
        },
    )

    # Terminal nodes
    graph.add_edge(
        "continue_analysis",
        END,
    )

    graph.add_edge(
        "handle_error",
        END,
    )

    return graph.compile(
        checkpointer=checkpointer,
    )


dependency_graph = build_dependency_graph()
