"""Customer events: public contracts. IDs only, never personal data."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from renten.shared.outbox.events import event


@event("customer.bookings_link_requested", version=1)
@dataclass(frozen=True)
class BookingsLinkRequestedV1:
    """Someone asked for a link to this customer's bookings (My bookings).
    The link goes only to the email address on file."""

    event_id: UUID
    occurred_at: datetime
    tenant: str
    customer_id: UUID
