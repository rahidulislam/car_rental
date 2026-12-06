"""Payment events: public contracts (adding an optional field keeps the
version; anything else is a new version). IDs and amounts only, never
personal data or gateway credentials."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from renten.shared.outbox.events import event


@event("payment.succeeded", version=1)
@dataclass(frozen=True)
class PaymentSucceededV1:
    event_id: UUID
    occurred_at: datetime
    tenant: str
    payment_id: UUID
    booking_id: UUID
    booking_ref: str
    gateway: str
    method: str
    amount_paisa: int
    late: bool  # paid after the hold lapsed


@event("payment.refund_due", version=1)
@dataclass(frozen=True)
class PaymentRefundDueV1:
    """Money arrived that no booking can keep: staff must refund it by hand
    (EPS has no refund API). Notifications alert managers from this event."""

    event_id: UUID
    occurred_at: datetime
    tenant: str
    payment_id: UUID
    booking_id: UUID
    booking_ref: str
    gateway: str
    amount_paisa: int
    reason: str
