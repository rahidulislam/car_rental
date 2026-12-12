"""Outbox subscribers. Registered when the app loads (``apps.ready``)."""

from __future__ import annotations

from uuid import UUID

from renten.rental.notifications.services import NotificationService
from renten.shared.clock import SystemClock
from renten.shared.outbox.handlers import Envelope, subscribe


@subscribe("booking.confirmed", 1)
def email_booking_confirmed(envelope: Envelope) -> None:
    NotificationService(SystemClock()).booking_confirmed(
        envelope.event_id, UUID(envelope.payload["booking_id"])
    )
