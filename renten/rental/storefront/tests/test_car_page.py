"""The car page (C2): one car type, its rules, and the price for the trip."""

import pytest
from django.test import Client

from renten.rental.bookings.tests.conftest import World, at
from renten.rental.storefront import views

TRIP = "pickup=2026-12-03T10:00&return_at=2026-12-05T10:00"


@pytest.fixture
def frozen(world: World, monkeypatch: pytest.MonkeyPatch) -> World:
    monkeypatch.setattr(views, "clock", lambda: world.clock)
    return world


def page(client: Client, url: str) -> str:
    response = client.get(url)
    assert response.status_code == 200
    return response.content.decode()


def test_shows_the_car_type_and_its_day_price(client: Client, frozen: World) -> None:
    html = page(client, "/en/cars/noah/")
    assert "Noah" in html
    assert "Microbus" in html
    assert "৳5,000" in html
    assert "Enter your dates to see the full price." in html


def test_is_served_in_bengali(client: Client, frozen: World) -> None:
    html = page(client, "/bn/cars/noah/")
    assert '<html lang="bn">' in html
    assert "মাইক্রোবাস" in html


def test_an_unknown_car_is_not_found(client: Client, frozen: World) -> None:
    assert client.get("/en/cars/missing/").status_code == 404


def test_prices_the_trip_with_every_line(client: Client, frozen: World) -> None:
    html = page(client, f"/en/cars/noah/?{TRIP}&service=SELF_DRIVE")
    assert "Free for your dates" in html
    assert "৳5,000 × 2 days" in html
    assert "Refundable deposit" in html
    assert "৳20,000" in html  # 2 days + deposit
    assert "NID or passport, and a driving licence" in html
    assert "Cancel 48 hours or more before pickup: 100% of the rental back" in html
    assert "Later than that: no refund" in html


def test_changing_the_service_reprices_the_trip(client: Client, frozen: World) -> None:
    html = page(client, f"/en/cars/noah/?{TRIP}&service=CHAUFFEUR")
    # The test rate plan offers no driver, so there is no price to show.
    assert "No price for these times. Please call us." in html


def test_a_taken_car_says_so(client: Client, frozen: World) -> None:
    for n, _ in enumerate(frozen.vehicles):
        customer = frozen.add_customer(f"0171100010{n}")
        frozen.bookings.hold(frozen.owner, frozen.request(at(3), at(5), customer))
    html = page(client, f"/en/cars/noah/?{TRIP}&service=SELF_DRIVE")
    assert "Not free for your dates" in html
    assert "Call to book" not in html


def test_a_past_pickup_is_explained(client: Client, frozen: World) -> None:
    html = page(
        client,
        "/en/cars/noah/?pickup=2026-11-30T10:00&return_at=2026-12-03T10:00"
        "&service=SELF_DRIVE",
    )
    assert "Pick a time later than now." in html


def test_the_search_results_link_to_the_car_page(client: Client, frozen: World) -> None:
    html = page(client, f"/en/cars/?{TRIP}&service=SELF_DRIVE")
    assert 'href="/en/cars/noah/?pickup=' in html


def test_the_price_lines_are_in_bengali(client: Client, frozen: World) -> None:
    html = page(client, f"/bn/cars/noah/?{TRIP}&service=SELF_DRIVE")
    assert "৳5,000 × 2 দিন" in html
    assert "এর পরে বাতিল করলে: কোনো টাকা ফেরত নেই" in html
