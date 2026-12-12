"""Outbox subscribers. Registered when the app loads (``apps.ready``)."""

from __future__ import annotations

from uuid import UUID

from renten.rental.notifications.services import NotificationService
from renten.shared.clock import Clock, SystemClock
from renten.shared.outbox.handlers import Envelope, subscribe


def clock() -> Clock:
    """The time source for handlers; tests patch this."""
    return SystemClock()


@subscribe("booking.confirmed", 1)
def email_booking_confirmed(envelope: Envelope) -> None:
    NotificationService(clock()).booking_confirmed(
        envelope.event_id, UUID(envelope.payload["booking_id"])
    )


@subscribe("customer.bookings_link_requested", 1)
def email_bookings_link(envelope: Envelope) -> None:
    NotificationService(clock()).bookings_link(
        envelope.event_id, UUID(envelope.payload["customer_id"])
    )
