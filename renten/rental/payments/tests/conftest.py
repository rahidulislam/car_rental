"""Shared setup for payments tests: a booking world, a fake gateway and an
EPS account configured with throwaway values."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

import pytest

from renten.rental.bookings.models import Booking
from renten.rental.bookings.tests.conftest import World, at, build_world
from renten.rental.payments.adapters.fake import FakeGateway
from renten.rental.payments.domain import ReturnUrls
from renten.rental.payments.models import Payment
from renten.rental.payments.services import PaymentService
from renten.shared.actors import ActorRef

OPERATOR = ActorRef.system("set_gateway_account")
EPS_FIELDS = {
    "merchant_id": "11111111-2222-3333-4444-555555555555",
    "store_id": "s",
    "username": "u",
    "password": "p",
    "hash_key": "k",
}


def urls(payment_id: UUID) -> ReturnUrls:
    base = f"https://renten.test/payments/{payment_id}/return"
    return ReturnUrls(f"{base}/success/", f"{base}/fail/", f"{base}/cancel/")


@dataclass
class Setup:
    world: World
    gateway: FakeGateway
    payments: PaymentService

    def hold(self) -> Booking:
        return self.world.bookings.hold(
            self.world.owner, self.world.request(at(3), at(5))
        )

    def start(self, booking: Booking) -> Payment:
        row = self.payments.start_checkout(self.world.owner, booking.public_id, urls)
        return Payment.objects.get(public_id=row.public_id)


@pytest.fixture
def s(db: None) -> Setup:
    world = build_world()
    gateway = FakeGateway()
    payments = PaymentService(
        world.clock, world.bookings, gateway_for=lambda _: gateway
    )
    payments.configure_gateway("eps", EPS_FIELDS, live=False, by=OPERATOR)
    return Setup(world, gateway, payments)
