"""Trip search: free cars and prices for a customer's trip (C1)."""

from datetime import timedelta

import pytest

from renten.rental.bookings.services import BookingRequest
from renten.rental.bookings.tests.conftest import World
from renten.rental.fleet.domain import Fuel, Transmission, VehicleKind
from renten.rental.pricing.domain.terms import ServiceKind
from renten.rental.storefront.search import PickupNotInFuture, TripSearch
from renten.shared.money import Money
from renten.shared.periods import DateRange


def trip(world: World, start_in: timedelta = timedelta(days=2)) -> DateRange:
    start = world.clock.now() + start_in
    return DateRange(start, start + timedelta(days=2))


def test_lists_free_cars_with_the_trip_price(world: World) -> None:
    [result] = TripSearch(world.clock).results(trip(world), ServiceKind.SELF_DRIVE)
    assert result.category.name == "Noah"
    assert result.free == 3
    assert result.quote is not None
    assert result.quote.revenue == Money(10_000_00)
    assert result.bookable


def test_a_category_without_a_price_is_listed_last_and_not_bookable(
    world: World,
) -> None:
    world.fleet.create_category(
        world.owner,
        name="Axio",
        slug="axio",
        kind=VehicleKind.SEDAN,
        seats=4,
        transmission=Transmission.AUTOMATIC,
        fuel=Fuel.OCTANE,
    )
    results = TripSearch(world.clock).results(trip(world), ServiceKind.SELF_DRIVE)
    assert [r.category.name for r in results] == ["Noah", "Axio"]
    assert results[1].quote is None
    assert not results[1].bookable


def test_a_booked_out_category_shows_no_free_cars(world: World) -> None:
    period = trip(world)
    for _ in world.vehicles:
        world.bookings.book_at_counter(
            world.owner,
            BookingRequest(
                world.customer.public_id,
                world.category.public_id,
                period,
                ServiceKind.SELF_DRIVE,
            ),
        )
    [result] = TripSearch(world.clock).results(period, ServiceKind.SELF_DRIVE)
    assert result.free == 0
    assert not result.bookable


def test_refuses_a_pickup_that_is_not_in_the_future(world: World) -> None:
    with pytest.raises(PickupNotInFuture):
        TripSearch(world.clock).results(
            trip(world, start_in=timedelta(0)), ServiceKind.SELF_DRIVE
        )
