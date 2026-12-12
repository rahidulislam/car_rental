"""Trip search for customers (C1): which car categories are free for a
pickup and return, and what the trip costs.

Composes the fleet, pricing and bookings services; the availability and
price rules stay there. Public: no actor, because a visitor may search
before signing in.
"""

from __future__ import annotations

from dataclasses import dataclass

from renten.rental.bookings.services import BookingService
from renten.rental.fleet.services import CategoryRow, FleetService
from renten.rental.pricing.domain.quote import Quote
from renten.rental.pricing.domain.terms import QuoteRequest, ServiceKind
from renten.rental.pricing.services import PricingService
from renten.shared.clock import Clock
from renten.shared.errors import DomainError
from renten.shared.money import Money
from renten.shared.periods import DateRange


class PickupNotInFuture(DomainError):
    pass


@dataclass(frozen=True, slots=True)
class CarResult:
    """One category for the trip. ``quote`` is ``None`` when the category has
    no price for these times or this service, so it cannot be booked."""

    category: CategoryRow
    free: int
    quote: Quote | None

    @property
    def bookable(self) -> bool:
        return self.free > 0 and self.quote is not None


class TripSearch:
    def __init__(
        self,
        clock: Clock,
        fleet: FleetService | None = None,
        pricing: PricingService | None = None,
        bookings: BookingService | None = None,
    ) -> None:
        self.clock = clock
        self.fleet = fleet or FleetService(clock)
        self.pricing = pricing or PricingService(clock)
        self.bookings = bookings or BookingService(clock, self.pricing, self.fleet)

    def results(self, period: DateRange, service: ServiceKind) -> list[CarResult]:
        """Every category with its free cars and price: bookable ones first,
        cheapest first; then the rest by size."""
        if period.start <= self.clock.now():
            raise PickupNotInFuture("pickup must be in the future")
        found = [
            self.offer(category, period, service)
            for category in self.fleet.categories()
        ]
        return sorted(
            found,
            key=lambda r: (
                not r.bookable,
                r.quote.revenue.paisa if r.bookable and r.quote else 0,
            ),
        )

    def car(self, slug: str) -> CategoryRow:
        """The category behind a car page. Raises ``NotFound``."""
        return self.fleet.category(slug)

    def offer(
        self, category: CategoryRow, period: DateRange, service: ServiceKind
    ) -> CarResult:
        """One category for the trip: free cars and the full price."""
        if period.start <= self.clock.now():
            raise PickupNotInFuture("pickup must be in the future")
        return CarResult(
            category=category,
            free=self.bookings.available_count(category.public_id, period),
            quote=self._try_quote(QuoteRequest(category.public_id, period, service)),
        )

    def daily_rate(self, category: CategoryRow) -> Money | None:
        """Today's day price, shown before the visitor gives a trip."""
        return self.pricing.daily_rates(self.clock.now()).get(category.public_id)

    def _try_quote(self, request: QuoteRequest) -> Quote | None:
        try:
            return self.pricing.quote(request)
        except DomainError:
            return None
