"""Public forms answer 429 once one visitor sends too many requests."""

from __future__ import annotations

import pytest
from django.test import Client

from renten.rental.storefront.limits import BOOKINGS_LINK


@pytest.mark.django_db
def test_my_bookings_link_requests_stop_after_the_limit(client: Client) -> None:
    for _ in range(BOOKINGS_LINK.count):
        assert (
            client.post("/en/my-bookings/", {"email": "a@example.com"}).status_code
            == 302
        )

    response = client.post("/en/my-bookings/", {"email": "a@example.com"})

    assert response.status_code == 429
    assert int(response["Retry-After"]) > 0
    assert "Please wait a moment" in response.content.decode()


@pytest.mark.django_db
def test_the_limit_is_per_visitor(client: Client) -> None:
    for _ in range(BOOKINGS_LINK.count + 1):
        client.post("/en/my-bookings/", {"email": "a@example.com"})

    other = client.post(
        "/en/my-bookings/", {"email": "a@example.com"}, REMOTE_ADDR="203.0.113.7"
    )

    assert other.status_code == 302


@pytest.mark.django_db
def test_reading_the_page_does_not_use_up_the_form_limit(client: Client) -> None:
    for _ in range(BOOKINGS_LINK.count + 2):
        assert client.get("/en/my-bookings/").status_code == 200

    assert (
        client.post("/en/my-bookings/", {"email": "a@example.com"}).status_code == 302
    )


@pytest.mark.django_db
def test_the_wait_page_is_in_bengali(client: Client) -> None:
    for _ in range(BOOKINGS_LINK.count + 1):
        client.post("/bn/my-bookings/", {"email": "a@example.com"})

    response = client.post("/bn/my-bookings/", {"email": "a@example.com"})

    assert response.status_code == 429
    assert "একটু অপেক্ষা করুন" in response.content.decode()
