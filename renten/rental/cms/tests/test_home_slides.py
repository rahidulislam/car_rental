"""The home slideshow, its trip search, and the starting AI photos."""

import pytest
from django.test import Client

from renten.rental.bookings.tests.conftest import World, build_world
from renten.rental.cms.models import HomePage
from renten.rental.cms.setup import set_up_site
from renten.rental.storefront.templatetags.storefront_tags import (
    car_photo,
    hero_scene,
    service_photo,
)


@pytest.fixture
def site(db: None) -> HomePage:
    return set_up_site()


def test_the_slideshow_starts_on_the_first_slide_without_javascript(
    client: Client, site: HomePage
) -> None:
    html = client.get("/en/").content.decode()

    assert html.count("data-slide ") == 4
    assert html.count("data-active") == 1
    assert html.count("<h1") == 1  # one page heading; the other slides use h2
    assert html.count('aria-hidden="true" inert') == 3
    for scene in ("hero-city", "hero-tea", "hero-airport", "hero-wedding"):
        assert f"/static/img/home/{scene}.webp" in html


def test_slide_buttons_open_the_trip_search(client: Client, site: HomePage) -> None:
    html = client.get("/bn/").content.decode()

    assert html.count('href="#search" data-open-search') == 4
    assert 'id="search"' in html
    assert "data-pause" in html  # moving content can be stopped (WCAG 2.2.2)


def test_the_search_card_counts_live_car_types(client: Client, site: HomePage) -> None:
    build_world()
    html = client.get("/en/").content.decode()

    assert 'data-count-to="1"' in html


def test_fleet_cards_show_the_car_photo_and_type_filters(
    client: Client, site: HomePage
) -> None:
    world: World = build_world()
    html = client.get("/en/").content.decode()

    assert f'data-kind="{world.category.kind}"' in html
    assert "data-filter-list" in html


def test_photo_helpers_fall_back_to_nothing_for_unknown_names() -> None:
    assert car_photo("axio") == "/static/img/cars/axio.webp"
    assert car_photo("no-such-car") == ""
    assert service_photo("plane") == "/static/img/services/airport.webp"
    assert service_photo("tag") == ""
    assert hero_scene("unknown") == "/static/img/home/hero-city.webp"


def test_every_slide_link_has_a_target_on_the_page(
    client: Client, site: HomePage
) -> None:
    import re

    html = client.get("/en/").content.decode()

    for target in set(re.findall(r'href="#([a-z-]+)"', html)):
        assert f'id="{target}"' in html, target


def test_the_faq_anchor_is_only_on_the_home_page(
    client: Client, site: HomePage
) -> None:
    assert client.get("/en/").content.decode().count('id="faq"') == 1
    assert 'id="faq"' not in client.get("/en/faq/").content.decode()
