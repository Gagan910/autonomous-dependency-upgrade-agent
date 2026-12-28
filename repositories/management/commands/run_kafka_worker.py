
import logging
import signal
from threading import Event

from django.core.management.base import BaseCommand, CommandError

from repositories.services.kafka_consumer import (
    create_dependency_analysis_consumer,
    process_dependency_analysis_job,
)


logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Consume and process dependency analysis jobs from Kafka."

    def handle(self, *args, **options):
        consumer = None
        shutdown_event = Event()

        previous_sigint = signal.getsignal(signal.SIGINT)
        previous_sigterm = signal.getsignal(signal.SIGTERM)

        def request_shutdown(signum, frame):
            self.stdout.write(
                self.style.WARNING(
                    f"Shutdown signal {signum} received. "
                    "Finishing current job..."
                )
            )
            shutdown_event.set()

        signal.signal(signal.SIGINT, request_shutdown)
        signal.signal(signal.SIGTERM, request_shutdown)

        self.stdout.write(
            self.style.SUCCESS(
                "Starting dependency analysis Kafka worker..."
            )
        )

        try:
            consumer = create_dependency_analysis_consumer()

            self.stdout.write(
                self.style.SUCCESS(
                    "Connected to Kafka. Waiting for dependency analysis jobs..."
                )
            )

            while not shutdown_event.is_set():
                batches = consumer.poll(
                    timeout_ms=1000,
                    max_records=1,
                )

                if shutdown_event.is_set():
                    break

                for records in batches.values():
                    for kafka_message in records:
                        try:
                            result = process_dependency_analysis_job(
                                kafka_message.value
                            )

                            if result.get("retryable"):
                                raise CommandError(
                                    f"Analysis run {result['analysis_run_id']} "
                                    "is already being processed by another worker. "
                                    "Stopping without committing the Kafka offset."
                                )

                            # Commit only after successful processing
                            # or safe duplicate detection.
                            consumer.commit()

                            self.stdout.write(
                                self.style.SUCCESS(
                                    f"Processed analysis run "
                                    f"{result['analysis_run_id']} "
                                    f"with status: {result['status']}"
                                )
                            )

                        except Exception as exc:
                            logger.exception(
                                "Kafka job processing failed. "
                                "Offset will not be committed."
                            )

                            raise CommandError(
                                "Kafka job failed. Worker stopped without "
                                "committing the failed message."
                            ) from exc

                        if shutdown_event.is_set():
                            break

        except Exception:
            logger.exception("Kafka worker stopped unexpectedly.")
            raise

        finally:
            if consumer is not None:
                consumer.close(autocommit=False)

            signal.signal(signal.SIGINT, previous_sigint)
            signal.signal(signal.SIGTERM, previous_sigterm)

            self.stdout.write(
                self.style.SUCCESS("Kafka worker stopped.")
            )
