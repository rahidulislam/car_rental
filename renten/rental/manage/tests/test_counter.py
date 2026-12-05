"""Counter booking (FR-06, T7): options, quote and booking at the desk."""

from datetime import timedelta

import pytest

from renten.rental.bookings.domain import BookingStatus, Channel
from renten.rental.bookings.models import Booking
from renten.rental.bookings.services import NoVehicleAvailable
from renten.rental.bookings.tests.conftest import World, at
from renten.rental.customers.domain import InvalidCustomerData
from renten.rental.customers.models import Customer
from renten.rental.fleet.domain import Fuel, Transmission, VehicleKind
from renten.rental.manage.counter import (
    CounterBookingService,
    CounterCustomer,
    PickupNotInFuture,
    extra_lines,
)
from renten.rental.pricing.domain.terms import ExtraUnit, QuoteRequest, ServiceKind
from renten.rental.pricing.services import PricingService
from renten.shared.money import Money
from renten.shared.periods import DateRange
from renten.shared.permissions import DEFAULT_ROLE_PERMISSIONS, PermissionDenied
from renten.shared.testing import StaticActor, actor_with

STAFF = StaticActor(DEFAULT_ROLE_PERMISSIONS["staff"])
TRIP = DateRange(at(3, 10), at(5, 10))


def counter(world: World) -> CounterBookingService:
    return CounterBookingService(
        world.clock,
        world.fleet,
        world.bookings.pricing,
        world.customers,
        world.bookings,
    )


def test_options_show_free_cars_and_price_bookable_first(world: World) -> None:
    unpriced = world.fleet.create_category(
        world.owner,
        name="Hiace",
        slug="hiace",
        kind=VehicleKind.MICROBUS,
        seats=12,
        transmission=Transmission.MANUAL,
        fuel=Fuel.DIESEL,
    )

    options = counter(world).options(STAFF, TRIP, ServiceKind.SELF_DRIVE)

    assert [o.category.name for o in options] == ["Noah", "Hiace"]
    noah, hiace = options
    assert (noah.free, noah.bookable) == (4, True)
    assert noah.quote is not None and noah.quote.revenue == Money.from_taka(10_000)
    assert hiace.category.public_id == unpriced.public_id
    assert (hiace.free, hiace.quote, hiace.bookable) == (0, None, False)


def test_options_count_down_as_cars_are_booked(world: World) -> None:
    service = counter(world)
    service.book(
        STAFF,
        QuoteRequest(world.category.public_id, TRIP),
        CounterCustomer("01711000001"),
    )
    assert service.options(STAFF, TRIP, ServiceKind.SELF_DRIVE)[0].free == 3


def test_options_refuse_a_pickup_in_the_past(world: World) -> None:
    with pytest.raises(PickupNotInFuture):
        counter(world).options(
            STAFF, DateRange(at(1, 8), at(2, 8)), ServiceKind.SELF_DRIVE
        )


def test_everything_needs_bookings_create(world: World) -> None:
    service = counter(world)
    nobody = actor_with()
    request = QuoteRequest(world.category.public_id, TRIP)
    with pytest.raises(PermissionDenied):
        service.options(nobody, TRIP, ServiceKind.SELF_DRIVE)
    with pytest.raises(PermissionDenied):
        service.quote(nobody, request)
    with pytest.raises(PermissionDenied):
        service.book(nobody, request, CounterCustomer("01711000001"))


def test_booking_an_existing_customer_by_phone(world: World) -> None:
    booking_id = counter(world).book(
        STAFF,
        QuoteRequest(world.category.public_id, TRIP),
        CounterCustomer("+880 1711-000001"),
    )
    booking = Booking.objects.get(public_id=booking_id)
    assert booking.customer_id == world.customer.pk
    assert (booking.status, booking.channel) == (
        BookingStatus.CONFIRMED,
        Channel.COUNTER,
    )


def test_a_new_customer_is_registered_with_the_booking(world: World) -> None:
    booking_id = counter(world).book(
        STAFF,
        QuoteRequest(world.category.public_id, TRIP),
        CounterCustomer("01811000999", "Nusrat Jahan"),
    )
    customer = Customer.objects.get(phone="+8801811000999")
    assert customer.name == "Nusrat Jahan"
    assert Booking.objects.get(public_id=booking_id).customer == customer


def test_a_new_customer_needs_a_name(world: World) -> None:
    with pytest.raises(InvalidCustomerData):
        counter(world).book(
            STAFF,
            QuoteRequest(world.category.public_id, TRIP),
            CounterCustomer("01811000999"),
        )


def test_a_failed_booking_registers_nobody(world: World) -> None:
    service = counter(world)
    for _ in range(4):
        world.bookings.book_at_counter(world.owner, world.request(TRIP.start, TRIP.end))
    with pytest.raises(NoVehicleAvailable):
        service.book(
            STAFF,
            QuoteRequest(world.category.public_id, TRIP),
            CounterCustomer("01811000999", "New Person"),
        )
    assert not Customer.objects.filter(phone="+8801811000999").exists()


def test_extras_are_priced_into_the_booking(world: World) -> None:
    pricing: PricingService = world.bookings.pricing
    seat = pricing.create_extra(
        world.owner,
        name="Child seat",
        slug="child-seat",
        price=Money.from_taka(300),
        unit=ExtraUnit.PER_DAY,
        max_qty=2,
    )
    service = counter(world)
    assert [e.name for e in service.extras()] == ["Child seat"]

    booking_id = service.book(
        STAFF,
        QuoteRequest(
            world.category.public_id, TRIP, extras=extra_lines({seat.public_id: 2})
        ),
        CounterCustomer("01711000001"),
    )

    snapshot = Booking.objects.get(public_id=booking_id).price_snapshot
    extra = [line for line in snapshot["lines"] if line["kind"] == "EXTRA"]
    assert extra[0]["amount_paisa"] == 2 * 2 * 300_00


def test_extra_lines_drop_zero_quantities() -> None:
    from uuid import uuid4

    kept, dropped = uuid4(), uuid4()
    lines = extra_lines({kept: 1, dropped: 0})
    assert [(line.extra_id, line.quantity) for line in lines] == [(kept, 1)]


def test_category_lookup(world: World) -> None:
    from uuid import uuid4

    from renten.shared.errors import NotFound

    service = counter(world)
    assert service.category(world.category.public_id).name == "Noah"
    with pytest.raises(NotFound):
        service.category(uuid4())


def test_trip_must_be_after_now_by_the_clock(world: World) -> None:
    world.clock.advance(timedelta(days=5))
    with pytest.raises(PickupNotInFuture):
        counter(world).options(STAFF, TRIP, ServiceKind.SELF_DRIVE)
