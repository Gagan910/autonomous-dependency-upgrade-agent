from langgraph.graph import StateGraph, START, END

from repositories.agents.state import DependencyAgentState

from repositories.agents.nodes import (
    validate_repository_input,
    route_after_validation,
    load_repository,
    load_repository_dependencies,
    load_repository_vulnerabilities,
    analyze_dependency_conflicts,
    plan_repository_upgrades,
    evaluate_upgrade_approvals,
    validate_approved_upgrades,
    propose_constraint_changes,
    load_constraint_approval_decisions,
)


def route_after_repository_load(state: DependencyAgentState) -> str:
    if state.get("analysis_status") == "repository_loaded":
        return "success"

    return "error"


def route_after_dependency_load(state: DependencyAgentState) -> str:
    if state.get("analysis_status") == "dependencies_loaded":
        return "success"

    return "error"


def route_after_vulnerability_load(state: DependencyAgentState) -> str:
    if state.get("analysis_status") == "vulnerabilities_loaded":
        return "success"

    return "error"


def route_after_conflict_analysis(state: DependencyAgentState) -> str:
    if state.get("analysis_status") == "conflicts_analyzed":
        return "success"

    return "error"


def route_after_upgrade_planning(state: DependencyAgentState) -> str:
    if state.get("analysis_status") == "upgrades_planned":
        return "success"

    return "error"

def route_after_upgrade_validation(state: DependencyAgentState) -> str:
    if state.get("analysis_status") == "validations_completed":
        return "success"

    return "error"

def route_after_approval_evaluation(state: DependencyAgentState) -> str:
    if state.get("analysis_status") == "approvals_evaluated":
        return "success"

    return "error"


def build_dependency_graph():
    graph = StateGraph(DependencyAgentState)

    graph.add_node("validate_repository", validate_repository_input)
    graph.add_node("load_repository", load_repository)
    graph.add_node("load_dependencies", load_repository_dependencies)
    graph.add_node("load_vulnerabilities", load_repository_vulnerabilities)
    graph.add_node("analyze_conflicts", analyze_dependency_conflicts)
    graph.add_node("plan_upgrades", plan_repository_upgrades)
    graph.add_node("evaluate_approvals", evaluate_upgrade_approvals)
    graph.add_node("propose_constraint_changes", propose_constraint_changes)

    graph.add_node(
        "load_constraint_decisions",
        load_constraint_approval_decisions,
    )

    graph.add_node(
        "validate_upgrades",
        validate_approved_upgrades,
    )

    graph.add_node(
        "handle_error",
        lambda state: {"analysis_status": "failed"},
    )

    graph.add_node(
        "continue_analysis",
        lambda state: {"analysis_status": "ready_for_analysis"},
    )

    graph.add_edge(START, "validate_repository")

    graph.add_conditional_edges(
        "validate_repository",
        route_after_validation,
        {
            "continue": "load_repository",
            "error": "handle_error",
        },
    )

    graph.add_conditional_edges(
        "load_repository",
        route_after_repository_load,
        {
            "success": "load_dependencies",
            "error": "handle_error",
        },
    )

    graph.add_conditional_edges(
        "load_dependencies",
        route_after_dependency_load,
        {
            "success": "load_vulnerabilities",
            "error": "handle_error",
        },
    )

    graph.add_conditional_edges(
        "load_vulnerabilities",
        route_after_vulnerability_load,
        {
            "success": "analyze_conflicts",
            "error": "handle_error",
        },
    )

    graph.add_conditional_edges(
        "analyze_conflicts",
        route_after_conflict_analysis,
        {
            "success": "plan_upgrades",
            "error": "handle_error",
        },
    )

    graph.add_conditional_edges(
        "plan_upgrades",
        route_after_upgrade_planning,
        {
            "success": "evaluate_approvals",
            "error": "handle_error",
        },
    )

    graph.add_conditional_edges(
        "evaluate_approvals",
        route_after_approval_evaluation,
        {
            "success": "propose_constraint_changes",
            "error": "handle_error",
        },
    )

    graph.add_edge(
        "propose_constraint_changes",
        "load_constraint_decisions",
    )

    graph.add_edge(
        "load_constraint_decisions",
        "validate_upgrades",
    )

    graph.add_conditional_edges(
        "validate_upgrades",
        route_after_upgrade_validation,
        {
            "success": "continue_analysis",
            "error": "handle_error",
        },
    )

    graph.add_edge("continue_analysis", END)
    graph.add_edge("handle_error", END)

    return graph.compile()


dependency_graph = build_dependency_graph()
