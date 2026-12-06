"""The dashboard home page's data (T11)."""

from datetime import date, timedelta
from uuid import uuid4

import pytest

from renten.rental.accounts.domain import Role, permissions_for
from renten.rental.accounts.services import StaffActor
from renten.rental.bookings.domain import BookingStatus
from renten.rental.bookings.models import Booking
from renten.rental.bookings.tests.conftest import World, at
from renten.rental.customers.domain import DocumentKind
from renten.rental.customers.models import Document
from renten.rental.manage.dashboard import (
    DashboardService,
    FleetUse,
    TodoKind,
    day_window,
    month_window,
)
from renten.shared.actors import ActorRef
from renten.shared.money import Money
from renten.shared.periods import DateRange


def actor(role: str) -> StaffActor:
    return StaffActor(
        permissions_for(Role(role)), ActorRef.system("test"), Role(role), uuid4()
    )


def counter(world: World, day: int, hour: int) -> Booking:
    start = at(day, hour)
    return world.bookings.book_at_counter(
        world.owner, world.request(start, start + timedelta(days=1))
    )


def test_day_window_is_midnight_to_midnight_in_dhaka() -> None:
    window = day_window(date(2026, 12, 2))
    assert window == DateRange(at(2, 0), at(3, 0))


def test_month_window_handles_the_year_end() -> None:
    window = month_window(date(2026, 12, 15))
    assert window.start == at(1, 0)
    assert (window.end.year, window.end.month, window.end.day) == (2027, 1, 1)


def test_today_follows_dhaka_time_not_utc(world: World) -> None:
    world.clock.set(at(2, 2))  # 1 Dec 20:00 UTC
    assert DashboardService(world.clock).build(actor("staff")).today == date(
        2026, 12, 2
    )


def test_dashboard_shows_todays_pickups_and_returns(world: World) -> None:
    out = counter(world, 1, 12)  # due back 2 Dec 12:00
    Booking.objects.filter(pk=out.pk).update(status=BookingStatus.PICKED_UP)
    pickup = counter(world, 2, 15)
    world.clock.set(at(2, 8))

    data = DashboardService(world.clock).build(actor("staff"))

    assert [row.ref for row in data.pickups] == [pickup.ref]
    assert [row.ref for row in data.returns] == [out.ref]
    assert (data.pickups_left, data.returns_left) == (1, 1)
    assert data.fleet == FleetUse(active=4, booked=1, blocked=0)
    assert data.fleet.percent == 25


def test_revenue_shows_only_to_roles_with_reports(world: World) -> None:
    counter(world, 2, 10)
    service = DashboardService(world.clock)
    assert service.build(actor("staff")).booked_this_month is None
    assert service.build(actor("manager")).booked_this_month == Money.from_taka(5_000)


def test_todo_lists_overdue_returns_late_pickups_and_holds(world: World) -> None:
    overdue = counter(world, 1, 10)
    Booking.objects.filter(pk=overdue.pk).update(status=BookingStatus.PICKED_UP)
    late = counter(world, 2, 9)
    world.clock.set(at(2, 11))
    world.bookings.hold(world.owner, world.request(at(4, 10), at(5, 10)))

    todo = {
        item.kind: item
        for item in DashboardService(world.clock).build(actor("staff")).todo
    }

    assert [r.ref for r in todo[TodoKind.OVERDUE_RETURN].bookings] == [overdue.ref]
    assert [r.ref for r in todo[TodoKind.LATE_PICKUP].bookings] == [late.ref]
    assert todo[TodoKind.OPEN_HOLD].count == 1
    assert todo[TodoKind.OVERDUE_RETURN].urgent
    assert TodoKind.KYC_REVIEW not in todo  # nothing pending


def test_todo_counts_documents_waiting_for_review(world: World) -> None:
    Document.objects.create(
        customer=world.customer,
        kind=DocumentKind.NID,
        storage_key="k/1.jpg",
        content_type="image/jpeg",
        size_bytes=10,
        uploaded_at=world.clock.now(),
    )
    todo = DashboardService(world.clock).build(actor("staff")).todo
    assert [(item.kind, item.count) for item in todo] == [(TodoKind.KYC_REVIEW, 1)]


def test_an_empty_company_gets_an_empty_dashboard(world: World) -> None:
    data = DashboardService(world.clock).build(actor("owner"))
    assert data.pickups == data.returns == ()
    assert data.todo == ()
    assert data.booked_this_month == Money.zero()


def test_fleet_percent_is_none_without_cars() -> None:
    assert FleetUse(active=0, booked=0, blocked=0).percent is None


@pytest.mark.parametrize(("booked", "pct"), [(1, 33), (3, 100), (4, 100)])
def test_fleet_percent_rounds_down_and_caps(booked: int, pct: int) -> None:
    assert FleetUse(active=3, booked=booked, blocked=0).percent == pct
