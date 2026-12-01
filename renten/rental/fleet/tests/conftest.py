from datetime import datetime, timedelta, timezone

import pytest

from renten.rental.fleet.domain import Fuel, Transmission, VehicleKind
from renten.rental.fleet.models import Location, Vehicle, VehicleCategory
from renten.rental.fleet.services import FleetService
from renten.shared.clock import FixedClock
from renten.shared.permissions import FLEET_MANAGE
from renten.shared.testing import StaticActor, actor_with

DHAKA = timezone(timedelta(hours=6))
NOW = datetime(2026, 12, 1, 10, tzinfo=DHAKA)


def at(day: int, hour: int = 10) -> datetime:
    return datetime(2026, 12, day, hour, tzinfo=DHAKA)


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock(NOW)


@pytest.fixture
def fleet(clock: FixedClock) -> FleetService:
    return FleetService(clock)


@pytest.fixture
def manager() -> StaticActor:
    return actor_with(FLEET_MANAGE)


@pytest.fixture
def location(fleet: FleetService, manager: StaticActor) -> Location:
    return fleet.create_location(
        manager, name="Gulshan", slug="gulshan", address="Road 11, Gulshan 2"
    )


@pytest.fixture
def noah(fleet: FleetService, manager: StaticActor) -> VehicleCategory:
    return fleet.create_category(
        manager,
        name="Toyota Noah or similar",
        slug="noah",
        kind=VehicleKind.MICROBUS,
        seats=8,
        transmission=Transmission.AUTOMATIC,
        fuel=Fuel.OCTANE,
        bags=4,
    )


@pytest.fixture
def vehicle(
    fleet: FleetService,
    manager: StaticActor,
    noah: VehicleCategory,
    location: Location,
) -> Vehicle:
    return fleet.add_vehicle(
        manager,
        category_id=noah.public_id,
        home_location_id=location.public_id,
        registration_no="Dhaka Metro-Cha 51-1234",
        model_year=2019,
        colour="White",
        odometer_km=42_000,
    )
