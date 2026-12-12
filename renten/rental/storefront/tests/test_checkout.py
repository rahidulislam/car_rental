"""Guest checkout (C3): book without an account, then pay online."""

from typing import Any
from uuid import uuid4

import pytest
from django.test import Client

from renten.rental.bookings.links import booking_token
from renten.rental.bookings.tests.conftest import World, at
from renten.rental.customers.services import CustomerService
from renten.rental.payments.adapters.fake import FakeGateway
from renten.rental.payments.domain import GatewayUnavailable
from renten.rental.payments.services import PaymentService
from renten.rental.storefront import views
from renten.shared.actors import ActorRef
from renten.shared.periods import DateRange

TRIP = "pickup=2026-12-03T10:00&return_at=2026-12-05T10:00&service=SELF_DRIVE"
BOOK = f"/en/cars/noah/book/?{TRIP}"
GUEST = {"name": "Nusrat Jahan", "phone": "01811000999", "email": "nusrat@example.com"}
EPS = {
    "merchant_id": "m",
    "store_id": "s",
    "username": "u",
    "password": "p",
    "hash_key": "k",
}


@pytest.fixture
def gateway(world: World, monkeypatch: pytest.MonkeyPatch) -> FakeGateway:
    gateway = FakeGateway()
    payments = PaymentService(
        world.clock, world.bookings, gateway_for=lambda _: gateway
    )
    payments.configure_gateway("eps", EPS, live=False, by=ActorRef.system("test"))
    monkeypatch.setattr(views, "clock", lambda: world.clock)
    monkeypatch.setattr(views, "payments", lambda: payments)
    return gateway


def test_the_car_page_offers_online_booking(
    client: Client, gateway: FakeGateway
) -> None:
    html = client.get(f"/en/cars/noah/?{TRIP}").content.decode()
    assert (
        f'href="/en/cars/noah/book/?{TRIP.replace("&", "&amp;").replace(":", "%3A")}"'
        in html
    )
    assert "Book now" in html


def test_search_results_offer_booking_straight_away(
    client: Client, gateway: FakeGateway
) -> None:
    html = client.get(f"/en/cars/?{TRIP}").content.decode()
    trip = TRIP.replace("&", "&amp;").replace(":", "%3A")
    assert f'href="/en/cars/noah/book/?{trip}"' in html


def test_shows_the_trip_and_asks_who_is_booking(
    client: Client, gateway: FakeGateway
) -> None:
    html = client.get(BOOK).content.decode()
    assert "Your details" in html
    assert 'autocomplete="tel"' in html
    assert "Pay ৳20,000" in html  # 2 days + deposit


def test_a_guest_is_sent_to_pay_for_a_held_car(
    client: Client, gateway: FakeGateway, world: World
) -> None:
    response = client.post(BOOK, GUEST)
    assert response.status_code == 302
    assert response["Location"].startswith("https://fake.gateway.test/pay/")

    [sent] = gateway.requests.values()
    assert sent.customer_name == "Nusrat Jahan"
    assert sent.customer_email == "nusrat@example.com"
    assert sent.amount.paisa == 20_000_00
    assert sent.return_urls.success.startswith("http://testserver/payments/")
    customer = CustomerService(world.clock).find_by_phone(world.owner, GUEST["phone"])
    assert customer.preferred_language == "en"
    assert (
        world.bookings.available_count(
            world.category.public_id, DateRange(at(3), at(5))
        )
        == 2
    )


def test_an_existing_customer_keeps_their_details(
    client: Client, gateway: FakeGateway, world: World
) -> None:
    client.post(BOOK, {**GUEST, "phone": "01711000001", "email": "other@example.com"})
    [sent] = gateway.requests.values()
    assert sent.customer_name == "A"  # the stored customer, not what was typed
    assert sent.customer_email == ""


def test_a_wrong_phone_is_explained(client: Client, gateway: FakeGateway) -> None:
    html = client.post(BOOK, {**GUEST, "phone": "12345"}).content.decode()
    assert "Enter a Bangladeshi mobile number." in html
    assert not gateway.requests


def test_missing_details_are_explained(client: Client, gateway: FakeGateway) -> None:
    html = client.post(BOOK, {"name": "", "phone": "", "email": "x"}).content.decode()
    assert html.count('role="alert"') == 3


def test_a_taken_car_cannot_be_booked(
    client: Client, gateway: FakeGateway, world: World
) -> None:
    for n, _ in enumerate(world.vehicles):
        customer = world.add_customer(f"0171100020{n}")
        world.bookings.hold(world.owner, world.request(at(3), at(5), customer))
    html = client.get(BOOK).content.decode()
    assert "This car is taken for these times." in html
    assert "Your details" in html and "Pay ৳" not in html


def test_too_many_unpaid_bookings_are_refused(
    client: Client, gateway: FakeGateway
) -> None:
    client.post(BOOK, GUEST)
    client.post(BOOK, GUEST)
    html = client.post(BOOK, GUEST).content.decode()
    assert "You already have unpaid bookings waiting." in html
    assert len(gateway.requests) == 2


def test_a_gateway_failure_is_explained(client: Client, gateway: FakeGateway) -> None:
    gateway.fail_next_checkout = GatewayUnavailable("down")
    html = client.post(BOOK, GUEST).content.decode()
    assert "The payment service did not answer." in html


def test_without_online_payment_the_site_says_call(
    client: Client, world: World, monkeypatch: pytest.MonkeyPatch, settings: Any
) -> None:
    settings.RENTEN_COMPANY_PHONE = "+880 1711-000000"
    monkeypatch.setattr(views, "clock", lambda: world.clock)
    car = client.get(f"/en/cars/noah/?{TRIP}").content.decode()
    assert "Call to book" in car and "Book now" not in car
    html = client.get(BOOK).content.decode()
    assert "Online payment is not available." in html
    assert client.post(BOOK, GUEST).status_code == 200


def test_a_trip_in_the_past_goes_back_to_the_car(
    client: Client, gateway: FakeGateway
) -> None:
    response = client.get(
        "/en/cars/noah/book/?pickup=2026-11-30T10:00&return_at=2026-12-02T10:00"
    )
    assert response.status_code == 302
    assert response["Location"].startswith("/en/cars/noah/?")


def test_the_emailed_link_opens_the_booking(
    client: Client, gateway: FakeGateway, world: World
) -> None:
    held = world.bookings.hold(world.owner, world.request(at(3), at(5)))
    html = client.get(f"/en/booking/{booking_token(held.public_id)}/").content.decode()
    assert held.ref in html
    assert "Waiting for payment" in html
    assert "৳20,000" in html


def test_a_made_up_link_opens_nothing(client: Client, db: None) -> None:
    assert client.get("/en/booking/not-a-token/").status_code == 404
    forged = booking_token(uuid4()).replace(":", ";")
    assert client.get(f"/en/booking/{forged}/").status_code == 404
