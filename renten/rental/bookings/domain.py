"""Booking rules. Pure Python: no Django imports (import-linter)."""

from __future__ import annotations

import secrets
from datetime import timedelta
from enum import StrEnum

from renten.shared.errors import DomainError
from renten.shared.periods import DateRange

HOLD_TTL = timedelta(minutes=15)  # tenant setting later
CLEANING_BUFFER = timedelta(hours=2)  # after return; tenant setting later


class BookingStatus(StrEnum):
    HELD = "HELD"
    CONFIRMED = "CONFIRMED"
    EXPIRED = "EXPIRED"
    CANCELLED = "CANCELLED"
    PICKED_UP = "PICKED_UP"
    RETURNED = "RETURNED"
    CLOSED = "CLOSED"


# Statuses that occupy the vehicle; the exclusion constraint uses the same set.
ACTIVE_STATUSES = frozenset(
    {BookingStatus.HELD, BookingStatus.CONFIRMED, BookingStatus.PICKED_UP}
)


class Channel(StrEnum):
    WEB = "WEB"
    COUNTER = "COUNTER"
    API = "API"


_TRANSITIONS: dict[BookingStatus, frozenset[BookingStatus]] = {
    BookingStatus.HELD: frozenset({BookingStatus.CONFIRMED, BookingStatus.EXPIRED}),
    BookingStatus.CONFIRMED: frozenset(
        {BookingStatus.CANCELLED, BookingStatus.PICKED_UP}
    ),
    BookingStatus.PICKED_UP: frozenset({BookingStatus.RETURNED}),
    BookingStatus.RETURNED: frozenset({BookingStatus.CLOSED}),
    BookingStatus.EXPIRED: frozenset(),
    BookingStatus.CANCELLED: frozenset(),
    BookingStatus.CLOSED: frozenset(),
}


class InvalidTransition(DomainError):
    pass


def check_transition(current: BookingStatus, new: BookingStatus) -> None:
    if new not in _TRANSITIONS[current]:
        raise InvalidTransition(f"{current} -> {new} is not allowed")


def buffered(period: DateRange) -> DateRange:
    """The time the vehicle is unavailable: the rental plus cleaning after."""
    return DateRange(period.start, period.end + CLEANING_BUFFER)


_REF_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # no 0/O, 1/I/L


def new_booking_ref() -> str:
    """Short, unguessable and easy to read over the phone: ``BK-7KQ2M9XA``."""
    return "BK-" + "".join(secrets.choice(_REF_ALPHABET) for _ in range(8))
