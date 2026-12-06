"""Dashboard selectors (T11): which bookings count as today's pickups and
returns, what is overdue, and the booked value of a month."""

from datetime import timedelta
from typing import Any
from uuid import uuid4

import pytest

from renten.rental.bookings import selectors
from renten.rental.bookings.domain import BookingStatus
from renten.rental.bookings.models import Booking
from renten.rental.bookings.selectors import (
    BookingFilter,
    BookingQueries,
    booked_revenue,
)
from renten.rental.bookings.tests.conftest import DHAKA, World, at, build_world
from renten.shared.money import Money
from renten.shared.periods import DateRange
from renten.shared.permissions import (
    BOOKINGS_VIEW,
    DEFAULT_ROLE_PERMISSIONS,
    PermissionDenied,
)
from renten.shared.testing import StaticActor, actor_with

STAFF = StaticActor(DEFAULT_ROLE_PERMISSIONS["staff"])
DEC_2 = DateRange(at(2, 0), at(3, 0))


@pytest.fixture
def world(db: None) -> World:
    return build_world(vehicle_count=4)


def counter(world: World, day: int, hour: int, days: int = 1) -> Booking:
    start = at(day, hour)
    return world.bookings.book_at_counter(
        world.owner, world.request(start, start + timedelta(days=days))
    )


def set_status(booking: Booking, status: BookingStatus) -> None:
    Booking.objects.filter(pk=booking.pk).update(status=status)


def test_pickups_list_committed_bookings_starting_in_the_window(world: World) -> None:
    early = counter(world, 2, 9)
    late = counter(world, 2, 18)
    counter(world, 3, 9)  # tomorrow
    queries = BookingQueries(world.clock)

    rows = queries.pickups(STAFF, DEC_2)

    assert [row.ref for row in rows] == [early.ref, late.ref]
    assert rows[0].customer_name == "A"
    assert rows[0].category_name == "Noah"
    assert rows[0].registration_no.startswith("Dhaka Metro")
    assert rows[0].period == DateRange(at(2, 9), at(3, 9))


def test_pickups_keep_picked_up_and_drop_holds_and_cancellations(
    world: World,
) -> None:
    done = counter(world, 2, 9)
    set_status(done, BookingStatus.PICKED_UP)
    held = world.bookings.hold(world.owner, world.request(at(2, 10), at(3, 10)))
    world.clock.set(at(1, 9))
    statuses = {row.status for row in BookingQueries(world.clock).pickups(STAFF, DEC_2)}
    assert statuses == {BookingStatus.PICKED_UP}
    assert held.status == BookingStatus.HELD


def test_window_start_is_included_and_end_excluded(world: World) -> None:
    at_midnight = counter(world, 2, 0)
    counter(world, 3, 0)
    rows = BookingQueries(world.clock).pickups(STAFF, DEC_2)
    assert [row.ref for row in rows] == [at_midnight.ref]


def test_returns_list_cars_that_went_out_and_are_due_in_the_window(
    world: World,
) -> None:
    out = counter(world, 1, 12)  # due back 2 Dec 12:00
    never_picked_up = counter(world, 1, 14)  # still CONFIRMED
    set_status(out, BookingStatus.PICKED_UP)

    rows = BookingQueries(world.clock).returns(STAFF, DEC_2)

    assert [row.ref for row in rows] == [out.ref]
    assert never_picked_up.ref not in {row.ref for row in rows}


def test_overdue_returns_are_cars_still_out_after_their_return_time(
    world: World,
) -> None:
    overdue = counter(world, 1, 12)
    on_time = counter(world, 1, 14)
    set_status(overdue, BookingStatus.PICKED_UP)
    set_status(on_time, BookingStatus.PICKED_UP)
    world.clock.set(at(2, 13))

    rows = BookingQueries(world.clock).overdue_returns(STAFF)

    assert [row.ref for row in rows] == [overdue.ref]


def test_late_pickups_are_confirmed_bookings_whose_pickup_passed(
    world: World,
) -> None:
    late = counter(world, 1, 12)
    picked = counter(world, 1, 14)
    set_status(picked, BookingStatus.PICKED_UP)
    counter(world, 2, 12)  # not due yet
    world.clock.set(at(1, 15))

    rows = BookingQueries(world.clock).late_pickups(STAFF)

    assert [row.ref for row in rows] == [late.ref]


def test_late_pickups_stop_once_the_rental_period_is_over(world: World) -> None:
    counter(world, 1, 12)
    world.clock.set(at(2, 12))
    assert BookingQueries(world.clock).late_pickups(STAFF) == []


def test_vehicles_booked_at_counts_cars_not_bookings(world: World) -> None:
    counter(world, 1, 12)
    world.clock.set(at(1, 13))
    queries = BookingQueries(world.clock)
    assert queries.vehicles_booked_at(STAFF, at(1, 13)) == 1
    assert queries.vehicles_booked_at(STAFF, at(1, 11)) == 0


def test_open_holds_count_only_unexpired_holds(world: World) -> None:
    world.bookings.hold(world.owner, world.request(at(2, 10), at(3, 10)))
    queries = BookingQueries(world.clock)
    assert queries.open_hold_count(STAFF) == 1
    world.clock.advance(timedelta(hours=1))
    assert queries.open_hold_count(STAFF) == 0


def test_booked_value_sums_committed_bookings_without_deposits(world: World) -> None:
    counter(world, 2, 10, days=2)  # 2 x 5,000 taka
    counter(world, 5, 10)  # 1 x 5,000 taka
    cancelled = counter(world, 10, 10)
    world.bookings.cancel(world.owner, cancelled.public_id, reason="Changed plans")
    december = DateRange(at(1, 0), at(1, 0) + timedelta(days=31))

    total = BookingQueries(world.clock).booked_value(world.owner, december)

    assert total == Money.from_taka(15_000)


def test_booked_value_needs_reports_view(world: World) -> None:
    with pytest.raises(PermissionDenied):
        BookingQueries(world.clock).booked_value(STAFF, DEC_2)


@pytest.mark.parametrize(
    "call",
    [
        lambda q, a: q.pickups(a, DEC_2),
        lambda q, a: q.returns(a, DEC_2),
        lambda q, a: q.overdue_returns(a),
        lambda q, a: q.late_pickups(a),
        lambda q, a: q.vehicles_booked_at(a, at(1)),
        lambda q, a: q.open_hold_count(a),
    ],
)
def test_every_list_needs_bookings_view(world: World, call: object) -> None:
    queries = BookingQueries(world.clock)
    assert callable(call)
    with pytest.raises(PermissionDenied):
        call(queries, actor_with())
    call(queries, actor_with(BOOKINGS_VIEW))


def test_booked_revenue_skips_deposit_lines() -> None:
    snapshot = {
        "lines": [
            {"kind": "RENTAL", "amount_paisa": 500_000},
            {"kind": "EXTRA", "amount_paisa": 30_000},
            {"kind": "DEPOSIT", "amount_paisa": 1_000_000},
        ]
    }
    assert booked_revenue(snapshot) == Money(530_000)


def test_booked_revenue_refuses_a_snapshot_without_lines() -> None:
    with pytest.raises(ValueError):
        booked_revenue({"schema": 1})


def test_rows_carry_aware_times(world: World) -> None:
    counter(world, 2, 9)
    row = BookingQueries(world.clock).pickups(STAFF, DEC_2)[0]
    assert row.period.start.astimezone(DHAKA).hour == 9


# --- the booking list (T7) ---------------------------------------------------


def search(world: World, **criteria: Any) -> list[str]:
    found = BookingQueries(world.clock).search(STAFF, BookingFilter(**criteria))
    return [row.ref for row in found.rows]


def test_search_lists_every_booking_latest_pickup_first(world: World) -> None:
    first = counter(world, 2, 9)
    second = counter(world, 5, 9)
    held = world.bookings.hold(world.owner, world.request(at(8, 9), at(9, 9)))
    set_status(first, BookingStatus.RETURNED)

    assert search(world) == [held.ref, second.ref, first.ref]


def test_search_matches_reference_name_registration_and_phone(world: World) -> None:
    mine = counter(world, 2, 9)
    other = world.bookings.book_at_counter(
        world.owner,
        world.request(
            at(3, 9),
            at(4, 9),
            world.customers.register_customer(
                world.owner, name="Rahim Uddin", phone="01811 999888"
            ),
        ),
    )

    assert search(world, text=mine.ref.lower()) == [mine.ref]
    assert search(world, text="rahim") == [other.ref]
    assert search(world, text="01811") == [other.ref]
    assert search(world, text="+880 1811-999") == [other.ref]
    assert search(world, text="০১৮১১") == [other.ref]  # Bengali digits
    assert set(search(world, text="dhaka metro")) == {mine.ref, other.ref}
    assert search(world, text="nobody") == []


def test_one_or_two_digits_are_not_a_phone_search(world: World) -> None:
    counter(world, 2, 9)
    assert search(world, text="17") == []


def test_search_filters_by_status(world: World) -> None:
    kept = counter(world, 2, 9)
    gone = counter(world, 3, 9)  # out on the road
    set_status(gone, BookingStatus.PICKED_UP)

    assert search(world, status=BookingStatus.CONFIRMED) == [kept.ref]
    assert search(world, status=BookingStatus.PICKED_UP) == [gone.ref]


def test_trip_dates_keep_bookings_that_overlap_them(world: World) -> None:
    before = counter(world, 2, 9)  # 2 Dec 09:00 to 3 Dec 09:00
    during = counter(world, 4, 9, days=3)  # 4 to 7 Dec
    after = counter(world, 9, 9)

    assert search(world, trip_from=at(5, 0), trip_to=at(6, 0)) == [during.ref]
    assert search(world, trip_from=at(3, 9)) == [after.ref, during.ref]
    assert search(world, trip_to=at(3, 9)) == [before.ref]


def test_search_filters_by_car_type_and_location(world: World) -> None:
    booking = counter(world, 2, 9)
    location = world.fleet.locations()[0].public_id

    assert search(world, category_id=world.category.public_id) == [booking.ref]
    assert search(world, category_id=uuid4()) == []
    assert search(world, location_id=location) == [booking.ref]
    assert search(world, location_id=uuid4()) == []


def test_search_pages_and_clamps_the_page_number(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(selectors, "PAGE_SIZE", 2)
    refs = [counter(world, day, 9).ref for day in (2, 4, 6)]
    queries = BookingQueries(world.clock)

    first = queries.search(STAFF, BookingFilter())
    last = queries.search(STAFF, BookingFilter(), page=99)

    assert (first.total, first.pages, first.has_next) == (3, 2, True)
    assert [row.ref for row in first.rows] == [refs[2], refs[1]]
    assert (last.number, last.has_previous, last.has_next) == (2, True, False)
    assert [row.ref for row in last.rows] == [refs[0]]


def test_search_needs_bookings_view(world: World) -> None:
    with pytest.raises(PermissionDenied):
        BookingQueries(world.clock).search(actor_with(), BookingFilter())
