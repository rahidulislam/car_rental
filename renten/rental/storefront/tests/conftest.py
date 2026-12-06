import pytest

from renten.rental.bookings.tests.conftest import World, build_world


@pytest.fixture
def world(db: None) -> World:
    return build_world(vehicle_count=3)
