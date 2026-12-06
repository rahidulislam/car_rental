"""Confirming a booking after a verified payment, including late payments
(owner decision 2026-12-06: confirm if the car is still free)."""

from datetime import timedelta
from uuid import uuid4

import pytest

from renten.rental.bookings.models import Booking
from renten.rental.bookings.services import PaidOutcome, payable_booking
from renten.rental.bookings.tests.conftest import World, at
from renten.rental.fleet.domain import BlockReason
from renten.shared.actors import ActorRef
from renten.shared.audit.models import AuditLog
from renten.shared.errors import NotFound
from renten.shared.money import Money
from renten.shared.outbox.models import OutboxEvent
from renten.shared.periods import DateRange

pytestmark = pytest.mark.django_db
PAYMENTS = ActorRef.system("payments")


def confirmed_events() -> int:
    return OutboxEvent.objects.filter(name="booking.confirmed").count()


def test_a_payment_within_the_hold_confirms(world: World) -> None:
    booking = world.bookings.hold(world.owner, world.request(at(3), at(5)))
    world.clock.advance(timedelta(minutes=14))

    outcome = world.bookings.confirm_paid(booking.public_id, by=PAYMENTS)

    booking.refresh_from_db()
    assert (outcome, booking.status) == (PaidOutcome.CONFIRMED, "CONFIRMED")
    assert confirmed_events() == 1
    entry = AuditLog.objects.get(action="bookings.transition")
    assert entry.after == {"status": "CONFIRMED", "late_payment": False}


def test_confirming_twice_changes_nothing(world: World) -> None:
    booking = world.bookings.hold(world.owner, world.request(at(3), at(5)))
    world.bookings.confirm_paid(booking.public_id, by=PAYMENTS)

    again = world.bookings.confirm_paid(booking.public_id, by=PAYMENTS)

    assert again is PaidOutcome.ALREADY_CONFIRMED
    assert confirmed_events() == 1


def test_a_lapsed_hold_not_yet_swept_still_confirms_late(world: World) -> None:
    booking = world.bookings.hold(world.owner, world.request(at(3), at(5)))
    world.clock.advance(timedelta(minutes=16))

    outcome = world.bookings.confirm_paid(booking.public_id, by=PAYMENTS)

    assert outcome is PaidOutcome.CONFIRMED_LATE
    entry = AuditLog.objects.get(action="bookings.transition")
    assert entry.after == {"status": "CONFIRMED", "late_payment": True}


def test_an_expired_booking_confirms_when_its_car_is_still_free(world: World) -> None:
    booking = world.bookings.hold(world.owner, world.request(at(3), at(5)))
    world.clock.advance(timedelta(minutes=20))
    world.bookings.expire_due_holds()

    outcome = world.bookings.confirm_paid(booking.public_id, by=PAYMENTS)

    booking.refresh_from_db()
    assert (outcome, booking.status) == (PaidOutcome.CONFIRMED_LATE, "CONFIRMED")
    assert confirmed_events() == 1


def test_an_expired_booking_whose_car_was_taken_is_not_confirmable(
    world: World,
) -> None:
    request = world.request(at(3), at(5))
    booking = world.bookings.hold(world.owner, request)
    world.clock.advance(timedelta(minutes=20))
    world.bookings.expire_due_holds()
    # Both cars are booked again by others meanwhile.
    for _ in world.vehicles:
        world.bookings.book_at_counter(world.owner, request)

    outcome = world.bookings.confirm_paid(booking.public_id, by=PAYMENTS)

    booking.refresh_from_db()
    assert (outcome, booking.status) == (PaidOutcome.NOT_CONFIRMABLE, "EXPIRED")
    assert not AuditLog.objects.filter(
        action="bookings.transition", actor_id="payments"
    ).exists()


def test_an_expired_booking_whose_car_is_now_blocked_is_not_confirmable(
    world: World,
) -> None:
    booking = world.bookings.hold(world.owner, world.request(at(3), at(5)))
    world.clock.advance(timedelta(minutes=20))
    world.bookings.expire_due_holds()
    world.fleet.block_vehicle(
        world.owner,
        Booking.objects.get(pk=booking.pk).vehicle.public_id,
        period=DateRange(at(3), at(4)),
        reason=BlockReason.MAINTENANCE,
    )

    outcome = world.bookings.confirm_paid(booking.public_id, by=PAYMENTS)

    assert outcome is PaidOutcome.NOT_CONFIRMABLE
    assert Booking.objects.get(pk=booking.pk).status == "EXPIRED"


def test_a_cancelled_booking_is_not_confirmable(world: World) -> None:
    booking = world.bookings.book_at_counter(world.owner, world.request(at(3), at(5)))
    world.bookings.cancel(world.owner, booking.public_id, reason="Changed plans")

    outcome = world.bookings.confirm_paid(booking.public_id, by=PAYMENTS)

    assert outcome is PaidOutcome.NOT_CONFIRMABLE


def test_payable_booking_gives_the_amount_and_contact(world: World) -> None:
    booking = world.bookings.hold(world.owner, world.request(at(3), at(5)))

    found = payable_booking(booking.public_id)

    assert found.ref == booking.ref
    assert found.payable == Money(20_000_00)  # 2 days + deposit
    assert (found.customer_name, found.customer_phone) == ("A", "+8801711000001")
    assert found.hold_expires_at == booking.hold_expires_at


def test_payable_booking_of_an_unknown_booking_is_not_found(db: None) -> None:
    with pytest.raises(NotFound):
        payable_booking(uuid4())
