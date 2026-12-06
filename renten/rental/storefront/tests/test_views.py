"""Customer site pages: language URLs and the trip search page."""

from typing import Any

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import translation

from renten.rental.bookings.tests.conftest import World
from renten.rental.storefront import views

TRIP = "pickup=2026-12-03T10:00&return_at=2026-12-05T10:00&service=SELF_DRIVE"


@pytest.fixture
def frozen(world: World, monkeypatch: pytest.MonkeyPatch) -> World:
    monkeypatch.setattr(views, "clock", lambda: world.clock)
    return world


def cars_url(language: str) -> str:
    with translation.override(language):
        return reverse("storefront:cars")


def test_the_site_root_opens_in_the_company_language(
    client: Client, settings: Any
) -> None:
    settings.RENTEN_SITE_LANGUAGE = "bn"
    response = client.get("/")
    assert response.status_code == 302
    assert response["Location"] == "/bn/cars/"


def test_pages_are_served_in_bengali_and_english(client: Client, db: None) -> None:
    assert cars_url("bn") == "/bn/cars/"
    bengali = client.get("/bn/cars/").content.decode()
    english = client.get("/en/cars/").content.decode()
    assert '<html lang="bn">' in bengali
    assert "খালি গাড়ি খুঁজুন" in bengali
    assert "Find free cars" in english


def test_the_language_switch_keeps_the_page_and_the_trip(
    client: Client, frozen: World
) -> None:
    page = client.get(f"/bn/cars/?{TRIP}").content.decode()
    switch = TRIP.replace(":", "%3A").replace("&", "&amp;")
    assert f'href="/en/cars/?{switch}"' in page


def test_the_empty_page_asks_for_the_trip(client: Client, db: None) -> None:
    page = client.get("/en/cars/").content.decode()
    assert 'type="datetime-local"' in page
    assert "Cars for your trip" not in page


def test_searching_lists_free_cars_with_the_trip_price(
    client: Client, frozen: World
) -> None:
    page = client.get(f"/en/cars/?{TRIP}").content.decode()
    assert "Cars for your trip" in page
    assert "Noah" in page
    assert "৳10,000" in page  # 2 days, read as Dhaka time
    assert "3 free" in page


def test_a_return_before_pickup_is_explained(client: Client, db: None) -> None:
    page = client.get(
        "/en/cars/?pickup=2026-12-05T10:00&return_at=2026-12-03T10:00"
        "&service=SELF_DRIVE"
    ).content.decode()
    assert "Return must be after pickup." in page


def test_a_pickup_in_the_past_is_explained(client: Client, frozen: World) -> None:
    page = client.get(
        "/en/cars/?pickup=2026-11-30T10:00&return_at=2026-12-03T10:00"
        "&service=SELF_DRIVE"
    ).content.decode()
    assert "Pick a time later than now." in page


def test_the_phone_shows_only_when_the_company_set_one(
    client: Client, frozen: World, settings: Any
) -> None:
    settings.RENTEN_COMPANY_PHONE = ""
    page = client.get(f"/en/cars/?{TRIP}").content.decode()
    assert "tel:" not in page
    assert "Online booking is coming soon." in page

    settings.RENTEN_COMPANY_PHONE = "+880 1711-000000"
    page = client.get(f"/en/cars/?{TRIP}").content.decode()
    assert 'href="tel:+8801711000000"' in page
    assert "Call to book" in page
