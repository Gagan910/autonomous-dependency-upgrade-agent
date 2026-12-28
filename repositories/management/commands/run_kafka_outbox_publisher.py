
import logging
import signal
import threading
import time

from django.core.management.base import BaseCommand, CommandError

from repositories.services.outbox_publisher import (
    publish_pending_outbox_events,
)


logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Continuously publish pending Kafka outbox events."

    def add_arguments(self, parser):
        parser.add_argument(
            "--poll-interval",
            type=float,
            default=2.0,
            help="Seconds to wait when no events are available.",
        )

        parser.add_argument(
            "--batch-size",
            type=int,
            default=10,
            help="Maximum events to publish per polling cycle.",
        )

    def handle(self, *args, **options):
        poll_interval = options["poll_interval"]
        batch_size = options["batch_size"]

        if poll_interval <= 0:
            raise CommandError(
                "--poll-interval must be greater than zero."
            )

        if batch_size <= 0:
            raise CommandError(
                "--batch-size must be greater than zero."
            )

        stop_event = threading.Event()

        def request_shutdown(signum, frame):
            self.stdout.write(
                self.style.WARNING(
                    "Shutdown requested. Finishing current cycle..."
                )
            )
            stop_event.set()

        previous_sigint = signal.signal(
            signal.SIGINT,
            request_shutdown,
        )
        previous_sigterm = signal.signal(
            signal.SIGTERM,
            request_shutdown,
        )

        self.stdout.write(
            self.style.SUCCESS(
                "Kafka outbox publisher started."
            )
        )

        try:
            while not stop_event.is_set():
                try:
                    result = publish_pending_outbox_events(
                        batch_size=batch_size,
                    )

                    if result["published"] > 0 or result["failed"] > 0:
                        self.stdout.write(
                            f"Published: {result['published']}, "
                            f"Failed: {result['failed']}"
                        )

                except Exception:
                    logger.exception(
                        "Outbox publisher polling cycle failed."
                    )

                stop_event.wait(poll_interval)

        finally:
            signal.signal(signal.SIGINT, previous_sigint)
            signal.signal(signal.SIGTERM, previous_sigterm)

            self.stdout.write(
                self.style.SUCCESS(
                    "Kafka outbox publisher stopped."
                )
            )
