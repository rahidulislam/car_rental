from typing import Any

from django.core.management.base import BaseCommand

from renten.rental.payments.services import PaymentService
from renten.shared.clock import SystemClock


class Command(BaseCommand):
    help = (
        "Ask the gateway about pending online payments whose customer never "
        "came back (run every 10 minutes until Celery)."
    )

    def handle(self, *args: Any, **options: Any) -> None:
        counts = PaymentService(SystemClock()).reconcile()
        self.stdout.write(", ".join(f"{k} {v}" for k, v in counts.items()))
