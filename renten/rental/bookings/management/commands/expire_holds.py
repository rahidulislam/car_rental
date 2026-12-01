from typing import Any

from django.core.management.base import BaseCommand

from renten.rental.bookings.services import BookingService
from renten.shared.clock import SystemClock


class Command(BaseCommand):
    help = "Expire bookings whose hold ran out (run every minute until Celery)."

    def handle(self, *args: Any, **options: Any) -> None:
        expired = BookingService(SystemClock()).expire_due_holds()
        self.stdout.write(f"expired {expired} hold(s)")
