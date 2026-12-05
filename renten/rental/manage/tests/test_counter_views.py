"""Counter booking pages."""

from datetime import timedelta

import pytest
from django.test import Client
from django.urls import reverse

from renten.rental.bookings.models import Booking
from renten.rental.bookings.tests.conftest import World
from renten.rental.manage import views
from renten.rental.manage.tests.conftest import make_user

NEW = reverse("manage:new_booking")
TRIP = "pickup=2026-12-03T10:00&return_at=2026-12-05T10:00&service=SELF_DRIVE"


@pytest.fixture
def frozen(world: World, monkeypatch: pytest.MonkeyPatch) -> World:
    monkeypatch.setattr(views, "clock", lambda: world.clock)
    return world


@pytest.fixture
def desk(frozen: World) -> Client:
    client = Client()
    client.force_login(make_user("desk@example.com", "staff"))
    return client


def car_url(world: World) -> str:
    return reverse("manage:new_booking_car", args=[world.category.public_id])


def test_the_empty_form_asks_for_the_trip(desk: Client) -> None:
    page = desk.get(NEW).content.decode()
    assert 'type="datetime-local"' in page
    assert "Cars for this trip" not in page


def test_searching_lists_free_cars_with_their_price(
    desk: Client, frozen: World
) -> None:
    page = desk.get(f"{NEW}?{TRIP}").content.decode()
    assert "Noah" in page
    assert "৳10,000" in page  # 2 days, read as Dhaka time
    assert "4 free" in page
    assert car_url(frozen) in page


def test_a_return_before_pickup_is_explained(desk: Client) -> None:
    page = desk.get(
        f"{NEW}?pickup=2026-12-05T10:00&return_at=2026-12-03T10:00&service=SELF_DRIVE"
    ).content.decode()
    assert "Return must be after pickup." in page


def test_a_pickup_in_the_past_is_explained(desk: Client) -> None:
    page = desk.get(
        f"{NEW}?pickup=2026-11-30T10:00&return_at=2026-12-03T10:00&service=SELF_DRIVE"
    ).content.decode()
    assert "Pickup must be later than now." in page


def test_confirming_books_and_shows_the_booking(desk: Client, frozen: World) -> None:
    response = desk.post(
        f"{car_url(frozen)}?{TRIP}", {"phone": "01811000999", "name": "Nusrat Jahan"}
    )

    booking = Booking.objects.get()
    assert response.status_code == 302
    assert response["Location"] == reverse("manage:booking", args=[booking.public_id])
    page = desk.get(response["Location"]).content.decode()
    assert booking.ref in page
    assert "Nusrat Jahan" in page
    assert "To collect at pickup" in page
    assert "৳20,000" in page  # rental 10,000 + deposit 10,000


def test_a_new_customer_without_a_name_gets_told(desk: Client, frozen: World) -> None:
    response = desk.post(f"{car_url(frozen)}?{TRIP}", {"phone": "01811000999"})
    assert response.status_code == 200
    assert "enter their name" in response.content.decode()
    assert not Booking.objects.exists()


def test_a_sold_out_category_is_explained(desk: Client, frozen: World) -> None:
    start = frozen.clock.now() + timedelta(days=2)
    start = start.replace(hour=10)
    for _ in range(4):
        frozen.bookings.book_at_counter(
            frozen.owner, frozen.request(start, start + timedelta(days=2))
        )
    response = desk.post(f"{car_url(frozen)}?{TRIP}", {"phone": "01711000001"})
    assert "No car of this type is free" in response.content.decode()


def test_the_car_page_without_a_trip_goes_back_to_search(
    desk: Client, frozen: World
) -> None:
    response = desk.get(car_url(frozen))
    assert response.status_code == 302
    assert response["Location"].startswith(NEW)


def test_an_unknown_category_or_booking_is_404(desk: Client) -> None:
    from uuid import uuid4

    assert (
        desk.get(
            reverse("manage:new_booking_car", args=[uuid4()]) + f"?{TRIP}"
        ).status_code
        == 404
    )
    assert desk.get(reverse("manage:booking", args=[uuid4()])).status_code == 404


def test_an_editor_cannot_book(frozen: World) -> None:
    client = Client()
    client.force_login(make_user("ed@example.com", "editor"))
    assert client.get(NEW).status_code == 403
