"""Database constraints, written through the ORM so no service check hides them."""

from datetime import datetime
from typing import Any

import pytest
from django.db import IntegrityError, transaction
from psycopg.types.range import Range

from renten.rental.fleet.models import VehicleCategory
from renten.rental.pricing.models import PolicySet, RatePlan
from renten.rental.pricing.tests.conftest import at

pytestmark = pytest.mark.django_db


@pytest.fixture
def plan(category: VehicleCategory, policy: PolicySet) -> Any:
    def make(
        valid: Range[datetime] | None = None, priority: int = 0, daily: int = 100
    ) -> RatePlan:
        return RatePlan.objects.create(
            category=category,
            policy=policy,
            name="p",
            daily_paisa=daily,
            valid_period=valid,
            priority=priority,
        )

    return make


EID = Range(at(3, 15), at(3, 25), "[)")


def test_overlapping_dated_plans_with_equal_priority_are_refused(plan: Any) -> None:
    plan(EID, priority=5)

    with pytest.raises(IntegrityError), transaction.atomic():
        plan(Range(at(3, 20), at(3, 30), "[)"), priority=5)


def test_two_undated_plans_with_equal_priority_are_refused(plan: Any) -> None:
    plan()

    with pytest.raises(IntegrityError), transaction.atomic():
        plan()


def test_unambiguous_combinations_are_allowed(plan: Any) -> None:
    plan()  # always, priority 0
    plan(priority=1)  # always, priority 1
    plan(EID, priority=0)  # dated beats undated at equal priority
    plan(EID, priority=5)
    plan(Range(at(3, 25), at(4, 1), "[)"), priority=5)  # back to back

    assert RatePlan.objects.count() == 5


@pytest.mark.parametrize(
    "valid", [Range(at(3, 15), at(3, 25), "[]"), Range(at(3, 15), None, "[)")]
)
def test_valid_period_must_be_bounded_and_half_open(
    plan: Any, valid: Range[datetime]
) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        plan(valid)


def test_daily_rate_must_be_positive(plan: Any) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        plan(daily=0)
