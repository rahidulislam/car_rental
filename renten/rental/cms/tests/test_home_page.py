"""The Wagtail home page: one per language, blocks with live fleet data."""

from typing import Any

import pytest
from django.test import Client
from wagtail.models import Page, Site

from renten.rental.bookings.tests.conftest import World, build_world
from renten.rental.cms.models import ContentPage, HomePage
from renten.rental.cms.setup import set_up_site


@pytest.fixture
def site(db: None) -> HomePage:
    return set_up_site()


def test_set_up_creates_a_home_page_per_language_and_is_safe_to_rerun(
    site: HomePage,
) -> None:
    set_up_site()

    homes = HomePage.objects.order_by("locale__language_code")
    assert [h.locale.language_code for h in homes] == ["bn", "en"]
    assert homes[0].translation_key == homes[1].translation_key
    assert Site.objects.get(is_default_site=True).root_page.specific == site
    assert not Page.objects.filter(depth=2, content_type__model="page").exists()


def test_the_site_root_opens_the_home_page(client: Client, site: HomePage) -> None:
    response = client.get("/")
    assert response["Location"] == "/bn/"


def test_home_is_served_in_each_language(client: Client, site: HomePage) -> None:
    bengali = client.get("/bn/").content.decode()
    english = client.get("/en/").content.decode()

    assert "তারিখ দিন, খালি গাড়ি দেখুন" in bengali
    assert "Pick your dates, see free cars" in english
    assert 'action="/bn/cars/"' in bengali  # the trip search goes to the car list


def test_the_fleet_block_shows_each_category_with_its_daily_rate(
    client: Client, site: HomePage
) -> None:
    world: World = build_world()
    page = client.get("/en/").content.decode()

    assert world.category.name in page
    assert "৳5,000" in page


def test_the_call_block_falls_back_to_search_without_a_phone(
    client: Client, site: HomePage, settings: Any
) -> None:
    settings.RENTEN_COMPANY_PHONE = ""
    assert "tel:" not in client.get("/en/").content.decode()

    settings.RENTEN_COMPANY_PHONE = "01711-000000"
    assert 'href="tel:01711000000"' in client.get("/en/").content.decode()


def test_editing_needs_a_sign_in(client: Client, site: HomePage) -> None:
    response = client.get("/cms/")
    assert response.status_code == 302
    assert response["Location"].startswith("/cms/login/")


def test_unknown_paths_are_404_not_redirected(client: Client, site: HomePage) -> None:
    assert client.get("/en/no-such-page/").status_code == 404
    assert client.get("/no-such-page/").status_code == 404


def test_the_starting_home_page_has_every_section(
    client: Client, site: HomePage
) -> None:
    html = client.get("/en/").content.decode()

    for text in (
        "Travel the way you want",
        "Why book with us",
        "Common questions",
        "When is your next trip?",
    ):
        assert text in html


def test_refresh_puts_the_starting_sections_back(site: HomePage) -> None:
    site.body = []
    site.save_revision().publish()

    set_up_site(refresh=True)

    site.refresh_from_db()
    assert [block.block_type for block in site.body][0] == "hero_slides"
    assert len(site.body) == 10


def test_set_up_adds_the_information_pages_in_both_languages(
    client: Client, site: HomePage
) -> None:
    for path, text in (
        ("/bn/about/", "আমাদের কথা"),
        ("/en/privacy/", "Privacy policy"),
        ("/en/refund-policy/", "Refund and cancellation policy"),
        ("/bn/terms/", "শর্তাবলি"),
        ("/en/faq/", "Booking and payment"),
        ("/en/contact/", "Where to find us"),
    ):
        response = client.get(path)
        assert response.status_code == 200, path
        assert text in response.content.decode()


def test_header_and_footer_link_the_information_pages(
    client: Client, site: HomePage
) -> None:
    html = client.get("/en/cars/").content.decode()

    assert 'href="/en/about/"' in html and 'href="/en/contact/"' in html
    assert 'href="/en/privacy/"' in html and 'href="/en/terms/"' in html
    assert "Policies" in html


def test_the_language_switch_keeps_the_page(client: Client, site: HomePage) -> None:
    html = client.get("/en/privacy/").content.decode()

    assert 'href="/bn/privacy/"' in html


def test_rerunning_set_up_does_not_duplicate_pages(site: HomePage) -> None:
    set_up_site()

    assert ContentPage.objects.count() == 12
