"""Car types: adding, correcting and their photos (FR-01)."""

from collections.abc import Callable
from io import BytesIO
from typing import Any

import pytest
from django.core.files.storage import default_storage
from PIL import Image

from renten.rental.fleet.domain import (
    Fuel,
    InvalidVehicleData,
    Transmission,
    VehicleKind,
    VehicleStatus,
)
from renten.rental.fleet.models import Vehicle, VehicleCategory
from renten.rental.fleet.selectors import FleetQueries
from renten.rental.fleet.services import FleetService
from renten.shared.audit.models import AuditLog
from renten.shared.clock import FixedClock
from renten.shared.errors import NotFound
from renten.shared.permissions import BOOKINGS_VIEW, PermissionDenied
from renten.shared.testing import StaticActor, actor_with
from renten.shared.uploads import RejectedUpload

pytestmark = pytest.mark.django_db

DETAILS: dict[str, Any] = {
    "kind": VehicleKind.SEDAN,
    "seats": 4,
    "transmission": Transmission.AUTOMATIC,
    "fuel": Fuel.OCTANE,
    "bags": 2,
}


def photo(colour: str = "red", size: tuple[int, int] = (800, 600)) -> BytesIO:
    out = BytesIO()
    Image.new("RGB", size, colour).save(out, "JPEG")
    out.seek(0)
    return out


def last_audit() -> AuditLog:
    entry = AuditLog.objects.order_by("-id").first()
    assert entry is not None
    return entry


# --- adding and correcting ---------------------------------------------------


def test_slug_comes_from_the_name_and_stays_unique(
    fleet: FleetService, manager: StaticActor
) -> None:
    first = fleet.create_category(manager, name="Toyota Axio", **DETAILS)
    second = fleet.create_category(manager, name="Toyota  Axio!", **DETAILS)
    bengali = fleet.create_category(manager, name="টয়োটা এক্সিও", **DETAILS)

    assert (first.slug, second.slug, bengali.slug) == (
        "toyota-axio",
        "toyota-axio-2",
        "car-type",
    )


@pytest.mark.parametrize(
    "bad", [{"name": "  "}, {"seats": 0}, {"seats": 61}, {"bags": 31}]
)
def test_a_car_type_needs_a_name_seats_and_sane_bags(
    fleet: FleetService, manager: StaticActor, bad: dict[str, Any]
) -> None:
    with pytest.raises(InvalidVehicleData):
        fleet.create_category(manager, **({"name": "X"} | DETAILS | bad))
    assert not VehicleCategory.objects.exists()


def test_correcting_details_keeps_the_slug_and_audits_the_change(
    fleet: FleetService, manager: StaticActor, noah: VehicleCategory
) -> None:
    fleet.update_category(
        manager,
        noah.public_id,
        name=" Toyota Noah (hybrid) ",
        kind=VehicleKind.MICROBUS,
        seats=7,
        transmission=Transmission.AUTOMATIC,
        fuel=Fuel.HYBRID,
        bags=4,
        description="Sliding doors.",
    )

    noah.refresh_from_db()
    assert (noah.name, noah.slug, noah.seats, noah.fuel) == (
        "Toyota Noah (hybrid)",
        "noah",
        7,
        Fuel.HYBRID,
    )
    audit = last_audit()
    assert audit.action == "fleet.category_updated"
    assert audit.before == {
        "name": "Toyota Noah or similar",
        "seats": 8,
        "fuel": "OCTANE",
        "description": "",
    }


def test_saving_unchanged_details_writes_no_audit(
    fleet: FleetService, manager: StaticActor, noah: VehicleCategory
) -> None:
    before = AuditLog.objects.count()
    fleet.update_category(
        manager,
        noah.public_id,
        name=noah.name,
        kind=VehicleKind(noah.kind),
        seats=noah.seats,
        transmission=Transmission(noah.transmission),
        fuel=Fuel(noah.fuel),
        bags=noah.bags,
    )
    assert AuditLog.objects.count() == before


# --- photos ------------------------------------------------------------------


def test_a_photo_is_stored_as_a_clean_webp_and_shown_to_customers(
    fleet: FleetService, manager: StaticActor, noah: VehicleCategory
) -> None:
    fleet.set_category_photo(manager, noah.public_id, photo(size=(4000, 3000)))

    noah.refresh_from_db()
    assert noah.photo.name is not None
    assert noah.photo.name.startswith(f"car-types/{noah.public_id}-")
    assert noah.photo.name.endswith(".webp")
    with default_storage.open(noah.photo.name) as stored:
        image = Image.open(stored)
        assert (image.format, image.size) == ("WEBP", (1600, 1200))
    assert fleet.category("noah").photo_url == default_storage.url(noah.photo.name)
    assert last_audit().action == "fleet.category_photo_changed"


def test_replacing_a_photo_deletes_the_old_file_after_commit(
    fleet: FleetService,
    manager: StaticActor,
    noah: VehicleCategory,
    django_capture_on_commit_callbacks: Callable[..., Any],
) -> None:
    with django_capture_on_commit_callbacks(execute=True):
        fleet.set_category_photo(manager, noah.public_id, photo("red"))
    noah.refresh_from_db()
    old = noah.photo.name or ""

    with django_capture_on_commit_callbacks(execute=True):
        fleet.set_category_photo(manager, noah.public_id, photo("blue"))

    noah.refresh_from_db()
    assert noah.photo.name not in (None, old)  # a new name: no cache shows the old
    assert default_storage.exists(noah.photo.name or "")
    assert not default_storage.exists(old)


def test_removing_the_photo_falls_back_to_the_placeholder(
    fleet: FleetService,
    manager: StaticActor,
    noah: VehicleCategory,
    django_capture_on_commit_callbacks: Callable[..., Any],
) -> None:
    with django_capture_on_commit_callbacks(execute=True):
        fleet.set_category_photo(manager, noah.public_id, photo())
    noah.refresh_from_db()
    old = noah.photo.name or ""

    with django_capture_on_commit_callbacks(execute=True):
        fleet.remove_category_photo(manager, noah.public_id)

    noah.refresh_from_db()
    assert not noah.photo
    assert not default_storage.exists(old)
    assert fleet.category("noah").photo_url == ""
    assert last_audit().action == "fleet.category_photo_removed"


def test_a_file_that_is_not_a_photo_is_refused_and_changes_nothing(
    fleet: FleetService, manager: StaticActor, noah: VehicleCategory
) -> None:
    audits = AuditLog.objects.count()
    with pytest.raises(RejectedUpload):
        fleet.set_category_photo(manager, noah.public_id, BytesIO(b"<svg></svg>"))
    noah.refresh_from_db()
    assert not noah.photo
    assert AuditLog.objects.count() == audits


def test_unknown_car_type_is_not_found(
    fleet: FleetService, manager: StaticActor
) -> None:
    with pytest.raises(NotFound):
        fleet.remove_category_photo(manager, VehicleCategory().public_id)


# --- authorization -------------------------------------------------------------

WRITES: dict[str, Callable[[FleetService, StaticActor, VehicleCategory], object]] = {
    "update_category": lambda f, a, c: f.update_category(
        a, c.public_id, name="Y", **DETAILS
    ),
    "set_category_photo": lambda f, a, c: f.set_category_photo(a, c.public_id, photo()),
    "remove_category_photo": lambda f, a, c: f.remove_category_photo(a, c.public_id),
}


@pytest.mark.parametrize("write", sorted(WRITES))
def test_every_car_type_write_needs_fleet_manage(
    fleet: FleetService, noah: VehicleCategory, write: str
) -> None:
    audits = AuditLog.objects.count()
    with pytest.raises(PermissionDenied):
        WRITES[write](fleet, actor_with(BOOKINGS_VIEW), noah)
    noah.refresh_from_db()
    assert (noah.name, bool(noah.photo)) == ("Toyota Noah or similar", False)
    assert AuditLog.objects.count() == audits


# --- the list for /manage/ ---------------------------------------------------------


def test_car_types_count_their_cars_in_and_out_of_service(
    clock: FixedClock, manager: StaticActor, vehicle: Vehicle, fleet: FleetService
) -> None:
    second = fleet.add_vehicle(
        manager,
        category_id=vehicle.category.public_id,
        home_location_id=vehicle.home_location.public_id,
        registration_no="Dhaka Metro-Ga 11-1111",
        model_year=2020,
    )
    fleet.change_vehicle_status(manager, second.public_id, VehicleStatus.IN_SERVICE)
    fleet.create_category(manager, name="Toyota Axio", **DETAILS)

    rows = FleetQueries(clock).car_types(manager)

    assert [(r.category.name, r.in_fleet, r.out_of_service) for r in rows] == [
        ("Toyota Axio", 0, 0),  # fewest seats first
        ("Toyota Noah or similar", 1, 1),
    ]
    with pytest.raises(PermissionDenied):
        FleetQueries(clock).car_types(actor_with(BOOKINGS_VIEW))
