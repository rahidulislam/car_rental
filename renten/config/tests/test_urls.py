"""Root URLs after the legacy 2020 apps were retired (ADR-014)."""

import pytest
from django.test import Client
from django.urls import reverse

pytestmark = pytest.mark.django_db


def test_site_root_opens_the_customer_site(client: Client) -> None:
    response = client.get("/")

    assert response.status_code == 302
    assert response["Location"] == "/bn/cars/"


def test_the_staff_dashboard_keeps_its_unprefixed_url() -> None:
    assert reverse("manage:dashboard") == "/manage/"


@pytest.mark.parametrize(
    "path", ["/car/", "/reservation/", "/accounts/login/", "/accounts/signup/"]
)
def test_legacy_public_pages_are_gone(client: Client, path: str) -> None:
    assert client.get(path).status_code == 404
