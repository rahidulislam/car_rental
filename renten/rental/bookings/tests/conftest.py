from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import pytest

from renten.rental.bookings.services import BookingRequest, BookingService
from renten.rental.customers.models import Customer
from renten.rental.customers.services import CustomerService
from renten.rental.fleet.domain import Fuel, Transmission, VehicleKind
from renten.rental.fleet.models import Vehicle, VehicleCategory
from renten.rental.fleet.services import FleetService
from renten.rental.pricing.services import PricingService
from renten.shared.clock import FixedClock
from renten.shared.money import Money
from renten.shared.periods import DateRange
from renten.shared.permissions import DEFAULT_ROLE_PERMISSIONS
from renten.shared.testing import StaticActor

DHAKA = timezone(timedelta(hours=6))
NOW = datetime(2026, 12, 1, 9, tzinfo=DHAKA)
RULES = [{"hours_before": 48, "refund_pct": 100}, {"hours_before": 0, "refund_pct": 0}]


def at(day: int, hour: int = 10) -> datetime:
    return datetime(2026, 12, day, hour, tzinfo=DHAKA)


@dataclass
class World:
    clock: FixedClock
    owner: StaticActor
    bookings: BookingService
    fleet: FleetService
    customers: CustomerService
    category: VehicleCategory
    vehicles: list[Vehicle]
    customer: Customer

    def request(
        self, start: datetime, end: datetime, customer: Customer | None = None
    ) -> BookingRequest:
        return BookingRequest(
            (customer or self.customer).public_id,
            self.category.public_id,
            DateRange(start, end),
        )

    def add_customer(self, phone: str) -> Customer:
        return self.customers.register_customer(self.owner, name="C", phone=phone)


def build_world(
    vehicle_count: int = 2, rules: list[dict[str, int]] | None = None
) -> World:
    clock = FixedClock(NOW)
    owner = StaticActor(DEFAULT_ROLE_PERMISSIONS["owner"])
    fleet = FleetService(clock)
    location = fleet.create_location(owner, name="Gulshan", slug="gulshan", address="x")
    category = fleet.create_category(
        owner,
        name="Noah",
        slug="noah",
        kind=VehicleKind.MICROBUS,
        seats=8,
        transmission=Transmission.AUTOMATIC,
        fuel=Fuel.OCTANE,
    )
    vehicles = [
        fleet.add_vehicle(
            owner,
            category_id=category.public_id,
            home_location_id=location.public_id,
            registration_no=f"Dhaka Metro-Cha 51-{n:04d}",
            model_year=2020,
        )
        for n in range(1, vehicle_count + 1)
    ]
    pricing = PricingService(clock)
    policy = pricing.create_policy(
        owner, name="Std", deposit=Money(10_000_00), cancellation_rules=rules or RULES
    )
    pricing.create_rate_plan(
        owner,
        category_id=category.public_id,
        policy_id=policy.public_id,
        name="Std",
        daily=Money(5_000_00),
    )
    customers = CustomerService(clock)
    customer = customers.register_customer(owner, name="A", phone="01711000001")
    return World(
        clock,
        owner,
        BookingService(clock, pricing, fleet),
        fleet,
        customers,
        category,
        vehicles,
        customer,
    )


@pytest.fixture
def world(db: None) -> World:
    return build_world()
