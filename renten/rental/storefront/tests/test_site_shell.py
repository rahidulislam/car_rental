"""The customer site's frame: header, menus, theme and page swaps."""

from __future__ import annotations

from pathlib import Path

import pytest
from django.test import Client


@pytest.mark.django_db
def test_every_page_has_a_menu_that_works_on_phones(client: Client) -> None:
    html = client.get("/bn/my-bookings/").content.decode()

    assert '<details class="group relative lg:hidden">' in html
    assert html.count('href="/bn/cars/"') >= 3  # desktop menu, phone menu, footer
    assert 'aria-current="page"' in html


@pytest.mark.django_db
def test_pages_swap_without_reloading_and_offer_dark_mode(client: Client) -> None:
    html = client.get("/en/my-bookings/").content.decode()

    assert 'hx-boost="true"' in html
    assert "vendor/htmx-2.0.11.min.js" in html
    assert "data-theme-toggle" in html


def test_checkout_form_is_not_boosted_because_it_leaves_for_the_gateway() -> None:
    template = Path(__file__).parents[1] / "templates/storefront/book.html"

    assert 'hx-boost="false"' in template.read_text()
