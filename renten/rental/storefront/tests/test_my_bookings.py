"""My bookings pages: ask for a link, then open the list it points to."""

from typing import Any

import pytest
from django.core import signing
from django.test import Client

from renten.rental.bookings.links import bookings_list_token
from renten.rental.bookings.tests.conftest import World, at
from renten.rental.storefront import views


@pytest.fixture
def frozen(world: World, monkeypatch: pytest.MonkeyPatch) -> World:
    monkeypatch.setattr(views, "clock", lambda: world.clock)
    return world


@pytest.fixture
def booked(frozen: World) -> Any:
    customer = frozen.customers.register_customer(
        frozen.owner, name="Nusrat", phone="01811000999", email="n@example.com"
    )
    return frozen.bookings.hold(frozen.owner, frozen.request(at(3), at(5), customer))


def test_the_form_says_the_same_for_known_and_unknown_emails(
    client: Client, booked: Any
) -> None:
    for email in ("n@example.com", "nobody@example.com"):
        response = client.post("/en/my-bookings/", {"email": email})
        assert response.status_code == 302
        assert response["Location"] == "/en/my-bookings/?sent=1"
    html = client.get("/en/my-bookings/?sent=1").content.decode()
    assert "Check your email" in html


def test_the_link_lists_the_bookings_for_that_email(
    client: Client, booked: Any
) -> None:
    html = client.get(
        f"/en/my-bookings/{bookings_list_token('N@example.com')}/"
    ).content.decode()
    assert booked.ref in html
    assert "Waiting for payment" in html
    assert 'href="/en/booking/' in html


def test_an_email_without_bookings_shows_none(client: Client, booked: Any) -> None:
    html = client.get(
        f"/en/my-bookings/{bookings_list_token('other@example.com')}/"
    ).content.decode()
    assert "No bookings yet." in html


def test_an_old_or_forged_link_asks_again(
    client: Client, booked: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert client.get("/en/my-bookings/forged/").status_code == 410
    token = bookings_list_token("n@example.com")
    real_loads = signing.loads
    monkeypatch.setattr(
        signing, "loads", lambda *a, **k: real_loads(*a, **{**k, "max_age": -1})
    )
    response = client.get(f"/en/my-bookings/{token}/")
    assert response.status_code == 410
    assert "This link has expired" in response.content.decode()


def test_the_menu_links_to_my_bookings(client: Client, db: None) -> None:
    assert 'href="/bn/my-bookings/"' in client.get("/bn/cars/").content.decode()
