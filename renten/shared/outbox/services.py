"""Writing events to the outbox and relaying them to subscribers."""

from __future__ import annotations

import dataclasses
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from django.db import transaction

from renten.shared.clock import Clock
from renten.shared.outbox.events import EventType, event_type_of
from renten.shared.outbox.handlers import Envelope, HandlerRegistry, handlers
from renten.shared.outbox.models import OutboxEvent

if TYPE_CHECKING:
    from _typeshed import DataclassInstance

logger = logging.getLogger(__name__)

RETRY_BASE_DELAY = timedelta(seconds=30)
RETRY_MAX_DELAY = timedelta(hours=1)
MAX_ATTEMPTS = 10
_MAX_ERROR_LENGTH = 2000


class OutboxError(RuntimeError):
    pass


def publish(event: DataclassInstance) -> OutboxEvent:
    """Store ``event`` in the current transaction; it commits or rolls back
    with the state change it describes."""
    event_type = event_type_of(event)
    if not transaction.get_connection().in_atomic_block:
        raise OutboxError("publish() must run inside transaction.atomic()")
    payload = dataclasses.asdict(event)
    occurred_at: datetime = payload["occurred_at"]
    if occurred_at.utcoffset() is None:
        raise ValueError("occurred_at must be timezone-aware")
    return OutboxEvent.objects.create(
        event_id=payload["event_id"],
        name=event_type.name,
        version=event_type.version,
        payload=payload,
        occurred_at=occurred_at,
        available_at=occurred_at,
    )


def retry_delay(attempts: int) -> timedelta:
    """Exponential backoff after ``attempts`` failures: 30 s, 1 min, 2 min…"""
    # Cap the exponent so a large attempt count cannot overflow timedelta.
    factor = 1 << min(max(attempts - 1, 0), 16)
    return min(RETRY_BASE_DELAY * factor, RETRY_MAX_DELAY)


@dataclass(frozen=True, slots=True)
class RelayResult:
    published: int = 0
    retrying: int = 0
    failed: int = 0


def relay_pending(
    *,
    clock: Clock,
    registry: HandlerRegistry = handlers,
    batch_size: int = 100,
    max_attempts: int = MAX_ATTEMPTS,
) -> RelayResult:
    """Deliver due events to their handlers, oldest first.

    Each event is claimed with SKIP LOCKED and settled in its own
    transaction: several relays can run at once without delivering the same
    event concurrently, and a relay killed mid-batch loses at most the one
    event it was delivering (which is then retried).
    """
    now = clock.now()
    counts = {status: 0 for status in OutboxEvent.Status}
    for _ in range(batch_size):
        with transaction.atomic():
            row = (
                OutboxEvent.objects.select_for_update(skip_locked=True)
                .filter(status=OutboxEvent.Status.PENDING, available_at__lte=now)
                .order_by("id")
                .first()
            )
            if row is None:
                break
            _deliver(row, registry, now, max_attempts)
        counts[OutboxEvent.Status(row.status)] += 1
    return RelayResult(
        published=counts[OutboxEvent.Status.PUBLISHED],
        retrying=counts[OutboxEvent.Status.PENDING],
        failed=counts[OutboxEvent.Status.FAILED],
    )


def _deliver(
    row: OutboxEvent, registry: HandlerRegistry, now: datetime, max_attempts: int
) -> None:
    envelope = Envelope(
        event_id=row.event_id,
        name=row.name,
        version=row.version,
        occurred_at=row.occurred_at,
        payload=row.payload,
    )
    row.attempts += 1
    try:
        # A savepoint, so a failing handler's database writes are undone
        # without losing the relay's own transaction.
        with transaction.atomic():
            for handler in registry.handlers_for(event_type_of_row(row)):
                handler(envelope)
    except Exception as exc:  # any handler failure means "retry later"
        logger.exception("outbox handler failed for %s %s", row.name, row.event_id)
        row.last_error = f"{type(exc).__name__}: {exc}"[:_MAX_ERROR_LENGTH]
        if row.attempts >= max_attempts:
            row.status = OutboxEvent.Status.FAILED
        else:
            row.available_at = now + retry_delay(row.attempts)
    else:
        row.status = OutboxEvent.Status.PUBLISHED
        row.published_at = now
        row.last_error = ""
    row.save(
        update_fields=[
            "attempts",
            "status",
            "available_at",
            "published_at",
            "last_error",
        ]
    )


def event_type_of_row(row: OutboxEvent) -> EventType:
    return EventType(row.name, row.version)
