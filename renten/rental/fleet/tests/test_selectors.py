"""Fleet reads for the staff car pages (FR-01, FR-10)."""

from datetime import timedelta
from uuid import uuid4

import pytest

from renten.rental.fleet.domain import BlockReason, VehicleStatus
from renten.rental.fleet.models import Location, Vehicle, VehicleBlock, VehicleCategory
from renten.rental.fleet.selectors import PAGE_SIZE, FleetQueries, VehicleFilter
from renten.rental.fleet.services import FleetService
from renten.rental.fleet.tests.conftest import NOW, at
from renten.shared.clock import FixedClock
from renten.shared.errors import NotFound
from renten.shared.periods import DateRange
from renten.shared.permissions import BOOKINGS_VIEW, PermissionDenied
from renten.shared.ranges import to_tstzrange
from renten.shared.testing import StaticActor, actor_with

pytestmark = pytest.mark.django_db


@pytest.fixture
def queries(clock: FixedClock) -> FleetQueries:
    return FleetQueries(clock)


def add(
    fleet: FleetService,
    manager: StaticActor,
    category: VehicleCategory,
    location: Location,
    plate: str,
) -> Vehicle:
    return fleet.add_vehicle(
        manager,
        category_id=category.public_id,
        home_location_id=location.public_id,
        registration_no=plate,
        model_year=2020,
    )


def past_block(vehicle: Vehicle, start_day: int, end_day: int) -> None:
    # Written directly: the service refuses blocks that already ended.
    VehicleBlock.objects.create(
        vehicle=vehicle,
        period=to_tstzrange(
            DateRange(NOW - timedelta(days=start_day), NOW - timedelta(days=end_day))
        ),
        reason=BlockReason.MAINTENANCE,
    )


def test_list_shows_cars_in_the_fleet_first_with_any_block_running_now(
    fleet: FleetService,
    manager: StaticActor,
    queries: FleetQueries,
    noah: VehicleCategory,
    location: Location,
    vehicle: Vehicle,
) -> None:
    retired = add(fleet, manager, noah, location, "Dhaka Metro-Ga 11-0001")
    fleet.change_vehicle_status(manager, retired.public_id, VehicleStatus.RETIRED)
    resting = add(fleet, manager, noah, location, "Dhaka Metro-Kha 22-0002")
    fleet.change_vehicle_status(manager, resting.public_id, VehicleStatus.IN_SERVICE)
    blocked = add(fleet, manager, noah, location, "Dhaka Metro-Ka 33-0003")
    fleet.block_vehicle(
        manager,
        blocked.public_id,
        period=DateRange(NOW - timedelta(hours=1), at(3)),
        reason=BlockReason.MAINTENANCE,
    )

    found = queries.vehicles(manager, VehicleFilter())

    assert [row.registration_no for row in found.rows] == [
        "Dhaka Metro-Cha 51-1234",
        "Dhaka Metro-Ka 33-0003",
        "Dhaka Metro-Kha 22-0002",
        "Dhaka Metro-Ga 11-0001",
    ]
    assert found.total == 4
    by_plate = {row.registration_no: row for row in found.rows}
    assert by_plate["Dhaka Metro-Ka 33-0003"].blocked_until == at(3)
    assert not by_plate["Dhaka Metro-Cha 51-1234"].blocked_now
    assert by_plate["Dhaka Metro-Cha 51-1234"].category_name == noah.name
    summary = queries.summary(manager)
    assert (
        summary.in_fleet,
        summary.blocked_now,
        summary.out_of_service,
        summary.retired,
        summary.total,
    ) == (2, 1, 1, 1, 4)


def test_a_block_starting_later_does_not_count_as_blocked_now(
    fleet: FleetService, manager: StaticActor, queries: FleetQueries, vehicle: Vehicle
) -> None:
    fleet.block_vehicle(
        manager,
        vehicle.public_id,
        period=DateRange(at(5), at(6)),
        reason=BlockReason.MANUAL,
    )

    assert not queries.vehicles(manager, VehicleFilter()).rows[0].blocked_now
    assert queries.summary(manager).blocked_now == 0


def test_search_matches_a_plate_in_any_spacing_or_digit_script(
    fleet: FleetService,
    manager: StaticActor,
    queries: FleetQueries,
    noah: VehicleCategory,
    location: Location,
    vehicle: Vehicle,
) -> None:
    add(fleet, manager, noah, location, "Dhaka Metro-Ga 11-0001")

    for text in ("cha ৫১-১২", "51 1234", "  CHA 51  "):
        rows = queries.vehicles(manager, VehicleFilter(text=text)).rows
        assert [row.public_id for row in rows] == [vehicle.public_id], text
    assert queries.vehicles(manager, VehicleFilter(text=" - ")).total == 2


def test_filters_by_status_type_and_location(
    fleet: FleetService,
    manager: StaticActor,
    queries: FleetQueries,
    noah: VehicleCategory,
    location: Location,
    vehicle: Vehicle,
) -> None:
    banani = fleet.create_location(manager, name="Banani", slug="banani", address="x")
    elsewhere = add(fleet, manager, noah, banani, "Dhaka Metro-Ga 11-0001")
    fleet.change_vehicle_status(manager, elsewhere.public_id, VehicleStatus.IN_SERVICE)

    def ids(criteria: VehicleFilter) -> list[object]:
        return [row.public_id for row in queries.vehicles(manager, criteria).rows]

    assert ids(VehicleFilter(location_id=banani.public_id)) == [elsewhere.public_id]
    assert ids(VehicleFilter(status=VehicleStatus.ACTIVE)) == [vehicle.public_id]
    assert ids(
        VehicleFilter(category_id=noah.public_id, location_id=location.public_id)
    ) == [vehicle.public_id]
    assert ids(VehicleFilter(category_id=uuid4())) == []


def test_list_pages_past_the_end_give_the_last_page(
    fleet: FleetService,
    manager: StaticActor,
    queries: FleetQueries,
    noah: VehicleCategory,
    location: Location,
) -> None:
    for n in range(PAGE_SIZE + 1):
        add(fleet, manager, noah, location, f"Dhaka Metro-Ga 11-{n:04d}")

    last = queries.vehicles(manager, VehicleFilter(), page=9)

    assert (last.number, last.pages, len(last.rows)) == (2, 2, 1)
    assert last.has_previous and not last.has_next


def test_a_cars_page_splits_running_upcoming_and_past_blocks(
    fleet: FleetService, manager: StaticActor, queries: FleetQueries, vehicle: Vehicle
) -> None:
    later = fleet.block_vehicle(
        manager,
        vehicle.public_id,
        period=DateRange(at(8), at(9)),
        reason=BlockReason.MANUAL,
    )
    now = fleet.block_vehicle(
        manager,
        vehicle.public_id,
        period=DateRange(NOW - timedelta(hours=2), at(2)),
        reason=BlockReason.MAINTENANCE,
        note="Brake pads",
    )
    for n in range(7):
        past_block(vehicle, 30 - 3 * n, 29 - 3 * n)

    detail = queries.vehicle(manager, vehicle.public_id)

    assert [b.public_id for b in detail.blocks] == [now.public_id, later.public_id]
    assert [b.running for b in detail.blocks] == [True, False]
    assert detail.blocks[0].note == "Brake pads"
    assert len(detail.past_blocks) == 5
    assert detail.past_blocks[0].period.end == NOW - timedelta(days=11)
    assert detail.vehicle.blocked_until == at(2)


def test_an_unknown_car_is_not_found(
    manager: StaticActor, queries: FleetQueries
) -> None:
    with pytest.raises(NotFound):
        queries.vehicle(manager, uuid4())


def test_car_reads_need_fleet_manage(queries: FleetQueries, vehicle: Vehicle) -> None:
    staff = actor_with(BOOKINGS_VIEW)
    with pytest.raises(PermissionDenied):
        queries.vehicles(staff, VehicleFilter())
    with pytest.raises(PermissionDenied):
        queries.vehicle(staff, vehicle.public_id)
    with pytest.raises(PermissionDenied):
        queries.summary(staff)
