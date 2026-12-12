"""Guest checkout (C3, owner decision 2026-12-12): a visitor books without
an account. Find or add the customer by phone, hold a car for the trip, and
start the online payment; the payment result page confirms the booking.

Composes the customers, bookings and payments services; their rules stay
there. The guest actor may only hold a car and pay for that hold.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from renten.rental.accounts.services import online_guest
from renten.rental.bookings.services import BookingRequest, BookingService
from renten.rental.customers.services import CustomerService
from renten.rental.fleet.services import CategoryRow
from renten.rental.payments.domain import ReturnUrls
from renten.rental.payments.services import PaymentService
from renten.rental.pricing.domain.terms import ServiceKind
from renten.shared.clock import Clock
from renten.shared.periods import DateRange


@dataclass(frozen=True, slots=True)
class Guest:
    name: str
    phone: str
    email: str
    language: str


class GuestCheckout:
    def __init__(
        self,
        clock: Clock,
        payments: PaymentService,
        bookings: BookingService | None = None,
        customers: CustomerService | None = None,
    ) -> None:
        self.payments = payments
        self.bookings = bookings or BookingService(clock)
        self.customers = customers or CustomerService(clock)

    def online_payment_ready(self) -> bool:
        return self.payments.gateway_ready()

    def start(
        self,
        guest: Guest,
        category: CategoryRow,
        period: DateRange,
        service: ServiceKind,
        urls: Callable[[UUID], ReturnUrls],
    ) -> str:
        """Hold a car and start paying for it; returns the gateway's payment
        page. If the gateway fails the hold stays until it lapses, so the
        guest can try again without losing the car."""
        actor = online_guest()
        customer_id = self.customers.customer_for_online_booking(
            actor,
            name=guest.name,
            phone=guest.phone,
            email=guest.email,
            preferred_language=guest.language,
        )
        booking = self.bookings.hold(
            actor, BookingRequest(customer_id, category.public_id, period, service)
        )
        payment = self.payments.start_checkout(actor, booking.public_id, urls)
        return payment.redirect_url
