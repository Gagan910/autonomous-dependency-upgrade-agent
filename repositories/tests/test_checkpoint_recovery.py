import uuid

import pytest
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from typing_extensions import TypedDict
from datetime import timedelta

from django.utils import timezone

from repositories.models import DependencyAnalysisRun, Repository
from repositories.services.kafka_consumer import (
    claim_dependency_analysis_job,
)

from repositories.agents.checkpointer import get_checkpointer


class RecoveryState(TypedDict):
    status: str
    approval: str


def wait_for_approval(state: RecoveryState):
    decision = interrupt(
        {
            "message": "Approval required",
            "status": state["status"],
        }
    )

    return {
        "approval": decision,
        "status": "resumed",
    }


def build_recovery_test_graph(checkpointer):
    graph = StateGraph(RecoveryState)

    graph.add_node("wait_for_approval", wait_for_approval)

    graph.add_edge(START, "wait_for_approval")
    graph.add_edge("wait_for_approval", END)

    return graph.compile(checkpointer=checkpointer)


@pytest.mark.django_db(transaction=True)
def test_checkpoint_persists_and_resumes_after_recompilation():
    checkpointer = get_checkpointer()

    graph = build_recovery_test_graph(checkpointer)

    thread_id = str(uuid.uuid4())

    config = {
        "configurable": {
            "thread_id": thread_id,
        }
    }

    # First execution: workflow pauses for approval.
    first_result = graph.invoke(
        {
            "status": "waiting",
            "approval": "",
        },
        config=config,
    )

    assert first_result["status"] == "waiting"

    # Confirm the graph is interrupted.
    paused_state = graph.get_state(config)

    assert paused_state.next == ("wait_for_approval",)

    # Simulate a worker restart by compiling a new graph.
    recovered_graph = build_recovery_test_graph(checkpointer)

    # Resume using the same persisted thread ID.
    final_result = recovered_graph.invoke(
        Command(resume="approved"),
        config=config,
    )

    assert final_result["status"] == "resumed"
    assert final_result["approval"] == "approved"

    # Verify the checkpoint now reflects completion.
    completed_state = recovered_graph.get_state(config)

    assert completed_state.values["status"] == "resumed"
    assert completed_state.values["approval"] == "approved"
    assert completed_state.next == ()

@pytest.mark.django_db(transaction=True)
def test_expired_worker_lease_reclaims_and_resumes_checkpoint():
    repository = Repository.objects.create(
        github_id=987654322,
        name="crash-recovery-test",
        full_name="test-owner/crash-recovery-test",
        owner="test-owner",
        github_url="https://github.com/test-owner/crash-recovery-test",
        clone_url="https://github.com/test-owner/crash-recovery-test.git",
        primary_language="Python",
    )

    analysis_run = DependencyAnalysisRun.objects.create(
        repository=repository,
    )

    thread_id = str(analysis_run.thread_id)

    # Worker A claims the job.
    first_claim = claim_dependency_analysis_job(
        repository.id,
        analysis_run.id,
        thread_id,
    )

    assert first_claim["claimed"] is True

    # Worker A starts the workflow and reaches an interrupt.
    checkpointer = get_checkpointer()
    graph_a = build_recovery_test_graph(checkpointer)

    config = {
        "configurable": {
            "thread_id": thread_id,
        }
    }

    graph_a.invoke(
        {
            "status": "waiting",
            "approval": "",
        },
        config=config,
    )

    assert graph_a.get_state(config).next == ("wait_for_approval",)

    # Simulate Worker A crashing: its lease expires without release.
    DependencyAnalysisRun.objects.filter(
        id=analysis_run.id,
    ).update(
        lease_expires_at=timezone.now() - timedelta(minutes=1),
    )

    # Worker B reclaims the same job.
    second_claim = claim_dependency_analysis_job(
        repository.id,
        analysis_run.id,
        thread_id,
    )

    assert second_claim["claimed"] is True
    assert (
        second_claim["processing_token"]
        != first_claim["processing_token"]
    )

    # Worker B resumes the saved checkpoint with the same thread ID.
    graph_b = build_recovery_test_graph(checkpointer)

    result = graph_b.invoke(
        Command(resume="approved"),
        config=config,
    )

    assert result["status"] == "resumed"
    assert result["approval"] == "approved"

    analysis_run.refresh_from_db()

    assert analysis_run.attempt_count == 2
    assert analysis_run.processing_token == second_claim["processing_token"]