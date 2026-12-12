"""Deliver pending outbox events to their subscribers (for example the
booking confirmation email). Run it every minute from cron, like
``expire_holds`` and ``reconcile_payments``."""

from typing import Any

from django.core.management.base import BaseCommand

from renten.shared.clock import SystemClock
from renten.shared.outbox.services import relay_pending


class Command(BaseCommand):
    help = "Deliver pending outbox events to their subscribers."

    def handle(self, *args: Any, **options: Any) -> None:
        result = relay_pending(clock=SystemClock())
        self.stdout.write(
            f"published {result.published}, retrying {result.retrying}, "
            f"failed {result.failed}"
        )
