"""Demo data fills an empty site once, and never twice."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from django.core.management import CommandError, call_command
from django.test import Client, override_settings

from renten.rental.demo.services import CARS, LOCATIONS, load_demo
from renten.rental.fleet.services import FleetService
from renten.shared.clock import FixedClock

CLOCK = FixedClock(datetime(2026, 12, 12, 6, 0, tzinfo=UTC))


@pytest.mark.django_db
def test_fills_an_empty_site_and_adds_nothing_the_second_time() -> None:
    first = load_demo(CLOCK)
    second = load_demo(CLOCK)

    assert (first.locations, first.categories) == (len(LOCATIONS), len(CARS))
    assert first.vehicles == sum(car[9] for car in CARS)
    assert (second.locations, second.categories, second.vehicles) == (0, 0, 0)
    assert len(FleetService(CLOCK).categories()) == len(CARS)


@pytest.mark.django_db
def test_the_home_page_shows_the_demo_cars_and_pickup_points(client: Client) -> None:
    load_demo(CLOCK)

    html = client.get("/bn/").content.decode()

    assert "Toyota Noah" in html and "শাহজালাল বিমানবন্দর" in html
    assert 'href="/bn/cars/noah/"' in html


@pytest.mark.django_db
@override_settings(DEBUG=False)
def test_the_command_refuses_a_production_site_unless_told() -> None:
    with pytest.raises(CommandError):
        call_command("load_demo")

    call_command("load_demo", "--allow-production")
    assert FleetService(CLOCK).categories()
