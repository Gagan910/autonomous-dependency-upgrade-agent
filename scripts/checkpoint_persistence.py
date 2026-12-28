
import argparse
from typing import TypedDict
from uuid import uuid4

from langgraph.graph import StateGraph, START, END

from repositories.agents.checkpointer import get_checkpointer


class TestState(TypedDict):
    message: str


def checkpoint_node(state: TestState) -> dict:
    return {
        "message": "Checkpoint successfully persisted!"
    }


def build_test_graph(checkpointer):
    graph = StateGraph(TestState)

    graph.add_node("test_node", checkpoint_node)

    graph.add_edge(START, "test_node")
    graph.add_edge("test_node", END)

    return graph.compile(checkpointer=checkpointer)


def save_checkpoint():
    checkpointer = get_checkpointer()
    compiled_graph = build_test_graph(checkpointer)

    thread_id = f"checkpoint-test-{uuid4()}"

    config = {
        "configurable": {
            "thread_id": thread_id
        }
    }

    result = compiled_graph.invoke(
        {"message": "Initial state"},
        config=config,
    )

    print("Checkpoint saved successfully!")
    print("Thread ID:", thread_id)
    print("Saved message:", result["message"])


def retrieve_checkpoint(thread_id):
    checkpointer = get_checkpointer()
    compiled_graph = build_test_graph(checkpointer)

    config = {
        "configurable": {
            "thread_id": thread_id
        }
    }

    saved_state = compiled_graph.get_state(config)

    if not saved_state or not saved_state.values:
        raise RuntimeError("No checkpoint found for this thread ID.")

    expected_message = "Checkpoint successfully persisted!"

    assert saved_state.values["message"] == expected_message

    print("Checkpoint retrieved successfully!")
    print("Thread ID:", thread_id)
    print("Retrieved state:", saved_state.values)


def main():
    parser = argparse.ArgumentParser(
        description="Test LangGraph PostgreSQL checkpoint persistence."
    )

    parser.add_argument(
        "mode",
        choices=["save", "retrieve"],
        help="Save a checkpoint or retrieve an existing checkpoint."
    )

    parser.add_argument(
        "--thread-id",
        help="Existing checkpoint thread ID for retrieval."
    )

    args = parser.parse_args()

    if args.mode == "save":
        save_checkpoint()

    elif args.mode == "retrieve":
        if not args.thread_id:
            parser.error("--thread-id is required for retrieve mode.")

        retrieve_checkpoint(args.thread_id)


if __name__ == "__main__":
    main()
