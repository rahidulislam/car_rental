from __future__ import annotations

from collections.abc import Mapping, Sequence
from uuid import UUID

from renten.rental.pricing.domain.quote import Quote, QuoteTerms
from renten.rental.pricing.domain.rules import (
    DEFAULT_RULES,
    PricingContext,
    PricingRule,
    rental_days,
)
from renten.rental.pricing.domain.terms import (
    ExtraOffer,
    Policy,
    QuoteRequest,
    RateCard,
)


class PricingEngine:
    """Runs the rules in order over plain data; loads nothing itself."""

    def __init__(self, rules: Sequence[PricingRule] = DEFAULT_RULES) -> None:
        self.rules = tuple(rules)

    def quote(
        self,
        request: QuoteRequest,
        rate: RateCard,
        extras: Mapping[UUID, ExtraOffer],
        policy: Policy,
    ) -> Quote:
        days = rental_days(request.period)
        ctx = PricingContext(request, rate, extras, policy, days)
        lines = tuple(line for rule in self.rules for line in rule.lines(ctx))
        return Quote(
            rate_plan_id=rate.plan_id,
            category_id=request.category_id,
            period=request.period,
            service=request.service,
            rental_days=days,
            lines=lines,
            terms=QuoteTerms(
                km_per_day=rate.km_per_day,
                km_allowance=(
                    None if rate.km_per_day is None else rate.km_per_day * days
                ),
                extra_km=rate.extra_km,
                late_fee_per_hour=policy.late_fee_per_hour,
                cancellation_rules=policy.cancellation_rules,
                fuel_policy=policy.fuel_policy,
            ),
        )
