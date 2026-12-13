"""Wagtail pages share the per-IP page limit with the booking pages."""

import pytest
from django.test import Client

from renten.rental.cms import wagtail_hooks
from renten.rental.cms.models import HomePage
from renten.rental.cms.setup import set_up_site
from renten.shared.ratelimit import Limit


@pytest.fixture
def site(db: None) -> HomePage:
    return set_up_site()


def test_cms_pages_answer_429_over_the_page_limit(
    client: Client, site: HomePage, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(wagtail_hooks, "PAGES", Limit("pages", count=2, seconds=60))

    assert client.get("/en/").status_code == 200
    assert client.get("/en/").status_code == 200
    response = client.get("/en/")

    assert response.status_code == 429
    assert int(response["Retry-After"]) > 0
    assert client.get("/en/", REMOTE_ADDR="203.0.113.7").status_code == 200
