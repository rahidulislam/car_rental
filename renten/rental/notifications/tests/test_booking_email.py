"""The booking confirmation email (FR-12), sent from the outbox."""

from typing import Any
from uuid import uuid4

import pytest
from django.core import mail
from django.core.mail import EmailMultiAlternatives

from renten.rental.bookings.tests.conftest import World, at
from renten.rental.notifications.models import SentEmail
from renten.rental.notifications.services import NotificationService
from renten.shared.actors import ActorRef
from renten.shared.outbox.services import relay_pending

PAYMENTS = ActorRef.system("payments")


@pytest.fixture
def confirmed(world: World) -> Any:
    customer = world.customers.register_customer(
        world.owner,
        name="Nusrat Jahan",
        phone="01811000999",
        email="nusrat@example.com",
        preferred_language="bn",
    )
    held = world.bookings.hold(world.owner, world.request(at(3), at(5), customer))
    world.bookings.confirm_paid(held.public_id, by=PAYMENTS)
    return held


def test_the_relay_emails_the_customer_once_confirmed(
    confirmed: Any, settings: Any, world: World
) -> None:
    settings.RENTEN_SITE_URL = "https://noah.example.com"
    result = relay_pending(clock=world.clock)
    assert result.failed == 0

    [email] = mail.outbox
    assert email.to == ["nusrat@example.com"]
    assert confirmed.ref in email.subject
    assert "নিশ্চিত" in email.subject  # Bengali, the customer's language
    assert "https://noah.example.com/bn/booking/" in email.body
    assert "৩ ডিসে" in email.body or "3 ডিসে" in email.body  # Dhaka time, Bengali month
    assert isinstance(email, EmailMultiAlternatives)
    html = str(email.alternatives[0][0])
    assert "Noah" in html and "আপনার বুকিং দেখুন" in html


def test_a_repeated_event_sends_nothing_more(confirmed: Any, world: World) -> None:
    service = NotificationService(world.clock)
    event_id = uuid4()
    assert service.booking_confirmed(event_id, confirmed.public_id)
    assert not service.booking_confirmed(event_id, confirmed.public_id)
    assert len(mail.outbox) == 1
    assert SentEmail.objects.count() == 1


def test_a_customer_without_email_gets_none(world: World) -> None:
    held = world.bookings.hold(world.owner, world.request(at(3), at(5)))
    world.bookings.confirm_paid(held.public_id, by=PAYMENTS)
    relay_pending(clock=world.clock)
    assert mail.outbox == []


def test_a_failed_send_is_retried_later(
    confirmed: Any, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*args: Any, **kwargs: Any) -> int:
        raise OSError("smtp down")

    monkeypatch.setattr("django.core.mail.EmailMultiAlternatives.send", broken)
    result = relay_pending(clock=world.clock)
    assert result.retrying >= 1
    assert SentEmail.objects.count() == 0
