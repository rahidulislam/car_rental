"""Read-only booking selectors for the staff dashboard (T11).

Each query authorizes first and returns plain rows, so views and templates
never touch the ORM. Day and month windows are given by the caller in the
company's local time; this module does not decide what "today" means.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from django.db.models import Q, QuerySet

from renten.rental.bookings.domain import BookingStatus, Channel
from renten.rental.bookings.models import Booking
from renten.rental.pricing.domain.quote import LineKind
from renten.shared.clock import Clock
from renten.shared.errors import NotFound
from renten.shared.money import Money
from renten.shared.periods import DateRange
from renten.shared.permissions import BOOKINGS_VIEW, REPORTS_VIEW, Actor, authorize
from renten.shared.ranges import from_tstzrange

# Bookings the company has committed to: confirmed and later, not cancelled.
COMMITTED = frozenset(
    {
        BookingStatus.CONFIRMED,
        BookingStatus.PICKED_UP,
        BookingStatus.RETURNED,
        BookingStatus.CLOSED,
    }
)
# Bookings that occupy a car on the road or about to be: the exclusion
# constraint's set without holds, which may still lapse unpaid.
BOOKED = frozenset({BookingStatus.CONFIRMED, BookingStatus.PICKED_UP})
# A return is due only for a car that went out (or should have).
RETURNABLE = frozenset(
    {BookingStatus.PICKED_UP, BookingStatus.RETURNED, BookingStatus.CLOSED}
)


@dataclass(frozen=True, slots=True)
class BookingRow:
    """One booking as the dashboard lists it."""

    public_id: UUID
    ref: str
    status: BookingStatus
    period: DateRange
    customer_name: str
    customer_phone: str
    category_name: str
    registration_no: str


@dataclass(frozen=True, slots=True)
class PriceLine:
    kind: LineKind
    label: str
    unit_price: Money
    quantity: int
    charged_days: int
    amount: Money


@dataclass(frozen=True, slots=True)
class BookingDetail:
    booking: BookingRow
    channel: Channel
    created_at: datetime
    lines: tuple[PriceLine, ...]
    hold_expires_at: datetime | None = None

    @property
    def revenue(self) -> Money:
        return sum(
            (line.amount for line in self.lines if line.kind != LineKind.DEPOSIT),
            Money.zero(),
        )

    @property
    def deposit(self) -> Money:
        return sum(
            (line.amount for line in self.lines if line.kind == LineKind.DEPOSIT),
            Money.zero(),
        )

    @property
    def payable(self) -> Money:
        return self.revenue + self.deposit


def _lines(snapshot: Mapping[str, Any]) -> tuple[PriceLine, ...]:
    return tuple(
        PriceLine(
            kind=LineKind(line["kind"]),
            label=line["label"],
            unit_price=Money(line["unit_paisa"]),
            quantity=line["quantity"],
            charged_days=line["charged_days"],
            amount=Money(line["amount_paisa"]),
        )
        for line in snapshot["lines"]
    )


def _rows(bookings: QuerySet[Booking], order: str) -> list[BookingRow]:
    selected = bookings.select_related("customer", "category", "vehicle").order_by(
        order, "ref"
    )
    return [
        BookingRow(
            public_id=booking.public_id,
            ref=booking.ref,
            status=BookingStatus(booking.status),
            period=from_tstzrange(booking.period),
            customer_name=booking.customer.name,
            customer_phone=booking.customer.phone,
            category_name=booking.category.name,
            registration_no=booking.vehicle.registration_no,
        )
        for booking in selected
    ]


def _starts_in(window: DateRange) -> Q:
    return Q(period__startswith__gte=window.start, period__startswith__lt=window.end)


def _ends_in(window: DateRange) -> Q:
    return Q(period__endswith__gte=window.start, period__endswith__lt=window.end)


def booked_revenue(snapshot: Mapping[str, Any]) -> Money:
    """What a booking's price snapshot charges, without the refundable
    deposit (schema 1, see ``Quote.to_snapshot``)."""
    lines = snapshot.get("lines")
    if not isinstance(lines, list):
        raise ValueError("price snapshot has no lines")
    total = Money.zero()
    for line in lines:
        if line["kind"] != LineKind.DEPOSIT:
            total += Money(line["amount_paisa"])
    return total


class BookingQueries:
    def __init__(self, clock: Clock) -> None:
        self.clock = clock

    def pickups(self, actor: Actor, window: DateRange) -> list[BookingRow]:
        """Committed bookings whose pickup falls in ``window``, including
        ones already picked up, so staff see what is done and what is left."""
        authorize(actor, BOOKINGS_VIEW)
        bookings = Booking.objects.filter(_starts_in(window), status__in=COMMITTED)
        return _rows(bookings, "period__startswith")

    def returns(self, actor: Actor, window: DateRange) -> list[BookingRow]:
        """Bookings whose car went out and is due back in ``window``."""
        authorize(actor, BOOKINGS_VIEW)
        bookings = Booking.objects.filter(_ends_in(window), status__in=RETURNABLE)
        return _rows(bookings, "period__endswith")

    def overdue_returns(self, actor: Actor) -> list[BookingRow]:
        """Cars still out after their return time."""
        authorize(actor, BOOKINGS_VIEW)
        bookings = Booking.objects.filter(
            status=BookingStatus.PICKED_UP, period__endswith__lte=self.clock.now()
        )
        return _rows(bookings, "period__endswith")

    def late_pickups(self, actor: Actor) -> list[BookingRow]:
        """Confirmed bookings whose pickup time has passed but whose car has
        not gone out, while the rental period is still running."""
        authorize(actor, BOOKINGS_VIEW)
        now = self.clock.now()
        bookings = Booking.objects.filter(
            status=BookingStatus.CONFIRMED,
            period__startswith__lte=now,
            period__endswith__gt=now,
        )
        return _rows(bookings, "period__startswith")

    def vehicles_booked_at(self, actor: Actor, moment: datetime) -> int:
        """How many distinct cars have a confirmed or running booking at
        ``moment``."""
        authorize(actor, BOOKINGS_VIEW)
        return (
            Booking.objects.filter(status__in=BOOKED, period__contains=moment)
            .values("vehicle")
            .distinct()
            .count()
        )

    def open_hold_count(self, actor: Actor) -> int:
        """Online holds still waiting for payment."""
        authorize(actor, BOOKINGS_VIEW)
        return Booking.objects.filter(
            status=BookingStatus.HELD, hold_expires_at__gt=self.clock.now()
        ).count()

    def detail(self, actor: Actor, booking_id: UUID) -> BookingDetail:
        authorize(actor, BOOKINGS_VIEW)
        found = Booking.objects.filter(public_id=booking_id)
        rows = _rows(found, "id")
        if not rows:
            raise NotFound("no such booking")
        booking = found.get()
        return BookingDetail(
            booking=rows[0],
            channel=Channel(booking.channel),
            created_at=booking.created_at,
            lines=_lines(booking.price_snapshot),
            hold_expires_at=booking.hold_expires_at,
        )

    def booked_value(self, actor: Actor, window: DateRange) -> Money:
        """The value of committed bookings with pickup in ``window``, without
        deposits. Booked, not collected: payments are not recorded yet."""
        authorize(actor, REPORTS_VIEW)
        snapshots = Booking.objects.filter(
            _starts_in(window), status__in=COMMITTED
        ).values_list("price_snapshot", flat=True)
        total = Money.zero()
        for snapshot in snapshots:
            total += booked_revenue(snapshot)
        return total
