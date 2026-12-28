
from unittest.mock import MagicMock, patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase


class KafkaWorkerTests(SimpleTestCase):

    @patch("repositories.management.commands.run_kafka_worker.signal.signal")
    @patch("repositories.management.commands.run_kafka_worker.signal.getsignal")
    @patch("repositories.management.commands.run_kafka_worker.process_dependency_analysis_job")
    @patch("repositories.management.commands.run_kafka_worker.create_dependency_analysis_consumer")
    def test_successful_processing_commits_offset(
        self,
        mock_create_consumer,
        mock_process_job,
        mock_getsignal,
        mock_signal,
    ):
        consumer = MagicMock()
        mock_create_consumer.return_value = consumer

        consumer.poll.side_effect = [
            {
                "partition": [
                    MagicMock(value={"analysis_run_id": 1})
                ]
            },
            KeyboardInterrupt(),
        ]

        mock_process_job.return_value = {
            "analysis_run_id": 1,
            "status": "completed",
        }

        with self.assertRaises(KeyboardInterrupt):
            call_command("run_kafka_worker")

        mock_process_job.assert_called_once()
        consumer.commit.assert_called_once()
        consumer.close.assert_called_once_with(autocommit=False)

    @patch("repositories.management.commands.run_kafka_worker.signal.signal")
    @patch("repositories.management.commands.run_kafka_worker.signal.getsignal")
    @patch("repositories.management.commands.run_kafka_worker.process_dependency_analysis_job")
    @patch("repositories.management.commands.run_kafka_worker.create_dependency_analysis_consumer")
    def test_failed_processing_does_not_commit_offset(
        self,
        mock_create_consumer,
        mock_process_job,
        mock_getsignal,
        mock_signal,
    ):
        consumer = MagicMock()
        mock_create_consumer.return_value = consumer

        consumer.poll.return_value = {
            "partition": [
                MagicMock(value={"analysis_run_id": 1})
            ]
        }

        mock_process_job.side_effect = RuntimeError("Processing failed")

        with self.assertRaises(CommandError):
            call_command("run_kafka_worker")

        consumer.commit.assert_not_called()
        consumer.close.assert_called_once_with(autocommit=False)

    @patch("repositories.management.commands.run_kafka_worker.signal.signal")
    @patch("repositories.management.commands.run_kafka_worker.signal.getsignal")
    @patch("repositories.management.commands.run_kafka_worker.process_dependency_analysis_job")
    @patch("repositories.management.commands.run_kafka_worker.create_dependency_analysis_consumer")
    def test_commit_failure_stops_worker(
        self,
        mock_create_consumer,
        mock_process_job,
        mock_getsignal,
        mock_signal,
    ):
        consumer = MagicMock()
        mock_create_consumer.return_value = consumer

        consumer.poll.return_value = {
            "partition": [
                MagicMock(value={"analysis_run_id": 1})
            ]
        }

        mock_process_job.return_value = {
            "analysis_run_id": 1,
            "status": "completed",
        }

        consumer.commit.side_effect = RuntimeError("Commit failed")

        with self.assertRaises(CommandError):
            call_command("run_kafka_worker")

        consumer.commit.assert_called_once()
        consumer.close.assert_called_once_with(autocommit=False)


    @patch("repositories.management.commands.run_kafka_worker.signal.signal")
    @patch("repositories.management.commands.run_kafka_worker.signal.getsignal")
    @patch("repositories.management.commands.run_kafka_worker.process_dependency_analysis_job")
    @patch("repositories.management.commands.run_kafka_worker.create_dependency_analysis_consumer")
    def test_retryable_duplicate_does_not_commit_offset(
        self,
        mock_create_consumer,
        mock_process_job,
        mock_getsignal,
        mock_signal,
    ):
        consumer = MagicMock()
        mock_create_consumer.return_value = consumer

        consumer.poll.return_value = {
            "partition": [
                MagicMock(value={"analysis_run_id": 1})
            ]
        }

        mock_process_job.return_value = {
            "analysis_run_id": 1,
            "status": "already_processing",
            "skipped": True,
            "retryable": True,
        }

        with self.assertRaises(CommandError):
            call_command("run_kafka_worker")

        mock_process_job.assert_called_once()
        consumer.commit.assert_not_called()
        consumer.close.assert_called_once_with(autocommit=False)

    @patch("repositories.management.commands.run_kafka_worker.signal.signal")
    @patch("repositories.management.commands.run_kafka_worker.signal.getsignal")
    @patch("repositories.management.commands.run_kafka_worker.process_dependency_analysis_job")
    @patch("repositories.management.commands.run_kafka_worker.create_dependency_analysis_consumer")
    def test_completed_duplicate_commits_offset_safely(
        self,
        mock_create_consumer,
        mock_process_job,
        mock_getsignal,
        mock_signal,
    ):
        consumer = MagicMock()
        mock_create_consumer.return_value = consumer

        consumer.poll.side_effect = [
            {
                "partition": [
                    MagicMock(value={"analysis_run_id": 1})
                ]
            },
            KeyboardInterrupt(),
        ]

        mock_process_job.return_value = {
            "analysis_run_id": 1,
            "status": "completed",
            "skipped": True,
            "retryable": False,
        }

        with self.assertRaises(KeyboardInterrupt):
            call_command("run_kafka_worker")

        mock_process_job.assert_called_once()
        consumer.commit.assert_called_once()
        consumer.close.assert_called_once_with(autocommit=False)
