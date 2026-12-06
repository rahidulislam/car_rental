"""The booking list page (T7): filters, search, paging and access."""

from datetime import timedelta

import pytest
from django.test import Client
from django.urls import reverse

from renten.rental.bookings import selectors
from renten.rental.bookings.models import Booking
from renten.rental.bookings.tests.conftest import World, at
from renten.rental.manage import views
from renten.rental.manage.tests.conftest import make_user

LIST = reverse("manage:bookings")


@pytest.fixture
def frozen(world: World, monkeypatch: pytest.MonkeyPatch) -> World:
    monkeypatch.setattr(views, "clock", lambda: world.clock)
    return world


def signed_in(role: str) -> Client:
    client = Client()
    client.force_login(make_user(f"{role}@example.com", role))
    return client


def counter(world: World, day: int, hour: int = 10) -> Booking:
    start = at(day, hour)
    return world.bookings.book_at_counter(
        world.owner, world.request(start, start + timedelta(days=1))
    )


def test_staff_see_every_booking_with_a_link_to_it(frozen: World) -> None:
    booking = counter(frozen, 2)
    page = signed_in("staff").get(LIST).content.decode()
    assert "All bookings" in page
    assert booking.ref in page
    assert reverse("manage:booking", args=[booking.public_id]) in page
    assert "2 Dec 2026, 10:00" in page  # Dhaka time
    assert "1 booking" in page


def test_the_sidebar_links_the_list(frozen: World) -> None:
    page = signed_in("staff").get(LIST).content.decode()
    assert f'href="{LIST}" class=' in page


def test_search_narrows_the_list_and_offers_to_clear(frozen: World) -> None:
    kept = counter(frozen, 2)
    other = counter(frozen, 4)
    page = signed_in("staff").get(LIST, {"q": kept.ref}).content.decode()
    assert "Matching bookings" in page
    assert kept.ref in page
    assert other.ref not in page
    assert "Clear filters" in page


def test_trip_dates_are_whole_days_in_dhaka(frozen: World) -> None:
    on_the_day = counter(frozen, 3, 23)  # 3 Dec 23:00 Dhaka, 17:00 UTC
    later = counter(frozen, 6)
    page = (
        signed_in("staff")
        .get(LIST, {"trip_from": "2026-12-03", "trip_to": "2026-12-03"})
        .content.decode()
    )
    assert on_the_day.ref in page
    assert later.ref not in page


def test_no_match_says_so(frozen: World) -> None:
    counter(frozen, 2)
    page = signed_in("staff").get(LIST, {"q": "nobody"}).content.decode()
    assert "No bookings match these filters." in page


def test_an_empty_company_points_to_the_counter(frozen: World) -> None:
    page = signed_in("staff").get(LIST).content.decode()
    assert "No bookings yet." in page
    assert reverse("manage:new_booking") in page


def test_bad_filters_are_explained_not_ignored(frozen: World) -> None:
    counter(frozen, 2)
    page = (
        signed_in("staff")
        .get(LIST, {"trip_from": "2026-12-05", "trip_to": "2026-12-01"})
        .content.decode()
    )
    assert "The end date must not be before the start." in page
    assert "Fix the filters above to see bookings." in page


def test_an_unknown_car_type_is_a_form_error(frozen: World) -> None:
    page = signed_in("staff").get(LIST, {"car_type": "x"}).content.decode()
    assert "Fix the filters above to see bookings." in page


def test_pages_keep_the_filters(frozen: World, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(selectors, "PAGE_SIZE", 1)
    first, second = counter(frozen, 2), counter(frozen, 4)
    client = signed_in("staff")

    page = client.get(LIST, {"status": "CONFIRMED"}).content.decode()
    assert second.ref in page and first.ref not in page
    assert "Page 1 of 2" in page
    assert "?status=CONFIRMED&amp;page=2" in page

    page = client.get(LIST, {"status": "CONFIRMED", "page": "2"}).content.decode()
    assert first.ref in page
    page = client.get(LIST, {"page": "junk"}).content.decode()
    assert "Page 1 of 2" in page


def test_one_location_hides_the_location_filter(frozen: World) -> None:
    page = signed_in("staff").get(LIST).content.decode()
    assert 'name="location"' not in page
    frozen.fleet.create_location(
        frozen.owner, name="Banani", slug="banani", address="x"
    )
    page = signed_in("manager").get(LIST).content.decode()
    assert 'name="location"' in page


@pytest.mark.parametrize("role", ["editor", "chauffeur"])
def test_roles_without_bookings_view_get_403(frozen: World, role: str) -> None:
    client = signed_in(role)
    assert client.get(LIST).status_code == 403
    assert client.get(LIST, {"trip_from": "bad"}).status_code == 403


def test_visitors_are_sent_to_sign_in(db: None) -> None:
    response = Client().get(LIST)
    assert response.status_code == 302
    assert reverse("manage:login") in response["Location"]


def test_the_list_refuses_post(frozen: World) -> None:
    assert signed_in("staff").post(LIST).status_code == 405
