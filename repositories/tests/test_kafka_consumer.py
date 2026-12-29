
import threading
import time
import uuid

from datetime import timedelta
from unittest.mock import MagicMock, patch

from django.utils import timezone

from repositories.services.kafka_consumer import (
    renew_processing_lease,
    lease_heartbeat,
    LEASE_RENEWAL_INTERVAL_SECONDS,
)

from datetime import timedelta
from unittest.mock import MagicMock, patch
from django.utils import timezone

from repositories.services.kafka_consumer import (
    claim_dependency_analysis_job,
)
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.test import TestCase

from repositories.models import DependencyAnalysisRun
from repositories.services.kafka_consumer import (
    process_dependency_analysis_job,
)

from django.test import TransactionTestCase

from repositories.models import Repository, DependencyAnalysisRun

from repositories.services.kafka_consumer import (
    claim_dependency_analysis_job,
    renew_processing_lease,
)
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from django.db import close_old_connections, connection



class KafkaConsumerTests(TestCase):

    def setUp(self):
        self.message = {
            "event_type": "dependency_analysis.requested",
            "repository_id": 1,
            "analysis_run_id": 10,
            "thread_id": "test-thread-123",
        }

    def test_rejects_non_dictionary_message(self):
        with self.assertRaisesMessage(
            ValueError, "Kafka message must be a JSON object."
        ):
            process_dependency_analysis_job("invalid")

    def test_rejects_missing_required_fields(self):
        with self.assertRaisesMessage(
            ValueError, "Kafka message is missing required fields."
        ):
            process_dependency_analysis_job({
                "event_type": "dependency_analysis.requested"
            })

    def test_rejects_unsupported_event_type(self):
        message = self.message.copy()
        message["event_type"] = "unsupported.event"

        with self.assertRaisesMessage(
            ValueError, "Unsupported Kafka event type."
        ):
            process_dependency_analysis_job(message)

    def test_rejects_invalid_repository_id(self):
        message = self.message.copy()
        message["repository_id"] = True

        with self.assertRaisesMessage(
            ValueError, "Invalid repository_id."
        ):
            process_dependency_analysis_job(message)

    def test_rejects_invalid_analysis_run_id(self):
        message = self.message.copy()
        message["analysis_run_id"] = 0

        with self.assertRaisesMessage(
            ValueError, "Invalid analysis_run_id."
        ):
            process_dependency_analysis_job(message)

    def test_rejects_invalid_thread_id(self):
        message = self.message.copy()
        message["thread_id"] = " "

        with self.assertRaisesMessage(
            ValueError, "Invalid thread_id."
        ):
            process_dependency_analysis_job(message)

    @patch(
        "repositories.services.kafka_consumer.DependencyAnalysisRun.objects"
    )
    def test_rejects_unmatched_analysis_run(self, objects):
        objects.select_for_update.return_value.select_related.return_value.filter.return_value.first.return_value = None

        with self.assertRaisesMessage(
            ValueError,
            "Analysis run does not match the supplied repository and thread identifiers.",
        ):
            process_dependency_analysis_job(self.message)

    @patch(
        "repositories.services.kafka_consumer.build_dependency_graph"
    )
    @patch(
        "repositories.services.kafka_consumer.get_checkpointer"
    )
    @patch(
        "repositories.services.kafka_consumer.DependencyAnalysisRun.objects"
    )
    def test_skips_completed_run(
        self,
        objects,
        get_checkpointer,
        build_graph,
    ):
        run = MagicMock()
        run.id = 10
        run.status = "completed"

        objects.select_for_update.return_value.select_related.return_value.filter.return_value.first.return_value = run

        result = process_dependency_analysis_job(self.message)

        self.assertEqual(result["status"], "completed")
        self.assertTrue(result["skipped"])
        get_checkpointer.assert_not_called()
        build_graph.assert_not_called()

    @patch(
        "repositories.services.kafka_consumer.Repository.objects"
    )
    @patch(
        "repositories.services.kafka_consumer.DependencyAnalysisRun.objects"
    )
    @patch(
        "repositories.services.kafka_consumer.build_dependency_graph"
    )
    @patch(
        "repositories.services.kafka_consumer.get_checkpointer"
    )
    def test_executes_valid_analysis_job(
        self,
        get_checkpointer,
        build_graph,
        run_objects,
        repository_objects,
    ):
        run = MagicMock()
        run.id = 10
        run.status = "running"
        run.thread_id = "test-thread-123"
        run.processing_token = None
        run.lease_expires_at = None
        run.attempt_count = 0
        run.error_message = ""

        run_objects.select_for_update.return_value.select_related.return_value.filter.return_value.first.return_value = run
        run_objects.select_for_update.return_value.filter.return_value.first.return_value = run
        run_objects.select_for_update.return_value.get.return_value = run

        repository_objects.filter.return_value.exists.return_value = True

        graph = MagicMock()
        graph.invoke.return_value = {"analysis_status": "completed"}
        graph.get_state.return_value = SimpleNamespace(
            next=(),
            values={},
            tasks=(),
        )

        build_graph.return_value = graph

        result = process_dependency_analysis_job(self.message)

        self.assertEqual(result["status"], "completed")
        self.assertFalse(result["skipped"])

        graph.invoke.assert_called_once()
        get_checkpointer.assert_called_once()
        run.save.assert_called()

    @patch(
        "repositories.services.kafka_consumer.Repository.objects"
    )
    @patch(
        "repositories.services.kafka_consumer.DependencyAnalysisRun.objects"
    )
    def test_rejects_inactive_repository(
        self,
        run_objects,
        repository_objects,
    ):
        run = MagicMock()
        run.id = 10
        run.status = "running"
        run.thread_id = "test-thread-123"

        run_objects.select_for_update.return_value.select_related.return_value.filter.return_value.first.return_value = run
        repository_objects.filter.return_value.exists.return_value = False

        with self.assertRaisesMessage(
            ValueError, "Repository is missing or inactive."
        ):
            process_dependency_analysis_job(self.message)


    @patch(
        "repositories.services.kafka_consumer.Repository.objects"
    )
    @patch(
        "repositories.services.kafka_consumer.DependencyAnalysisRun.objects"
    )
    def test_active_lease_prevents_duplicate_processing(
        self,
        run_objects,
        repository_objects,
    ):
        run = MagicMock()
        run.id = 10
        run.status = "running"
        run.processing_token = "existing-worker-token"
        run.lease_expires_at = timezone.now() + timedelta(minutes=5)

        run_objects.select_for_update.return_value.select_related.return_value.filter.return_value.first.return_value = run
        repository_objects.filter.return_value.exists.return_value = True

        result = claim_dependency_analysis_job(
            repository_id=1,
            analysis_run_id=10,
            thread_id="test-thread-123",
        )

        self.assertFalse(result["claimed"])
        self.assertEqual(result["reason"], "already_processing")
        run.save.assert_not_called()

    @patch(
        "repositories.services.kafka_consumer.Repository.objects"
    )
    @patch(
        "repositories.services.kafka_consumer.DependencyAnalysisRun.objects"
    )
    def test_expired_lease_can_be_reclaimed(
        self,
        run_objects,
        repository_objects,
    ):
        run = MagicMock()
        run.id = 10
        run.status = "running"
        run.processing_token = "expired-worker-token"
        run.lease_expires_at = timezone.now() - timedelta(minutes=5)
        run.attempt_count = 2

        run_objects.select_for_update.return_value.select_related.return_value.filter.return_value.first.return_value = run
        repository_objects.filter.return_value.exists.return_value = True

        result = claim_dependency_analysis_job(
            repository_id=1,
            analysis_run_id=10,
            thread_id="test-thread-123",
        )

        self.assertTrue(result["claimed"])
        self.assertEqual(result["analysis_run_id"], 10)
        self.assertIsNotNone(result["processing_token"])
        self.assertEqual(run.attempt_count, 3)
        run.save.assert_called_once()

    @patch(
        "repositories.services.kafka_consumer.DependencyAnalysisRun.objects"
    )
    def test_renew_processing_lease_success(self, objects):
        objects.filter.return_value.update.return_value = 1

        token = uuid.uuid4()

        result = renew_processing_lease(
            analysis_run_id=10,
            processing_token=token,
        )

        self.assertTrue(result)

        filters = objects.filter.call_args.kwargs

        self.assertEqual(filters["id"], 10)
        self.assertEqual(filters["processing_token"], token)
        self.assertIn("lease_expires_at__gt", filters)

        update_fields = objects.filter.return_value.update.call_args.kwargs

        self.assertIn("lease_expires_at", update_fields)
        self.assertIn("updated_at", update_fields)

    @patch(
        "repositories.services.kafka_consumer.DependencyAnalysisRun.objects"
    )
    def test_renew_processing_lease_fails_when_lease_is_lost(
        self,
        objects,
    ):
        objects.filter.return_value.update.return_value = 0

        result = renew_processing_lease(
            analysis_run_id=10,
            processing_token=uuid.uuid4(),
        )

        self.assertFalse(result)

    @patch(
        "repositories.services.kafka_consumer.DependencyAnalysisRun.objects"
    )
    def test_renew_processing_lease_uses_current_token(
        self,
        objects,
    ):
        objects.filter.return_value.update.return_value = 0

        token = uuid.uuid4()

        renew_processing_lease(
            analysis_run_id=10,
            processing_token=token,
        )

        filters = objects.filter.call_args.kwargs

        self.assertEqual(filters["id"], 10)
        self.assertEqual(filters["processing_token"], token)
        self.assertIn("lease_expires_at__gt", filters)

    @patch(
        "repositories.services.kafka_consumer.renew_processing_lease"
    )
    @patch(
        "repositories.services.kafka_consumer.LEASE_RENEWAL_INTERVAL_SECONDS",
        0.01,
    )
    def test_heartbeat_stops_when_lease_is_lost(
        self,
        renew_lease,
    ):
        renew_lease.return_value = False

        stop_event = threading.Event()
        token = uuid.uuid4()

        worker = threading.Thread(
            target=lease_heartbeat,
            args=(10, token, stop_event),
        )

        worker.start()
        worker.join(timeout=2)

        self.assertFalse(
            worker.is_alive(),
            "Heartbeat should stop when lease renewal fails.",
        )

        renew_lease.assert_called_once_with(10, token)


class DatabaseLeaseTests(TransactionTestCase):

    def setUp(self):
        self.repository = Repository.objects.create(
            github_id=987654321,
            name="lease-test-repository",
            full_name="test-owner/lease-test-repository",
            owner="test-owner",
            github_url="https://github.com/test-owner/lease-test-repository",
            clone_url="https://github.com/test-owner/lease-test-repository.git",
            primary_language="Python",
        )

        self.analysis_run = DependencyAnalysisRun.objects.create(
            repository=self.repository,
        )

        self.repository_id = self.repository.id
        self.analysis_run_id = self.analysis_run.id
        self.thread_id = str(self.analysis_run.thread_id)

    def test_database_lease_renewal_extends_expiration(self):
        claim = claim_dependency_analysis_job(
            self.repository_id,
            self.analysis_run_id,
            self.thread_id,
        )

        self.assertTrue(claim["claimed"])
        token = claim["processing_token"]

        # Move the current expiry earlier, but keep the lease valid.
        earlier_expiration = timezone.now() + timedelta(seconds=30)

        DependencyAnalysisRun.objects.filter(
            id=self.analysis_run_id,
            processing_token=token,
        ).update(
            lease_expires_at=earlier_expiration,
        )

        self.analysis_run.refresh_from_db()
        original_expiration = self.analysis_run.lease_expires_at

        renewed = renew_processing_lease(
            self.analysis_run_id,
            token,
        )

        self.assertTrue(renewed)

        self.analysis_run.refresh_from_db()

        self.assertGreater(
            self.analysis_run.lease_expires_at,
            original_expiration,
        )

    def test_expired_lease_cannot_be_renewed(self):
        claim = claim_dependency_analysis_job(
            self.repository_id,
            self.analysis_run_id,
            self.thread_id,
        )

        token = claim["processing_token"]

        DependencyAnalysisRun.objects.filter(
            id=self.analysis_run_id,
        ).update(
            lease_expires_at=timezone.now() - timedelta(minutes=1),
        )

        renewed = renew_processing_lease(
            self.analysis_run_id,
            token,
        )

        self.assertFalse(renewed)

    def test_stale_token_cannot_renew_new_workers_lease(self):
        claim = claim_dependency_analysis_job(
            self.repository_id,
            self.analysis_run_id,
            self.thread_id,
        )

        old_token = claim["processing_token"]

        new_token = uuid.uuid4()

        DependencyAnalysisRun.objects.filter(
            id=self.analysis_run_id,
        ).update(
            processing_token=new_token,
        )

        renewed = renew_processing_lease(
            self.analysis_run_id,
            old_token,
        )

        self.assertFalse(renewed)

        self.analysis_run.refresh_from_db()

        self.assertEqual(
            self.analysis_run.processing_token,
            new_token,
        )

    def test_second_worker_cannot_claim_active_lease(self):
        first_claim = claim_dependency_analysis_job(
            self.repository_id,
            self.analysis_run_id,
            self.thread_id,
        )

        second_claim = claim_dependency_analysis_job(
            self.repository_id,
            self.analysis_run_id,
            self.thread_id,
        )

        self.assertTrue(first_claim["claimed"])
        self.assertFalse(second_claim["claimed"])

        self.assertEqual(
            second_claim["reason"],
            "already_processing",
        )

        self.analysis_run.refresh_from_db()

        self.assertEqual(
            self.analysis_run.processing_token,
            first_claim["processing_token"],
        )


    def test_two_workers_cannot_claim_same_job_concurrently(self):
        if connection.vendor != "postgresql":
            self.skipTest(
                "This concurrency test requires PostgreSQL row locking."
            )

        barrier = Barrier(2)

        def attempt_claim():
            # Ensure this worker uses its own database connection.
            close_old_connections()

            try:
                barrier.wait(timeout=10)

                return claim_dependency_analysis_job(
                    repository_id=self.repository_id,
                    analysis_run_id=self.analysis_run_id,
                    thread_id=self.thread_id,
                )
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [
                executor.submit(attempt_claim),
                executor.submit(attempt_claim),
            ]

            results = [
                future.result(timeout=30)
                for future in futures
            ]

        successful_claims = [
            result for result in results
            if result["claimed"]
        ]

        rejected_claims = [
            result for result in results
            if not result["claimed"]
        ]

        self.assertEqual(len(successful_claims), 1)
        self.assertEqual(len(rejected_claims), 1)

        self.assertEqual(
            rejected_claims[0]["reason"],
            "already_processing",
        )

        self.analysis_run.refresh_from_db()

        self.assertEqual(
            self.analysis_run.processing_token,
            successful_claims[0]["processing_token"],
        )

        self.assertEqual(
            self.analysis_run.attempt_count,
            1,
        )


    def test_consumer_resumes_checkpoint_after_worker_crash(self):
        from langgraph.graph import END, START, StateGraph
        from repositories.agents.checkpointer import get_checkpointer

        first_node_calls = []
        second_node_calls = []

        def first_node(state):
            first_node_calls.append("executed")
            return {"progress": "first_node_completed"}

        def second_node(state):
            second_node_calls.append("executed")

            # Simulate Worker A crashing during the second node.
            if len(second_node_calls) == 1:
                raise RuntimeError("Simulated worker crash")

            return {"analysis_status": "completed"}

        workflow = StateGraph(dict)
        workflow.add_node("first_node", first_node)
        workflow.add_node("second_node", second_node)
        workflow.add_edge(START, "first_node")
        workflow.add_edge("first_node", "second_node")
        workflow.add_edge("second_node", END)

        checkpointer = get_checkpointer()
        graph = workflow.compile(checkpointer=checkpointer)

        config = {
            "configurable": {
                "thread_id": self.thread_id,
            }
        }

        # Worker A claims the job.
        first_claim = claim_dependency_analysis_job(
            self.repository_id,
            self.analysis_run_id,
            self.thread_id,
        )

        self.assertTrue(first_claim["claimed"])

        # Worker A executes the first node, then crashes.
        with self.assertRaisesRegex(RuntimeError, "Simulated worker crash"):
            graph.invoke(
                {
                    "repository_id": self.repository_id,
                    "analysis_run_id": self.analysis_run_id,
                },
                config=config,
            )

        self.assertEqual(len(first_node_calls), 1)
        self.assertEqual(len(second_node_calls), 1)

        # Inspect the checkpoint left by the crashed worker.
        crashed_state = graph.get_state(config)

        print("\n--- CHECKPOINT AFTER CRASH ---")
        print("Values:", crashed_state.values)
        print("Next:", crashed_state.next)
        print("Tasks:", crashed_state.tasks)
        print("Checkpoint config:", crashed_state.config)

        # Simulate process termination: the lease expires.
        DependencyAnalysisRun.objects.filter(
            id=self.analysis_run_id,
        ).update(
            lease_expires_at=timezone.now() - timedelta(minutes=1),
        )

        # Worker B processes the same Kafka message.
        message = {
            "event_type": "dependency_analysis.requested",
            "repository_id": self.repository_id,
            "analysis_run_id": self.analysis_run_id,
            "thread_id": self.thread_id,
        }

        with patch(
            "repositories.services.kafka_consumer.get_checkpointer",
            return_value=checkpointer,
        ), patch(
            "repositories.services.kafka_consumer.build_dependency_graph",
            return_value=graph,
        ):
            result = process_dependency_analysis_job(message)

        self.assertEqual(result["status"], "completed")
        self.assertFalse(result["skipped"])

        # The checkpoint must prevent the first node from running again.
        self.assertEqual(len(first_node_calls), 1)

        # The second node runs again and completes.
        self.assertEqual(len(second_node_calls), 2)

        self.analysis_run.refresh_from_db()

        self.assertEqual(self.analysis_run.status, "completed")
        self.assertEqual(self.analysis_run.attempt_count, 2)
        self.assertIsNone(self.analysis_run.processing_token)
        self.assertIsNone(self.analysis_run.lease_expires_at)


    def test_consumer_preserves_pending_human_approval_after_crash(self):
        from langgraph.graph import StateGraph, START, END
        from langgraph.types import interrupt
        from repositories.agents.checkpointer import get_checkpointer

        node_calls = []

        def approval_node(state):
            node_calls.append("executed")

            interrupt({
                "type": "human_approval",
                "message": "Approval required",
            })

            return {"status": "approved"}

        workflow = StateGraph(dict)
        workflow.add_node("approval_node", approval_node)
        workflow.add_edge(START, "approval_node")
        workflow.add_edge("approval_node", END)

        checkpointer = get_checkpointer()
        graph = workflow.compile(checkpointer=checkpointer)

        config = {
            "configurable": {
                "thread_id": self.thread_id,
            }
        }

        # Worker A claims the job.
        first_claim = claim_dependency_analysis_job(
            self.repository_id,
            self.analysis_run_id,
            self.thread_id,
        )

        self.assertTrue(first_claim["claimed"])

        # Worker A reaches the human approval interrupt.
        graph.invoke(
            {
                "repository_id": self.repository_id,
                "analysis_run_id": self.analysis_run_id,
            },
            config=config,
        )

        paused_state = graph.get_state(config)

        self.assertTrue(paused_state.next)
        self.assertTrue(
            any(task.interrupts for task in paused_state.tasks)
        )
        self.assertEqual(len(node_calls), 1)

        # Simulate Worker A crashing before updating the database status.
        DependencyAnalysisRun.objects.filter(
            id=self.analysis_run_id,
        ).update(
            lease_expires_at=timezone.now() - timedelta(minutes=1),
        )

        message = {
            "event_type": "dependency_analysis.requested",
            "repository_id": self.repository_id,
            "analysis_run_id": self.analysis_run_id,
            "thread_id": self.thread_id,
        }

        # Worker B receives the same message.
        with patch(
            "repositories.services.kafka_consumer.get_checkpointer",
            return_value=checkpointer,
        ), patch(
            "repositories.services.kafka_consumer.build_dependency_graph",
            return_value=graph,
        ):
            result = process_dependency_analysis_job(message)

        self.assertEqual(result["status"], "waiting_for_approval")
        self.assertFalse(result["skipped"])

        # Worker B must not execute the approval node again.
        self.assertEqual(len(node_calls), 1)

        final_state = graph.get_state(config)
        self.assertTrue(final_state.next)

        self.analysis_run.refresh_from_db()

        self.assertEqual(
            self.analysis_run.status,
            "waiting_for_approval",
        )
        self.assertEqual(self.analysis_run.attempt_count, 2)
        self.assertIsNone(self.analysis_run.processing_token)
        self.assertIsNone(self.analysis_run.lease_expires_at)


    def test_consumer_does_not_rerun_completed_checkpoint(self):
        from langgraph.graph import END, START, StateGraph
        from repositories.agents.checkpointer import get_checkpointer

        node_calls = []

        def completed_node(state):
            node_calls.append("executed")
            return {"analysis_status": "completed"}

        workflow = StateGraph(dict)
        workflow.add_node("completed_node", completed_node)
        workflow.add_edge(START, "completed_node")
        workflow.add_edge("completed_node", END)

        checkpointer = get_checkpointer()
        graph = workflow.compile(checkpointer=checkpointer)

        config = {
            "configurable": {
                "thread_id": self.thread_id,
            }
        }

        # Create an already-completed LangGraph checkpoint.
        graph.invoke(
            {
                "repository_id": self.repository_id,
                "analysis_run_id": self.analysis_run_id,
            },
            config=config,
        )

        self.assertEqual(len(node_calls), 1)

        # Keep the database run eligible for processing.
        message = {
            "event_type": "dependency_analysis.requested",
            "repository_id": self.repository_id,
            "analysis_run_id": self.analysis_run_id,
            "thread_id": self.thread_id,
        }

        with patch(
            "repositories.services.kafka_consumer.get_checkpointer",
            return_value=checkpointer,
        ), patch(
            "repositories.services.kafka_consumer.build_dependency_graph",
            return_value=graph,
        ):
            result = process_dependency_analysis_job(message)

        self.assertEqual(result["status"], "completed")
        self.assertFalse(result["skipped"])

        # The completed checkpoint must not execute the node again.
        self.assertEqual(len(node_calls), 1)

        self.analysis_run.refresh_from_db()

        self.assertEqual(self.analysis_run.status, "completed")
        self.assertIsNone(self.analysis_run.processing_token)
        self.assertIsNone(self.analysis_run.lease_expires_at)
