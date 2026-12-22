
from langgraph.graph import StateGraph, START, END

from repositories.agents.state import DependencyAgentState
from repositories.agents.nodes import (
    validate_repository_input,
    route_after_validation,
    load_repository,
)


def route_after_repository_load(state: DependencyAgentState) -> str:
    if state.get("analysis_status") == "repository_loaded":
        return "success"

    return "error"


def build_dependency_graph():
    graph = StateGraph(DependencyAgentState)

    graph.add_node(
        "validate_repository",
        validate_repository_input,
    )

    graph.add_node(
        "load_repository",
        load_repository,
    )

    graph.add_node(
        "handle_error",
        lambda state: {
            "analysis_status": "failed",
        },
    )

    graph.add_node(
        "continue_analysis",
        lambda state: {
            "analysis_status": "ready_for_analysis",
        },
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
            "success": "continue_analysis",
            "error": "handle_error",
        },
    )

    graph.add_edge("continue_analysis", END)
    graph.add_edge("handle_error", END)

    return graph.compile()


dependency_graph = build_dependency_graph()
