
from django.test import TransactionTestCase

from langgraph.graph import StateGraph, START, END
from langgraph.types import Command

from repositories.models import Repository, DependencyAnalysisRun
from repositories.services.constraint_approval_service import (
    ConstraintApprovalService,
)
from repositories.agents.checkpointer import get_checkpointer
from repositories.agents.graph import wait_for_human_approval
from repositories.agents.nodes import load_constraint_approval_decisions
from repositories.agents.state import DependencyAgentState


class HumanApprovalInterruptTests(TransactionTestCase):

    def setUp(self):
        self.repository = Repository.objects.create(
            github_id=987654322,
            name="approval-test-repo",
            full_name="test-owner/approval-test-repo",
            owner="test-owner",
            github_url=(
                "https://github.com/test-owner/approval-test-repo"
            ),
            clone_url=(
                "https://github.com/test-owner/"
                "approval-test-repo.git"
            ),
            default_branch="main",
        )

        self.analysis_run = DependencyAnalysisRun.objects.create(
            repository=self.repository,
        )

        approvals = ConstraintApprovalService.save_proposals(
            repository_id=self.repository.id,
            analysis_run_id=self.analysis_run.id,
            proposals=[
                {
                    "package": "requests",
                    "version": "2.32.5",
                    "dependency_file_id": None,
                    "proposal": {
                        "current_constraint": ">=2.0",
                        "proposed_constraint": "==2.32.5",
                    },
                }
            ],
            source_content="requests>=2.0\n",
        )

        self.approval = approvals[0]
        self.thread_id = str(self.analysis_run.thread_id)

        self.config = {
            "configurable": {
                "thread_id": self.thread_id,
            }
        }

    def build_test_graph(self):
        graph = StateGraph(DependencyAgentState)

        graph.add_node(
            "waiting_for_approval",
            wait_for_human_approval,
        )

        graph.add_node(
            "load_constraint_decisions",
            load_constraint_approval_decisions,
        )

        graph.add_edge(START, "waiting_for_approval")
        graph.add_edge(
            "waiting_for_approval",
            "load_constraint_decisions",
        )
        graph.add_edge("load_constraint_decisions", END)

        return graph.compile(
            checkpointer=get_checkpointer()
        )

    def test_graph_pauses_and_resumes_after_approval(self):
        graph = self.build_test_graph()

        initial_state = {
            "repository_id": self.repository.id,
            "analysis_run_id": self.analysis_run.id,
            "approval_record_ids": [self.approval.id],
        }

        # Start graph and verify interrupt.
        graph.invoke(
            initial_state,
            config=self.config,
        )

        paused_state = graph.get_state(self.config)

        self.assertTrue(paused_state.next)
        self.assertIn(
            "waiting_for_approval",
            paused_state.next,
        )

        # Save human approval.
        ConstraintApprovalService.review_proposal(
            approval_id=self.approval.id,
            repository_id=self.repository.id,
            decision="approved",
            reviewed_by="integration-test",
        )

        # Resume the original graph.
        result = graph.invoke(
            Command(
                resume={
                    "approval_id": self.approval.id,
                    "decision": "approved",
                }
            ),
            config=self.config,
        )

        final_state = graph.get_state(self.config)

        self.assertFalse(final_state.next)

        self.assertEqual(
            result["analysis_status"],
            "approval_decisions_loaded",
        )

        self.assertEqual(
            len(result["approved_constraint_changes"]),
            1,
        )

        self.assertEqual(
            result["rejected_constraint_changes"],
            [],
        )
