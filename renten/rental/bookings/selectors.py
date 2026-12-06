"""Read-only booking selectors for the staff dashboard (T11) and booking
list (T7).

Each query authorizes first and returns plain rows, so views and templates
never touch the ORM. Day and month windows are given by the caller in the
company's local time; this module does not decide what "today" means.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from django.core.paginator import Paginator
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


def _row(booking: Booking) -> BookingRow:
    return BookingRow(
        public_id=booking.public_id,
        ref=booking.ref,
        status=BookingStatus(booking.status),
        period=from_tstzrange(booking.period),
        customer_name=booking.customer.name,
        customer_phone=booking.customer.phone,
        category_name=booking.category.name,
        registration_no=booking.vehicle.registration_no,
    )


def _with_parties(bookings: QuerySet[Booking]) -> QuerySet[Booking]:
    return bookings.select_related("customer", "category", "vehicle")


def _rows(bookings: QuerySet[Booking], order: str) -> list[BookingRow]:
    return [_row(b) for b in _with_parties(bookings).order_by(order, "ref")]


# --- the booking list (T7) ---------------------------------------------------

PAGE_SIZE = 25
# A phone search needs a few digits, so "1" does not match every customer.
MIN_PHONE_DIGITS = 3
_BENGALI_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")


@dataclass(frozen=True, slots=True)
class BookingFilter:
    """What staff narrow the booking list by. Empty fields do not filter.

    ``trip_from`` and ``trip_to`` keep bookings whose rental period overlaps
    ``[trip_from, trip_to)``; either may be open."""

    text: str = ""
    status: BookingStatus | None = None
    trip_from: datetime | None = None
    trip_to: datetime | None = None
    category_id: UUID | None = None
    location_id: UUID | None = None

    @property
    def is_empty(self) -> bool:
        return self == BookingFilter()


@dataclass(frozen=True, slots=True)
class BookingPage:
    rows: tuple[BookingRow, ...]
    total: int
    number: int
    pages: int

    @property
    def has_previous(self) -> bool:
        return self.number > 1

    @property
    def has_next(self) -> bool:
        return self.number < self.pages


def _phone_digits(text: str) -> str | None:
    """The digits of a typed phone number as they appear in a stored
    ``+880…`` number, or ``None`` if the text is not a phone number."""
    compact = re.sub(r"[\s\-+()]", "", text.translate(_BENGALI_DIGITS))
    if not compact.isdigit() or len(compact) < MIN_PHONE_DIGITS:
        return None
    return compact.removeprefix("88") if compact.startswith("880") else compact


def _text_match(text: str) -> Q:
    """Reference, customer name, car registration, or customer phone."""
    match = (
        Q(ref__icontains=text)
        | Q(customer__name__icontains=text)
        | Q(vehicle__registration_no__icontains=text)
    )
    digits = _phone_digits(text)
    if digits is not None:
        match |= Q(customer__phone__contains=digits)
    return match


def _filtered(criteria: BookingFilter) -> QuerySet[Booking]:
    bookings = Booking.objects.all()
    text = criteria.text.strip()
    if text:
        bookings = bookings.filter(_text_match(text))
    if criteria.status is not None:
        bookings = bookings.filter(status=criteria.status)
    if criteria.trip_from is not None:
        bookings = bookings.filter(period__endswith__gt=criteria.trip_from)
    if criteria.trip_to is not None:
        bookings = bookings.filter(period__startswith__lt=criteria.trip_to)
    if criteria.category_id is not None:
        bookings = bookings.filter(category__public_id=criteria.category_id)
    if criteria.location_id is not None:
        # Bookings carry no branch yet; a car's home location stands in.
        bookings = bookings.filter(
            vehicle__home_location__public_id=criteria.location_id
        )
    return bookings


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

    def search(
        self, actor: Actor, criteria: BookingFilter, page: int = 1
    ) -> BookingPage:
        """Bookings matching ``criteria``, latest pickup first, one page at a
        time. A page number past the end gives the last page."""
        authorize(actor, BOOKINGS_VIEW)
        ordered = _with_parties(_filtered(criteria)).order_by(
            "-period__startswith", "-ref"
        )
        found = Paginator(ordered, PAGE_SIZE).get_page(page)
        return BookingPage(
            rows=tuple(_row(booking) for booking in found),
            total=found.paginator.count,
            number=found.number,
            pages=found.paginator.num_pages,
        )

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
