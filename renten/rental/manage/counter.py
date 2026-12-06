"""The counter booking screen (FR-06, T7): find a free car for the customer
at the desk, price it, and book it: confirmed for cash at pickup, or held
while the customer pays an online payment link (FR-05).

Composes the fleet, pricing, customers and bookings services; the booking
rules themselves stay in ``BookingService``.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from django.db import transaction

from renten.rental.bookings.services import BookingRequest, BookingService
from renten.rental.customers.services import CustomerService
from renten.rental.fleet.services import CategoryRow, FleetService
from renten.rental.pricing.domain.quote import Quote
from renten.rental.pricing.domain.terms import (
    ExtraLine,
    ExtraOffer,
    QuoteRequest,
    ServiceKind,
)
from renten.rental.pricing.services import PricingService
from renten.shared.clock import Clock
from renten.shared.errors import DomainError, NotFound
from renten.shared.periods import DateRange
from renten.shared.permissions import BOOKINGS_CREATE, Actor, authorize


class PickupNotInFuture(DomainError):
    pass


@dataclass(frozen=True, slots=True)
class CarOption:
    """One category for the requested trip. ``quote`` is ``None`` when the
    category has no price for that time or service, so it cannot be booked."""

    category: CategoryRow
    free: int
    quote: Quote | None

    @property
    def bookable(self) -> bool:
        return self.free > 0 and self.quote is not None


@dataclass(frozen=True, slots=True)
class CounterCustomer:
    phone: str
    name: str = ""  # needed only when no customer has this phone yet


class CounterBookingService:
    def __init__(
        self,
        clock: Clock,
        fleet: FleetService | None = None,
        pricing: PricingService | None = None,
        customers: CustomerService | None = None,
        bookings: BookingService | None = None,
    ) -> None:
        self.clock = clock
        self.fleet = fleet or FleetService(clock)
        self.pricing = pricing or PricingService(clock)
        self.customers = customers or CustomerService(clock)
        self.bookings = bookings or BookingService(clock, self.pricing, self.fleet)

    def options(
        self, actor: Actor, period: DateRange, service: ServiceKind
    ) -> list[CarOption]:
        """Every category with how many cars are free for ``period`` and the
        price, bookable ones first."""
        authorize(actor, BOOKINGS_CREATE)
        if period.start < self.clock.now():
            raise PickupNotInFuture("pickup must be in the future")
        found = [
            CarOption(
                category=category,
                free=self.bookings.available_count(category.public_id, period),
                quote=self._try_quote(
                    QuoteRequest(category.public_id, period, service)
                ),
            )
            for category in self.fleet.categories()
        ]
        return sorted(found, key=lambda option: not option.bookable)

    def category(self, category_id: UUID) -> CategoryRow:
        for category in self.fleet.categories():
            if category.public_id == category_id:
                return category
        raise NotFound("no such car category")

    def extras(self) -> list[ExtraOffer]:
        return self.pricing.extras()

    def quote(self, actor: Actor, request: QuoteRequest) -> Quote:
        authorize(actor, BOOKINGS_CREATE)
        return self.pricing.quote(request)

    @transaction.atomic
    def book(
        self,
        actor: Actor,
        request: QuoteRequest,
        customer: CounterCustomer,
        *,
        pay_online: bool = False,
    ) -> UUID:
        """Find the customer by phone, or register them, then book. One
        transaction: a failed booking registers nobody.

        Cash bookings are confirmed at once; ``pay_online`` holds the car
        instead, until the customer pays the payment link."""
        authorize(actor, BOOKINGS_CREATE)
        try:
            found = self.customers.find_by_phone(actor, customer.phone)
        except NotFound:
            found = self.customers.register_customer(
                actor, name=customer.name, phone=customer.phone
            )
        booking_request = BookingRequest(
            found.public_id,
            request.category_id,
            request.period,
            request.service,
            request.extras,
        )
        if pay_online:
            return self.bookings.hold(actor, booking_request).public_id
        return self.bookings.book_at_counter(actor, booking_request).public_id

    def _try_quote(self, request: QuoteRequest) -> Quote | None:
        try:
            return self.pricing.quote(request)
        except DomainError:
            return None


def extra_lines(quantities: dict[UUID, int]) -> tuple[ExtraLine, ...]:
    return tuple(
        ExtraLine(extra_id, quantity)
        for extra_id, quantity in sorted(quantities.items(), key=lambda kv: str(kv[0]))
        if quantity > 0
    )
