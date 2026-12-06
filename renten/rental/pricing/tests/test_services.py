from collections.abc import Callable
from typing import Any
from uuid import uuid4

import pytest

from renten.rental.fleet.models import VehicleCategory
from renten.rental.pricing.domain.quote import LineKind, Quote
from renten.rental.pricing.domain.terms import (
    ExtraLine,
    ExtraUnit,
    InvalidPricingData,
    QuoteRequest,
    ServiceKind,
)
from renten.rental.pricing.models import Extra, PolicySet, RatePlan
from renten.rental.pricing.services import (
    AmbiguousRatePlan,
    NoRatePlan,
    PricingService,
)
from renten.rental.pricing.tests.conftest import RULES, at
from renten.shared.audit.models import AuditLog
from renten.shared.errors import NotFound
from renten.shared.money import Money
from renten.shared.periods import DateRange
from renten.shared.permissions import FLEET_MANAGE, PermissionDenied
from renten.shared.testing import StaticActor, actor_with

pytestmark = pytest.mark.django_db

EID = DateRange(at(3, 15), at(3, 25))


def request_for(
    category: VehicleCategory, start: Any, days: int = 3, **kwargs: Any
) -> QuoteRequest:
    from datetime import timedelta

    return QuoteRequest(
        category.public_id, DateRange(start, start + timedelta(days=days)), **kwargs
    )


def test_creating_a_plan_is_audited(make_plan: Any, manager: StaticActor) -> None:
    plan = make_plan(weekly=Money(30_000_00), km_per_day=200)

    entry = AuditLog.objects.order_by("-id").first()
    assert entry is not None
    assert (entry.action, entry.target_id) == (
        "pricing.rate_plan_created",
        str(plan.public_id),
    )
    assert entry.actor_id == manager.ref.id


def test_an_ambiguous_plan_is_refused_as_a_domain_error(make_plan: Any) -> None:
    make_plan(valid_period=EID, priority=5)

    with pytest.raises(AmbiguousRatePlan):
        make_plan(valid_period=DateRange(at(3, 20), at(3, 30)), priority=5)
    assert RatePlan.objects.count() == 1


def test_unknown_category_or_policy_is_not_found(make_plan: Any) -> None:
    with pytest.raises(NotFound):
        make_plan(category_id=uuid4())
    with pytest.raises(NotFound):
        make_plan(policy_id=uuid4())


def test_invalid_rates_and_rules_are_refused(
    make_plan: Any, pricing: PricingService, manager: StaticActor
) -> None:
    with pytest.raises(InvalidPricingData):
        make_plan(daily=Money(0))
    with pytest.raises(InvalidPricingData):
        pricing.create_policy(
            manager,
            name="Bad",
            deposit=Money(0),
            cancellation_rules=[{"hours_before": 0, "refund_pct": 150}],
        )
    assert not RatePlan.objects.exists()
    assert PolicySet.objects.count() == 1


# --- choosing the plan -----------------------------------------------------------


def test_season_plan_prices_rentals_that_start_in_the_season(
    make_plan: Any, pricing: PricingService, category: VehicleCategory
) -> None:
    base = make_plan()
    eid = make_plan(name="Eid", daily=Money(7_000_00), valid_period=EID, priority=1)

    assert pricing.quote(request_for(category, at(3, 16))).rate_plan_id == eid.public_id
    assert pricing.quote(request_for(category, at(3, 1))).rate_plan_id == base.public_id
    # Starts the minute the season ends: the base plan applies.
    assert (
        pricing.quote(request_for(category, at(3, 25))).rate_plan_id == base.public_id
    )


def test_a_rental_crossing_the_season_end_uses_the_plan_at_pickup(
    make_plan: Any, pricing: PricingService, category: VehicleCategory
) -> None:
    make_plan()
    eid = make_plan(name="Eid", daily=Money(7_000_00), valid_period=EID, priority=1)

    quote = pricing.quote(request_for(category, at(3, 23), days=5))

    assert quote.rate_plan_id == eid.public_id
    assert quote.revenue == Money(35_000_00)


def test_at_equal_priority_a_dated_plan_beats_an_undated_one(
    make_plan: Any, pricing: PricingService, category: VehicleCategory
) -> None:
    make_plan()
    season = make_plan(name="Winter", valid_period=EID)

    assert pricing.quote(request_for(category, at(3, 16))).rate_plan_id == (
        season.public_id
    )


def test_higher_priority_wins(
    make_plan: Any, pricing: PricingService, category: VehicleCategory
) -> None:
    make_plan(name="Low", valid_period=EID)
    high = make_plan(name="High", priority=3)

    assert pricing.quote(request_for(category, at(3, 16))).rate_plan_id == (
        high.public_id
    )


def test_no_plan_means_no_quote(
    pricing: PricingService, category: VehicleCategory, make_plan: Any
) -> None:
    make_plan(valid_period=EID)

    with pytest.raises(NoRatePlan):
        pricing.quote(request_for(category, at(4, 1)))


def test_daily_rates_use_the_plan_that_would_price_a_pickup_then(
    make_plan: Any, pricing: PricingService, category: VehicleCategory
) -> None:
    make_plan()
    make_plan(name="Eid", daily=Money(7_000_00), valid_period=EID, priority=1)

    assert pricing.daily_rates(at(3, 1)) == {category.public_id: Money(5_000_00)}
    assert pricing.daily_rates(at(3, 16)) == {category.public_id: Money(7_000_00)}


def test_daily_rates_leave_out_categories_without_a_plan(
    pricing: PricingService, category: VehicleCategory, make_plan: Any
) -> None:
    make_plan(valid_period=EID)

    assert pricing.daily_rates(at(4, 1)) == {}


# --- the quote -------------------------------------------------------------------


def test_quote_combines_plan_extras_driver_and_policy(
    make_plan: Any,
    pricing: PricingService,
    manager: StaticActor,
    category: VehicleCategory,
) -> None:
    make_plan(chauffeur_daily=Money(1_200_00), km_per_day=200, extra_km=Money(25_00))
    seat = pricing.create_extra(
        manager,
        name="Child seat",
        slug="child-seat",
        price=Money(300_00),
        unit=ExtraUnit.PER_DAY,
        max_qty=2,
    )

    quote = pricing.quote(
        request_for(
            category,
            at(2, 1),
            service=ServiceKind.CHAUFFEUR,
            extras=(ExtraLine(seat.public_id, 2),),
        )
    )

    assert quote.revenue == Money(15_000_00 + 3_600_00 + 1_800_00)
    assert quote.deposit == Money(10_000_00)
    assert quote.terms.km_allowance == 600
    assert quote.terms.extra_km == Money(25_00)
    assert quote.terms.late_fee_per_hour == Money(500_00)
    assert [r.hours_before for r in quote.terms.cancellation_rules] == [48, 24, 0]
    assert {line.kind for line in quote.lines} == set(LineKind)


def test_a_stored_snapshot_ignores_later_plan_changes(
    make_plan: Any, pricing: PricingService, category: VehicleCategory
) -> None:
    plan = make_plan()
    snapshot = pricing.quote(request_for(category, at(2, 1))).to_snapshot()

    RatePlan.objects.filter(pk=plan.pk).update(daily_paisa=9_999_00)

    assert Quote.from_snapshot(snapshot).revenue == Money(15_000_00)
    assert pricing.quote(request_for(category, at(2, 1))).revenue == Money(29_997_00)


# --- authorization ---------------------------------------------------------------


def _writes(
    category: VehicleCategory, policy: PolicySet
) -> dict[str, Callable[[PricingService, StaticActor], object]]:
    return {
        "create_policy": lambda p, a: p.create_policy(
            a, name="P", deposit=Money(0), cancellation_rules=RULES
        ),
        "create_rate_plan": lambda p, a: p.create_rate_plan(
            a,
            category_id=category.public_id,
            policy_id=policy.public_id,
            name="R",
            daily=Money(100),
        ),
        "create_extra": lambda p, a: p.create_extra(
            a, name="E", slug="e", price=Money(100), unit=ExtraUnit.ONCE
        ),
    }


@pytest.mark.parametrize("write", ["create_policy", "create_rate_plan", "create_extra"])
def test_every_write_needs_pricing_manage_and_leaves_no_trace(
    pricing: PricingService,
    category: VehicleCategory,
    policy: PolicySet,
    write: str,
) -> None:
    fleet_only = actor_with(FLEET_MANAGE)
    counts = (
        PolicySet.objects.count(),
        RatePlan.objects.count(),
        Extra.objects.count(),
        AuditLog.objects.count(),
    )

    with pytest.raises(PermissionDenied):
        _writes(category, policy)[write](pricing, fleet_only)

    assert counts == (
        PolicySet.objects.count(),
        RatePlan.objects.count(),
        Extra.objects.count(),
        AuditLog.objects.count(),
    )
