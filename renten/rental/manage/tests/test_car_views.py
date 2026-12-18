"""The car pages (FR-01, FR-10): list, add, edit, status, odometer, blocks."""

from datetime import timedelta
from uuid import uuid4

import pytest
from django.test import Client
from django.urls import reverse

from renten.rental.bookings.tests.conftest import NOW, World, at
from renten.rental.fleet.domain import (
    BlockReason,
    Fuel,
    Transmission,
    VehicleKind,
    VehicleStatus,
)
from renten.rental.fleet.models import Location, Vehicle, VehicleBlock
from renten.rental.manage import views
from renten.rental.manage.tests.conftest import make_user
from renten.shared.periods import DateRange

LIST = reverse("manage:cars")
NEW = reverse("manage:new_car")


@pytest.fixture
def frozen(world: World, monkeypatch: pytest.MonkeyPatch) -> World:
    monkeypatch.setattr(views, "clock", lambda: world.clock)
    return world


def signed_in(role: str) -> Client:
    client = Client()
    client.force_login(make_user(f"{role}@example.com", role))
    return client


def car_url(vehicle: Vehicle, name: str = "car") -> str:
    return reverse(f"manage:{name}", args=[vehicle.public_id])


def local(day: int, hour: int) -> str:
    return f"2026-12-{day:02d}T{hour:02d}:00"


# --- list ---------------------------------------------------------------------


def test_managers_see_every_car_with_the_fleet_summary(frozen: World) -> None:
    first = frozen.vehicles[0]
    frozen.fleet.block_vehicle(
        frozen.owner,
        first.public_id,
        period=DateRange(NOW - timedelta(hours=1), at(3, 18)),
        reason=BlockReason.MAINTENANCE,
    )

    page = signed_in("manager").get(LIST).content.decode()

    assert "All cars" in page
    assert "4 cars" in page
    assert car_url(first) in page
    assert "Blocked until 3 Dec, 18:00" in page  # Dhaka time
    assert "Fleet at a glance" in page
    assert f'href="{LIST}" class=' in page  # the sidebar links here


def test_search_finds_a_plate_typed_with_bengali_digits(frozen: World) -> None:
    page = signed_in("manager").get(LIST, {"q": "৫১-০০০২"}).content.decode()

    assert "Matching cars" in page
    assert "Dhaka Metro-Cha 51-0002" in page
    assert "Dhaka Metro-Cha 51-0001" not in page
    assert "Clear filters" in page


def test_no_match_says_so(frozen: World) -> None:
    page = signed_in("manager").get(LIST, {"q": "Ga 99"}).content.decode()
    assert "No cars match these filters." in page


def test_a_bad_filter_shows_an_error_not_a_crash(frozen: World) -> None:
    page = signed_in("manager").get(LIST, {"status": "FLYING"}).content.decode()
    assert "Fix the filters above to see cars." in page


def test_an_empty_fleet_explains_what_is_missing(db: None) -> None:
    page = signed_in("manager").get(LIST).content.decode()
    assert "A car needs a car type and a pickup location." in page
    assert 'href="/manage/cars/types/">Set up car types' in page
    assert NEW not in page


def test_counter_staff_cannot_open_the_car_pages(frozen: World) -> None:
    client = signed_in("staff")
    assert client.get(LIST).status_code == 403
    assert client.get(car_url(frozen.vehicles[0])).status_code == 403
    assert client.post(NEW, {}).status_code == 403


def test_visitors_are_sent_to_sign_in(frozen: World) -> None:
    response = Client().get(LIST)
    assert response.status_code == 302
    assert reverse("manage:login") in response["Location"]


# --- add and edit -----------------------------------------------------------------


def car_form(world: World, **changes: object) -> dict[str, object]:
    location = Location.objects.get()
    return {
        "registration_no": "Dhaka Metro-Ga 11-2233",
        "car_type": str(world.category.public_id),
        "location": str(location.public_id),
        "model_year": 2022,
        "colour": "Silver",
        "odometer_km": 15000,
    } | changes


def test_adding_a_car_puts_it_in_the_fleet(frozen: World) -> None:
    client = signed_in("manager")
    response = client.post(NEW, car_form(frozen))

    vehicle = Vehicle.objects.get(registration_no="Dhaka Metro-Ga 11-2233")
    assert response.status_code == 302
    assert response["Location"] == car_url(vehicle)
    assert (vehicle.status, vehicle.odometer_km) == (VehicleStatus.ACTIVE, 15000)
    page = client.get(response["Location"]).content.decode()
    assert "is in the fleet and can be booked." in page
    assert "15,000 km" in page


def test_a_duplicate_plate_is_refused_on_the_form(frozen: World) -> None:
    response = signed_in("manager").post(
        NEW, car_form(frozen, registration_no="DHAKA METRO CHA 51 0001")
    )
    assert response.status_code == 200
    assert "Another car already has this registration number." in (
        response.content.decode()
    )
    assert Vehicle.objects.count() == 4


def test_a_future_model_year_is_refused_on_the_form(frozen: World) -> None:
    page = signed_in("manager").post(NEW, car_form(frozen, model_year=2030))
    assert "Enter a year from 1980 to 2027." in page.content.decode()


def test_editing_fixes_details_and_keeps_the_odometer(frozen: World) -> None:
    vehicle = frozen.vehicles[0]
    client = signed_in("manager")
    form = client.get(car_url(vehicle, "edit_car")).content.decode()
    assert 'value="Dhaka Metro-Cha 51-0001"' in form
    assert "Odometer" not in form

    response = client.post(
        car_url(vehicle, "edit_car"),
        car_form(frozen, registration_no="Dhaka Metro-Cha 51-0101", colour="Black"),
    )

    assert response["Location"] == car_url(vehicle)
    vehicle.refresh_from_db()
    assert (vehicle.registration_no, vehicle.colour) == (
        "Dhaka Metro-Cha 51-0101",
        "Black",
    )


def test_a_booked_car_keeps_its_car_type(frozen: World) -> None:
    booking = frozen.bookings.book_at_counter(
        frozen.owner, frozen.request(at(3), at(4))
    )
    vehicle = Vehicle.objects.get(pk=booking.vehicle_id)
    other_type = frozen.fleet.create_category(
        frozen.owner,
        name="Axio",
        slug="axio",
        kind=VehicleKind.SEDAN,
        seats=4,
        transmission=Transmission.AUTOMATIC,
        fuel=Fuel.OCTANE,
    )

    page = signed_in("manager").post(
        car_url(vehicle, "edit_car"),
        car_form(
            frozen,
            registration_no=vehicle.registration_no,
            car_type=str(other_type.public_id),
        ),
    )

    assert "its car type cannot change now" in page.content.decode()
    vehicle.refresh_from_db()
    assert vehicle.category_id == frozen.category.pk


# --- status and odometer ------------------------------------------------------------


def test_taking_a_car_out_of_service(frozen: World) -> None:
    vehicle = frozen.vehicles[0]
    client = signed_in("manager")
    response = client.post(car_url(vehicle, "car_status"), {"status": "IN_SERVICE"})

    assert response["Location"] == car_url(vehicle)
    vehicle.refresh_from_db()
    assert vehicle.status == VehicleStatus.IN_SERVICE
    page = client.get(car_url(vehicle)).content.decode()
    assert "Out of service" in page
    assert "Block the car" not in page  # nothing to block while it is off


def test_retiring_needs_the_confirmation_box(frozen: World) -> None:
    vehicle = frozen.vehicles[0]
    client = signed_in("manager")

    refused = client.post(car_url(vehicle, "car_status"), {"status": "RETIRED"})
    assert "Tick this box to retire the car." in refused.content.decode()
    vehicle.refresh_from_db()
    assert vehicle.status == VehicleStatus.ACTIVE

    client.post(car_url(vehicle, "car_status"), {"status": "RETIRED", "confirm": "on"})
    vehicle.refresh_from_db()
    assert vehicle.status == VehicleStatus.RETIRED
    page = client.get(car_url(vehicle)).content.decode()
    assert "Change status" not in page
    assert "Edit details" not in page


def test_a_car_with_bookings_stays_in_the_fleet(frozen: World) -> None:
    booking = frozen.bookings.book_at_counter(
        frozen.owner, frozen.request(at(3), at(4))
    )
    vehicle = Vehicle.objects.get(pk=booking.vehicle_id)

    page = signed_in("manager").post(
        car_url(vehicle, "car_status"), {"status": "IN_SERVICE"}
    )

    assert "This car has upcoming bookings." in page.content.decode()
    assert "Bookings for this car" in page.content.decode()
    vehicle.refresh_from_db()
    assert vehicle.status == VehicleStatus.ACTIVE


def test_the_odometer_only_moves_forward(frozen: World) -> None:
    vehicle = frozen.vehicles[0]
    client = signed_in("manager")
    client.post(car_url(vehicle, "car_odometer"), {"km": 1200})

    page = client.post(car_url(vehicle, "car_odometer"), {"km": 900})

    assert "cannot go back" in page.content.decode()
    vehicle.refresh_from_db()
    assert vehicle.odometer_km == 1200


# --- blocks -----------------------------------------------------------------------


def block(client: Client, vehicle: Vehicle, start: str, end: str) -> str:
    return client.post(
        car_url(vehicle, "car_block"),
        {"start": start, "end": end, "reason": "MAINTENANCE", "note": "Brake pads"},
        follow=True,
    ).content.decode()


def test_blocking_a_car_reads_the_times_as_dhaka_time(frozen: World) -> None:
    vehicle = frozen.vehicles[0]

    page = block(signed_in("manager"), vehicle, local(5, 9), local(6, 18))

    assert "Blocked. The car cannot be booked during these times." in page
    stored = VehicleBlock.objects.get(vehicle=vehicle)
    assert stored.period.lower == at(5, 9)
    assert stored.period.upper == at(6, 18)
    assert stored.note == "Brake pads"
    assert "5 Dec 2026, 09:00" in page


def test_blocking_over_a_booking_is_refused(frozen: World) -> None:
    booking = frozen.bookings.book_at_counter(
        frozen.owner, frozen.request(at(3), at(4))
    )
    vehicle = Vehicle.objects.get(pk=booking.vehicle_id)

    page = block(signed_in("manager"), vehicle, local(3, 12), local(3, 15))

    assert "The car is booked during these times." in page
    assert not VehicleBlock.objects.exists()


def test_overlapping_and_finished_blocks_are_refused(frozen: World) -> None:
    vehicle = frozen.vehicles[0]
    client = signed_in("manager")
    block(client, vehicle, local(5, 9), local(6, 9))

    assert "already blocked during part of these times" in block(
        client, vehicle, local(5, 18), local(7, 9)
    )
    assert "A block must end later than now." in block(
        client, vehicle, "2026-11-20T09:00", "2026-11-21T09:00"
    )
    assert "The end must be after the start." in block(
        client, vehicle, local(8, 9), local(8, 9)
    )
    assert VehicleBlock.objects.count() == 1


def test_removing_a_block_frees_the_car(frozen: World) -> None:
    vehicle = frozen.vehicles[0]
    client = signed_in("manager")
    block(client, vehicle, local(5, 9), local(6, 9))
    stored = VehicleBlock.objects.get()

    page = client.post(
        reverse("manage:cancel_car_block", args=[vehicle.public_id, stored.public_id]),
        follow=True,
    ).content.decode()

    assert "Block removed." in page
    assert not VehicleBlock.objects.exists()


def test_a_block_is_removed_only_through_its_own_car(frozen: World) -> None:
    first, second = frozen.vehicles[:2]
    client = signed_in("manager")
    block(client, first, local(5, 9), local(6, 9))
    stored = VehicleBlock.objects.get()

    wrong_car = reverse(
        "manage:cancel_car_block", args=[second.public_id, stored.public_id]
    )
    unknown = reverse("manage:cancel_car_block", args=[first.public_id, uuid4()])

    assert client.post(wrong_car).status_code == 404
    assert client.post(unknown).status_code == 404
    assert VehicleBlock.objects.count() == 1


def test_an_unknown_car_is_404(frozen: World) -> None:
    response = signed_in("manager").get(reverse("manage:car", args=[uuid4()]))
    assert response.status_code == 404
