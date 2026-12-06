"""Online payment links on the counter and booking pages (FR-05, FR-06)."""

from datetime import timedelta

import pytest
from django.test import Client
from django.urls import reverse

from renten.rental.bookings.models import Booking
from renten.rental.bookings.tests.conftest import World, at
from renten.rental.manage import views
from renten.rental.manage.tests.conftest import make_user
from renten.rental.payments.adapters.fake import FakeGateway
from renten.rental.payments.domain import GatewayUnavailable
from renten.rental.payments.models import GatewayAccount, Payment
from renten.rental.payments.services import PaymentService
from renten.shared.actors import ActorRef

TRIP = "pickup=2026-12-03T10:00&return_at=2026-12-05T10:00&service=SELF_DRIVE"
EPS = {"merchant_id": "m-1234", "store_id": "s", "username": "u", "password": "p"}


@pytest.fixture
def gateway(world: World, monkeypatch: pytest.MonkeyPatch) -> FakeGateway:
    fake = FakeGateway()
    service = PaymentService(world.clock, world.bookings, gateway_for=lambda _: fake)
    service.configure_gateway(
        "eps", {**EPS, "hash_key": "k"}, live=False, by=ActorRef.system("test")
    )
    monkeypatch.setattr(views, "clock", lambda: world.clock)
    monkeypatch.setattr(views, "payment_service", lambda: service)
    return fake


@pytest.fixture
def desk(world: World) -> Client:
    client = Client()
    client.force_login(make_user("desk@example.com", "staff"))
    return client


def car_url(world: World) -> str:
    return reverse("manage:new_booking_car", args=[world.category.public_id])


def booking_url(booking: Booking) -> str:
    return reverse("manage:booking", args=[booking.public_id])


def test_counter_offers_online_payment_when_a_gateway_is_set_up(
    desk: Client, world: World, gateway: FakeGateway
) -> None:
    page = desk.get(f"{car_url(world)}?{TRIP}").content.decode()
    assert "Online payment link" in page

    GatewayAccount.objects.update(is_active=False)
    page = desk.get(f"{car_url(world)}?{TRIP}").content.decode()
    assert "Online payment link" not in page


def test_online_payment_holds_the_car_and_shows_the_link(
    desk: Client, world: World, gateway: FakeGateway
) -> None:
    response = desk.post(
        f"{car_url(world)}?{TRIP}",
        {"phone": "01811000999", "name": "Nusrat Jahan", "payment": "online"},
    )

    booking = Booking.objects.get()
    assert booking.status == "HELD"
    payment = Payment.objects.get()
    assert response["Location"] == booking_url(booking)
    page = desk.get(booking_url(booking)).content.decode()
    assert "Payment link ready" in page
    assert payment.redirect_url in page
    assert "Waiting for payment" in page
    (sent,) = gateway.requests.values()
    assert sent.return_urls.success.startswith("http://testserver/payments/")


def test_cash_still_confirms_at_once(
    desk: Client, world: World, gateway: FakeGateway
) -> None:
    desk.post(
        f"{car_url(world)}?{TRIP}",
        {"phone": "01811000999", "name": "Nusrat Jahan", "payment": "cash"},
    )

    assert Booking.objects.get().status == "CONFIRMED"
    assert not Payment.objects.exists()


def test_a_gateway_outage_keeps_the_hold_and_offers_a_retry(
    desk: Client, world: World, gateway: FakeGateway
) -> None:
    gateway.fail_next_checkout = GatewayUnavailable("down")
    desk.post(
        f"{car_url(world)}?{TRIP}",
        {"phone": "01811000999", "name": "Nusrat Jahan", "payment": "online"},
    )
    booking = Booking.objects.get()

    page = desk.get(booking_url(booking)).content.decode()
    assert booking.status == "HELD"
    assert "did not answer" in page
    assert "Create payment link" in page

    desk.post(reverse("manage:payment_link", args=[booking.public_id]))
    assert Payment.objects.filter(status="PENDING").count() == 1


def test_a_lapsed_hold_offers_no_link(
    desk: Client, world: World, gateway: FakeGateway
) -> None:
    booking = world.bookings.hold(world.owner, world.request(at(3), at(5)))
    world.clock.advance(timedelta(minutes=16))

    page = desk.get(booking_url(booking)).content.decode()
    assert "Create payment link" not in page
    desk.post(reverse("manage:payment_link", args=[booking.public_id]))
    assert not Payment.objects.exists()


def test_a_paid_booking_shows_how_it_was_paid(
    desk: Client, world: World, gateway: FakeGateway
) -> None:
    booking = world.bookings.hold(world.owner, world.request(at(3), at(5)))
    desk.post(reverse("manage:payment_link", args=[booking.public_id]))
    payment = Payment.objects.get()
    gateway.pay(payment.merchant_txn_id)
    views.payment_service().settle(payment.public_id)

    page = desk.get(booking_url(booking)).content.decode()
    assert "Paid online" in page
    assert "To collect at pickup" not in page
    assert "bKash" in page
    assert "Create payment link" not in page


def test_the_link_needs_a_post_and_payments_collect(
    world: World, gateway: FakeGateway
) -> None:
    booking = world.bookings.hold(world.owner, world.request(at(3), at(5)))
    url = reverse("manage:payment_link", args=[booking.public_id])
    editor = Client()
    editor.force_login(make_user("editor@example.com", "editor"))

    assert editor.post(url).status_code == 403
    assert not Payment.objects.exists()
    desk = Client()
    desk.force_login(make_user("desk@example.com", "staff"))
    assert desk.get(url).status_code == 405
