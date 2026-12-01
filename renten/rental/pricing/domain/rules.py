"""Pricing rules (Strategy): each turns the pricing context into quote lines.

A new rule (an Eid surcharge, weekend rates, coupons) is a new class added to
the engine's rule list, not an edit to an existing rule.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import timedelta
from typing import Protocol
from uuid import UUID

from renten.rental.pricing.domain.quote import LineKind, QuoteLine
from renten.rental.pricing.domain.terms import (
    ExtraOffer,
    ExtraUnit,
    InvalidPricingData,
    Policy,
    QuoteRequest,
    RateCard,
    ServiceKind,
)
from renten.shared.money import Money
from renten.shared.periods import DateRange

DAY = timedelta(days=1)
DAYS_PER_WEEK = 7
DAYS_PER_MONTH = 30  # pricing month; not a calendar month
MAX_RENTAL_DAYS = 365


def rental_days(period: DateRange) -> int:
    """Started 24-hour days, at least one: 25 hours is 2 days."""
    days = max(1, math.ceil(period.duration / DAY))
    if days > MAX_RENTAL_DAYS:
        raise InvalidPricingData(f"rentals are limited to {MAX_RENTAL_DAYS} days")
    return days


@dataclass(frozen=True, slots=True)
class PricingContext:
    request: QuoteRequest
    rate: RateCard
    extras: Mapping[UUID, ExtraOffer]
    policy: Policy
    days: int


class PricingRule(Protocol):
    def lines(self, ctx: PricingContext) -> Iterable[QuoteLine]: ...


def cheapest_cover(days: int, rate: RateCard) -> list[tuple[str, Money, int]]:
    """The cheapest mix of month, week and day rates covering at least
    ``days`` days. Covering more is allowed: 6 days may cost one week.
    Ties go to fewer, longer units."""
    units = [("day", 1, rate.daily)]
    if rate.weekly is not None:
        units.append(("week", DAYS_PER_WEEK, rate.weekly))
    if rate.monthly is not None:
        units.append(("month", DAYS_PER_MONTH, rate.monthly))

    # best[n] = (cost in paisa, number of units, counts per unit) covering n days
    best: list[tuple[int, int, tuple[int, ...]]] = [(0, 0, (0,) * len(units))]
    for n in range(1, days + 1):
        candidates = []
        for index, (_, length, price) in enumerate(units):
            cost, count, mix = best[max(0, n - length)]
            new_mix = tuple(c + (i == index) for i, c in enumerate(mix))
            candidates.append((cost + price.paisa, count + 1, new_mix))
        best.append(min(candidates))
    _, _, mix = best[days]
    return [
        (label, price, count)
        for (label, _, price), count in reversed(list(zip(units, mix, strict=True)))
        if count
    ]


class BaseRentalRule:
    def lines(self, ctx: PricingContext) -> Iterable[QuoteLine]:
        for label, price, count in cheapest_cover(ctx.days, ctx.rate):
            yield QuoteLine(LineKind.RENTAL, label, price, count)


class ChauffeurNotOffered(InvalidPricingData):
    pass


class ChauffeurRule:
    def lines(self, ctx: PricingContext) -> Iterable[QuoteLine]:
        if ctx.request.service is not ServiceKind.CHAUFFEUR:
            return
        if ctx.rate.chauffeur_daily is None:
            raise ChauffeurNotOffered("this category has no driver rate")
        yield QuoteLine(
            LineKind.CHAUFFEUR, "driver", ctx.rate.chauffeur_daily, ctx.days
        )


class InvalidExtra(InvalidPricingData):
    pass


class ExtrasRule:
    def lines(self, ctx: PricingContext) -> Iterable[QuoteLine]:
        seen: set[UUID] = set()
        for line in ctx.request.extras:
            if line.extra_id in seen:
                raise InvalidExtra(f"extra {line.extra_id} is listed twice")
            seen.add(line.extra_id)
            offer = ctx.extras.get(line.extra_id)
            if offer is None:
                raise InvalidExtra(f"extra {line.extra_id} is not offered")
            if not 1 <= line.quantity <= offer.max_qty:
                raise InvalidExtra(
                    f"{offer.name}: quantity must be 1 to {offer.max_qty}"
                )
            yield QuoteLine(
                LineKind.EXTRA,
                offer.name,
                offer.price,
                line.quantity,
                charged_days=ctx.days if offer.unit is ExtraUnit.PER_DAY else 1,
                ref=str(offer.extra_id),
                extra_unit=offer.unit,
            )


class DepositRule:
    def lines(self, ctx: PricingContext) -> Iterable[QuoteLine]:
        if not ctx.policy.deposit.is_zero:
            yield QuoteLine(LineKind.DEPOSIT, "deposit", ctx.policy.deposit, 1)


DEFAULT_RULES: tuple[PricingRule, ...] = (
    BaseRentalRule(),
    ChauffeurRule(),
    ExtrasRule(),
    DepositRule(),
)
