from collections.abc import Callable
from typing import Any
from uuid import uuid4

import pytest
from django.db import transaction

from renten.rental.fleet.domain import (
    BlockReason,
    Fuel,
    InvalidStatusChange,
    InvalidVehicleData,
    Transmission,
    VehicleKind,
    VehicleStatus,
)
from renten.rental.fleet.models import Location, Vehicle, VehicleBlock, VehicleCategory
from renten.rental.fleet.services import (
    BlockAlreadyOver,
    DuplicateRegistration,
    DuplicateSlug,
    FleetService,
    VehicleAlreadyBlocked,
    category_pk,
    lock_unblocked_vehicle,
)
from renten.rental.fleet.tests.conftest import NOW, at
from renten.shared.audit.models import AuditLog
from renten.shared.clock import FixedClock
from renten.shared.errors import NotFound
from renten.shared.periods import DateRange
from renten.shared.permissions import BOOKINGS_VIEW, PermissionDenied
from renten.shared.ranges import from_tstzrange
from renten.shared.testing import StaticActor, actor_with

pytestmark = pytest.mark.django_db


def last_audit() -> AuditLog:
    entry = AuditLog.objects.order_by("-id").first()
    assert entry is not None
    return entry


# --- FR-01: locations, categories, vehicles ------------------------------------


def test_adding_a_vehicle_stores_it_active_and_audits_who_did_it(
    vehicle: Vehicle, manager: StaticActor
) -> None:
    saved = Vehicle.objects.get(public_id=vehicle.public_id)

    assert saved.status == VehicleStatus.ACTIVE
    assert saved.registration_no == "Dhaka Metro-Cha 51-1234"
    assert saved.registration_key == "DHAKA METRO CHA 51 1234"
    entry = last_audit()
    assert (entry.action, entry.target_type, entry.target_id) == (
        "fleet.vehicle_added",
        "fleet.vehicle",
        str(vehicle.public_id),
    )
    assert entry.actor_id == manager.ref.id


def test_the_same_plate_written_differently_is_a_duplicate(
    fleet: FleetService, manager: StaticActor, vehicle: Vehicle
) -> None:
    with transaction.atomic():
        with pytest.raises(DuplicateRegistration):
            fleet.add_vehicle(
                manager,
                category_id=vehicle.category.public_id,
                home_location_id=vehicle.home_location.public_id,
                registration_no="DHAKA METRO CHA ৫১-১২৩৪",
                model_year=2020,
            )
        # The caller's transaction is still usable after the refusal.
        assert Vehicle.objects.count() == 1


def test_duplicate_slugs_are_refused(
    fleet: FleetService, manager: StaticActor, location: Location
) -> None:
    with pytest.raises(DuplicateSlug):
        fleet.create_location(manager, name="Other", slug="gulshan", address="x")


def test_unknown_category_or_location_is_not_found(
    fleet: FleetService, manager: StaticActor, location: Location
) -> None:
    with pytest.raises(NotFound):
        fleet.add_vehicle(
            manager,
            category_id=uuid4(),
            home_location_id=location.public_id,
            registration_no="X 11-1111",
            model_year=2020,
        )


@pytest.mark.parametrize(
    "bad",
    [{"model_year": 1975}, {"odometer_km": -1}, {"colour": "x" * 31}],
)
def test_invalid_vehicle_data_is_refused_without_a_trace(
    fleet: FleetService,
    manager: StaticActor,
    noah: VehicleCategory,
    location: Location,
    bad: dict[str, Any],
) -> None:
    audits_before = AuditLog.objects.count()
    fields: dict[str, Any] = {"model_year": 2020, "registration_no": "X 11-1111"}

    with pytest.raises(InvalidVehicleData):
        fleet.add_vehicle(
            manager,
            category_id=noah.public_id,
            home_location_id=location.public_id,
            **(fields | bad),
        )

    assert not Vehicle.objects.exists()
    assert AuditLog.objects.count() == audits_before


def test_category_needs_a_seat_and_location_a_real_timezone(
    fleet: FleetService, manager: StaticActor
) -> None:
    with pytest.raises(InvalidVehicleData):
        fleet.create_category(
            manager,
            name="Ghost",
            slug="ghost",
            kind=VehicleKind.SEDAN,
            seats=0,
            transmission=Transmission.MANUAL,
            fuel=Fuel.CNG,
        )
    with pytest.raises(InvalidVehicleData):
        fleet.create_location(
            manager, name="Moon", slug="moon", address="x", timezone="Moon/Base"
        )


def test_status_changes_follow_the_rules_and_are_audited(
    fleet: FleetService, manager: StaticActor, vehicle: Vehicle
) -> None:
    fleet.change_vehicle_status(manager, vehicle.public_id, VehicleStatus.IN_SERVICE)

    entry = last_audit()
    assert entry.before == {"status": "ACTIVE"}
    assert entry.after == {"status": "IN_SERVICE"}

    fleet.change_vehicle_status(manager, vehicle.public_id, VehicleStatus.RETIRED)
    with pytest.raises(InvalidStatusChange):
        fleet.change_vehicle_status(manager, vehicle.public_id, VehicleStatus.ACTIVE)
    vehicle.refresh_from_db()
    assert vehicle.status == VehicleStatus.RETIRED


def test_odometer_only_moves_forward(
    fleet: FleetService, manager: StaticActor, vehicle: Vehicle
) -> None:
    fleet.record_odometer(manager, vehicle.public_id, 42_350)

    with pytest.raises(InvalidVehicleData):
        fleet.record_odometer(manager, vehicle.public_id, 42_000)
    vehicle.refresh_from_db()
    assert vehicle.odometer_km == 42_350


# --- FR-10: blocks -------------------------------------------------------------


def test_blocking_a_vehicle_stores_a_half_open_period(
    fleet: FleetService, manager: StaticActor, vehicle: Vehicle
) -> None:
    period = DateRange(at(3), at(5))

    block = fleet.block_vehicle(
        manager, vehicle.public_id, period=period, reason=BlockReason.MAINTENANCE
    )

    block.refresh_from_db()
    assert from_tstzrange(block.period) == period
    assert last_audit().action == "fleet.vehicle_blocked"


def test_overlapping_block_is_refused_as_a_domain_error(
    fleet: FleetService, manager: StaticActor, vehicle: Vehicle
) -> None:
    fleet.block_vehicle(
        manager,
        vehicle.public_id,
        period=DateRange(at(3), at(5)),
        reason=BlockReason.MAINTENANCE,
    )

    with pytest.raises(VehicleAlreadyBlocked):
        fleet.block_vehicle(
            manager,
            vehicle.public_id,
            period=DateRange(at(4), at(6)),
            reason=BlockReason.MANUAL,
        )
    assert VehicleBlock.objects.count() == 1


def test_a_block_that_already_ended_is_refused(
    fleet: FleetService, manager: StaticActor, vehicle: Vehicle
) -> None:
    with pytest.raises(BlockAlreadyOver):
        fleet.block_vehicle(
            manager,
            vehicle.public_id,
            period=DateRange(at(1, hour=6), NOW),
            reason=BlockReason.MANUAL,
        )


def test_cancelling_a_block_removes_it_and_keeps_the_history_in_the_audit(
    fleet: FleetService, manager: StaticActor, vehicle: Vehicle
) -> None:
    block = fleet.block_vehicle(
        manager,
        vehicle.public_id,
        period=DateRange(at(3), at(5)),
        reason=BlockReason.MAINTENANCE,
        note="brake pads",
    )

    fleet.cancel_block(manager, block.public_id)

    assert not VehicleBlock.objects.exists()
    entry = last_audit()
    assert entry.action == "fleet.block_cancelled"
    assert entry.before is not None and entry.before["note"] == "brake pads"


def test_a_finished_block_cannot_be_cancelled(
    fleet: FleetService, manager: StaticActor, vehicle: Vehicle, clock: FixedClock
) -> None:
    block = fleet.block_vehicle(
        manager,
        vehicle.public_id,
        period=DateRange(at(3), at(5)),
        reason=BlockReason.MAINTENANCE,
    )
    clock.set(at(5))

    with pytest.raises(BlockAlreadyOver):
        fleet.cancel_block(manager, block.public_id)


def test_unblocked_vehicles_exclude_blocked_inactive_and_other_categories(
    fleet: FleetService, manager: StaticActor, vehicle: Vehicle
) -> None:
    def add(plate: str, category: VehicleCategory | None = None) -> Vehicle:
        return fleet.add_vehicle(
            manager,
            category_id=(category or vehicle.category).public_id,
            home_location_id=vehicle.home_location.public_id,
            registration_no=plate,
            model_year=2021,
        )

    free = add("Dhaka Metro-Cha 51-0002")
    in_service = add("Dhaka Metro-Cha 51-0003")
    fleet.change_vehicle_status(manager, in_service.public_id, VehicleStatus.IN_SERVICE)
    sedan = fleet.create_category(
        manager,
        name="Axio",
        slug="axio",
        kind=VehicleKind.SEDAN,
        seats=4,
        transmission=Transmission.AUTOMATIC,
        fuel=Fuel.OCTANE,
    )
    add("Dhaka Metro-Ga 11-0004", sedan)
    fleet.block_vehicle(
        manager,
        vehicle.public_id,
        period=DateRange(at(3), at(5)),
        reason=BlockReason.MAINTENANCE,
    )
    category = vehicle.category.public_id

    assert fleet.unblocked_vehicle_ids(category, DateRange(at(4), at(6))) == [
        free.public_id
    ]
    # Back-to-back with the block: the blocked vehicle is free again.
    assert fleet.unblocked_vehicle_ids(category, DateRange(at(5), at(7))) == [
        vehicle.public_id,
        free.public_id,
    ]


# --- authorization on every write ------------------------------------------------


def _writes(
    vehicle: Vehicle,
) -> dict[str, Callable[[FleetService, StaticActor], object]]:
    block_period = DateRange(at(3), at(5))
    return {
        "create_location": lambda f, a: f.create_location(
            a, name="N", slug="n", address="x"
        ),
        "create_category": lambda f, a: f.create_category(
            a,
            name="C",
            slug="c",
            kind=VehicleKind.SUV,
            seats=5,
            transmission=Transmission.MANUAL,
            fuel=Fuel.DIESEL,
        ),
        "add_vehicle": lambda f, a: f.add_vehicle(
            a,
            category_id=vehicle.category.public_id,
            home_location_id=vehicle.home_location.public_id,
            registration_no="Y 22-2222",
            model_year=2022,
        ),
        "change_vehicle_status": lambda f, a: f.change_vehicle_status(
            a, vehicle.public_id, VehicleStatus.IN_SERVICE
        ),
        "record_odometer": lambda f, a: f.record_odometer(a, vehicle.public_id, 50_000),
        "block_vehicle": lambda f, a: f.block_vehicle(
            a, vehicle.public_id, period=block_period, reason=BlockReason.MANUAL
        ),
    }


@pytest.mark.parametrize(
    "write",
    [
        "create_location",
        "create_category",
        "add_vehicle",
        "change_vehicle_status",
        "record_odometer",
        "block_vehicle",
    ],
)
def test_every_write_needs_fleet_manage_and_leaves_no_trace(
    fleet: FleetService, vehicle: Vehicle, write: str
) -> None:
    staff = actor_with(BOOKINGS_VIEW)
    counts = (
        Location.objects.count(),
        VehicleCategory.objects.count(),
        Vehicle.objects.count(),
        VehicleBlock.objects.count(),
        AuditLog.objects.count(),
    )

    with pytest.raises(PermissionDenied):
        _writes(vehicle)[write](fleet, staff)

    vehicle.refresh_from_db()
    assert (vehicle.status, vehicle.odometer_km) == (VehicleStatus.ACTIVE, 42_000)
    assert counts == (
        Location.objects.count(),
        VehicleCategory.objects.count(),
        Vehicle.objects.count(),
        VehicleBlock.objects.count(),
        AuditLog.objects.count(),
    )


def test_cancel_block_needs_fleet_manage(
    fleet: FleetService, manager: StaticActor, vehicle: Vehicle
) -> None:
    block = fleet.block_vehicle(
        manager,
        vehicle.public_id,
        period=DateRange(at(3), at(5)),
        reason=BlockReason.MANUAL,
    )

    with pytest.raises(PermissionDenied):
        fleet.cancel_block(actor_with(BOOKINGS_VIEW), block.public_id)
    assert VehicleBlock.objects.count() == 1


def test_category_pk_resolves_a_public_id_for_other_contexts(
    noah: VehicleCategory,
) -> None:
    assert category_pk(noah.public_id) == noah.pk
    with pytest.raises(NotFound):
        category_pk(uuid4())


# --- correcting a vehicle's details (FR-01) --------------------------------------


def _update(
    fleet: FleetService, actor: StaticActor, vehicle: Vehicle, **changes: Any
) -> Vehicle:
    fields: dict[str, Any] = {
        "category_id": vehicle.category.public_id,
        "home_location_id": vehicle.home_location.public_id,
        "registration_no": vehicle.registration_no,
        "model_year": vehicle.model_year,
        "colour": vehicle.colour,
    }
    return fleet.update_vehicle(actor, vehicle.public_id, **(fields | changes))


def test_updating_a_vehicle_audits_only_what_changed(
    fleet: FleetService, manager: StaticActor, vehicle: Vehicle, location: Location
) -> None:
    banani = fleet.create_location(manager, name="Banani", slug="banani", address="x")

    _update(
        fleet,
        manager,
        vehicle,
        registration_no=" Dhaka Metro-Cha ৫১-১২৩৫ ",
        home_location_id=banani.public_id,
    )

    vehicle.refresh_from_db()
    assert vehicle.registration_no == "Dhaka Metro-Cha ৫১-১২৩৫"
    assert vehicle.registration_key == "DHAKA METRO CHA 51 1235"
    assert vehicle.home_location == banani
    entry = last_audit()
    assert entry.action == "fleet.vehicle_updated"
    assert entry.before == {
        "registration_no": "Dhaka Metro-Cha 51-1234",
        "home_location": str(location.public_id),
    }
    assert entry.after == {
        "registration_no": "Dhaka Metro-Cha ৫১-১২৩৫",
        "home_location": str(banani.public_id),
    }


def test_saving_unchanged_details_leaves_no_audit_entry(
    fleet: FleetService, manager: StaticActor, vehicle: Vehicle
) -> None:
    count = AuditLog.objects.count()

    _update(fleet, manager, vehicle)

    assert AuditLog.objects.count() == count


def test_updating_to_another_cars_plate_is_a_duplicate(
    fleet: FleetService, manager: StaticActor, vehicle: Vehicle
) -> None:
    other = fleet.add_vehicle(
        manager,
        category_id=vehicle.category.public_id,
        home_location_id=vehicle.home_location.public_id,
        registration_no="Dhaka Metro-Ga 11-2222",
        model_year=2021,
    )

    # Its own plate, written differently, is not a clash.
    _update(fleet, manager, other, registration_no="DHAKA METRO GA 11 2222 ")
    with pytest.raises(DuplicateRegistration):
        _update(fleet, manager, other, registration_no="dhaka metro cha 51 1234")
    other.refresh_from_db()
    assert other.registration_no == "DHAKA METRO GA 11 2222"


def test_updating_checks_the_model_year(
    fleet: FleetService, manager: StaticActor, vehicle: Vehicle
) -> None:
    with pytest.raises(InvalidVehicleData):
        _update(fleet, manager, vehicle, model_year=2028)
    vehicle.refresh_from_db()
    assert vehicle.model_year == 2019


def test_updating_needs_fleet_manage(fleet: FleetService, vehicle: Vehicle) -> None:
    with pytest.raises(PermissionDenied):
        _update(fleet, actor_with(BOOKINGS_VIEW), vehicle, colour="Black")
    vehicle.refresh_from_db()
    assert vehicle.colour == "White"


def test_the_booking_lock_refuses_a_car_whose_type_changed(
    fleet: FleetService, manager: StaticActor, vehicle: Vehicle, noah: VehicleCategory
) -> None:
    """A booking that picked the car before a manager changed its type must
    not book it at the old type's price (PR 44 review)."""
    axio = fleet.create_category(
        manager,
        name="Axio",
        slug="axio",
        kind=VehicleKind.SEDAN,
        seats=4,
        transmission=Transmission.AUTOMATIC,
        fuel=Fuel.OCTANE,
    )
    period = DateRange(at(3), at(4))
    assert lock_unblocked_vehicle(vehicle.public_id, period, noah.pk) == vehicle.pk

    _update(fleet, manager, vehicle, category_id=axio.public_id)

    assert lock_unblocked_vehicle(vehicle.public_id, period, noah.pk) is None
    assert lock_unblocked_vehicle(vehicle.public_id, period, axio.pk) == vehicle.pk
