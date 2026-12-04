"""Booking events: public contracts (adding an optional field keeps the
version; anything else is a new version). IDs and amounts only, never
personal data."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from renten.shared.outbox.events import event


@event("booking.held", version=1)
@dataclass(frozen=True)
class BookingHeldV1:
    event_id: UUID
    occurred_at: datetime
    tenant: str
    booking_id: UUID
    booking_ref: str
    hold_expires_at: datetime


@event("booking.confirmed", version=1)
@dataclass(frozen=True)
class BookingConfirmedV1:
    event_id: UUID
    occurred_at: datetime
    tenant: str
    booking_id: UUID
    booking_ref: str
    channel: str
    period_start: datetime
    period_end: datetime
    total_paisa: int  # what the customer pays: rental, driver, extras, deposit
    deposit_paisa: int  # refundable part of total_paisa


@event("booking.expired", version=1)
@dataclass(frozen=True)
class BookingExpiredV1:
    event_id: UUID
    occurred_at: datetime
    tenant: str
    booking_id: UUID
    booking_ref: str


@event("booking.cancelled", version=1)
@dataclass(frozen=True)
class BookingCancelledV1:
    event_id: UUID
    occurred_at: datetime
    tenant: str
    booking_id: UUID
    booking_ref: str
    refund_paisa: int  # what the policy returns, deposit included
    deposit_refund_paisa: int  # the deposit part of refund_paisa
