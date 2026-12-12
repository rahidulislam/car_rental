"""My bookings without an account: a link emailed to the address on file."""

from datetime import timedelta
from typing import Any

import pytest
from django.core import mail

from renten.rental.bookings.tests.conftest import World
from renten.rental.customers.services import CustomerService
from renten.rental.notifications import handlers
from renten.rental.notifications.services import LINK_EVERY
from renten.shared.outbox.services import relay_pending


@pytest.fixture
def customer(world: World, monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setattr(handlers, "clock", lambda: world.clock)
    return world.customers.register_customer(
        world.owner,
        name="Nusrat",
        phone="01811000999",
        email="Nusrat@Example.com",
        preferred_language="en",
    )


def ask(world: World, email: str) -> None:
    CustomerService(world.clock).request_bookings_link(email)
    relay_pending(clock=world.clock)


def test_a_known_email_gets_a_link(customer: Any, world: World, settings: Any) -> None:
    settings.RENTEN_SITE_URL = "https://noah.example.com"
    ask(world, " nusrat@example.com ")
    [email] = mail.outbox
    assert email.to == ["Nusrat@Example.com"]  # the address on file
    assert "https://noah.example.com/en/my-bookings/" in email.body
    assert "7 days" in email.body


def test_an_unknown_email_gets_nothing(customer: Any, world: World) -> None:
    ask(world, "someone@example.com")
    assert mail.outbox == []


def test_links_are_not_sent_more_than_once_in_a_few_minutes(
    customer: Any, world: World
) -> None:
    ask(world, "nusrat@example.com")
    ask(world, "nusrat@example.com")
    assert len(mail.outbox) == 1
    world.clock.advance(LINK_EVERY + timedelta(seconds=1))
    ask(world, "nusrat@example.com")
    assert len(mail.outbox) == 2
