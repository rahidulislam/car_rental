from datetime import datetime, timedelta, timezone
from typing import Any

import pytest

from renten.rental.fleet.domain import Fuel, Transmission, VehicleKind
from renten.rental.fleet.models import VehicleCategory
from renten.rental.fleet.services import FleetService
from renten.rental.pricing.models import PolicySet, RatePlan
from renten.rental.pricing.services import PricingService
from renten.shared.clock import FixedClock
from renten.shared.money import Money
from renten.shared.permissions import FLEET_MANAGE, PRICING_MANAGE
from renten.shared.testing import StaticActor, actor_with

DHAKA = timezone(timedelta(hours=6))
NOW = datetime(2026, 12, 1, 10, tzinfo=DHAKA)
RULES = [
    {"hours_before": 48, "refund_pct": 100},
    {"hours_before": 24, "refund_pct": 50},
    {"hours_before": 0, "refund_pct": 0},
]


def at(month: int, day: int, hour: int = 10) -> datetime:
    year = 2027 if month < 12 else 2026
    return datetime(year, month, day, hour, tzinfo=DHAKA)


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock(NOW)


@pytest.fixture
def pricing(clock: FixedClock) -> PricingService:
    return PricingService(clock)


@pytest.fixture
def manager() -> StaticActor:
    return actor_with(PRICING_MANAGE, FLEET_MANAGE)


@pytest.fixture
def category(clock: FixedClock, manager: StaticActor) -> VehicleCategory:
    return FleetService(clock).create_category(
        manager,
        name="Toyota Noah or similar",
        slug="noah",
        kind=VehicleKind.MICROBUS,
        seats=8,
        transmission=Transmission.AUTOMATIC,
        fuel=Fuel.OCTANE,
    )


@pytest.fixture
def policy(pricing: PricingService, manager: StaticActor) -> PolicySet:
    return pricing.create_policy(
        manager,
        name="Standard",
        deposit=Money(10_000_00),
        cancellation_rules=RULES,
        late_fee_per_hour=Money(500_00),
        fuel_policy="Return at the same level",
    )


@pytest.fixture
def make_plan(
    pricing: PricingService,
    manager: StaticActor,
    category: VehicleCategory,
    policy: PolicySet,
) -> Any:
    def make(**overrides: Any) -> RatePlan:
        fields: dict[str, Any] = {
            "category_id": category.public_id,
            "policy_id": policy.public_id,
            "name": "Standard",
            "daily": Money(5_000_00),
        }
        return pricing.create_rate_plan(manager, **(fields | overrides))

    return make
