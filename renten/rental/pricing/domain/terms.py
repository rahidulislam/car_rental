"""The inputs a quote is computed from: rate card, extras and policy."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID

from renten.shared.errors import DomainError
from renten.shared.money import Money
from renten.shared.periods import DateRange


class InvalidPricingData(DomainError):
    pass


class ServiceKind(StrEnum):
    SELF_DRIVE = "SELF_DRIVE"
    CHAUFFEUR = "CHAUFFEUR"


class ExtraUnit(StrEnum):
    PER_DAY = "PER_DAY"
    ONCE = "ONCE"


@dataclass(frozen=True, slots=True)
class RateCard:
    """One rate plan's prices. Optional rates are not offered when ``None``."""

    plan_id: UUID
    daily: Money
    weekly: Money | None = None
    monthly: Money | None = None
    chauffeur_daily: Money | None = None
    km_per_day: int | None = None  # None: unlimited
    extra_km: Money = Money(0)

    def __post_init__(self) -> None:
        for name in ("daily", "weekly", "monthly", "chauffeur_daily"):
            rate = getattr(self, name)
            if rate is not None and rate.paisa <= 0:
                raise InvalidPricingData(f"{name} rate must be positive")
        if self.km_per_day is not None and self.km_per_day <= 0:
            raise InvalidPricingData("km_per_day must be positive or unlimited")
        if self.extra_km.is_negative:
            raise InvalidPricingData("extra_km cannot be negative")


@dataclass(frozen=True, slots=True)
class ExtraOffer:
    extra_id: UUID
    name: str
    price: Money
    unit: ExtraUnit
    max_qty: int


@dataclass(frozen=True, slots=True)
class CancellationRule:
    """Cancel at least ``hours_before`` pickup: ``refund_pct`` of the rental."""

    hours_before: int
    refund_pct: int


def parse_cancellation_rules(raw: object) -> tuple[CancellationRule, ...]:
    """Validate tenant-entered rules such as
    ``[{"hours_before": 48, "refund_pct": 100}, ...]``; newest-first order."""
    if not isinstance(raw, list) or not raw:
        raise InvalidPricingData("cancellation rules must be a non-empty list")
    rules: list[CancellationRule] = []
    for item in raw:
        if not isinstance(item, dict) or set(item) != {"hours_before", "refund_pct"}:
            raise InvalidPricingData(
                "each rule needs exactly hours_before and refund_pct"
            )
        hours, pct = item["hours_before"], item["refund_pct"]
        if type(hours) is not int or type(pct) is not int:
            raise InvalidPricingData("hours_before and refund_pct must be integers")
        if hours < 0 or not 0 <= pct <= 100:
            raise InvalidPricingData("hours_before >= 0 and 0 <= refund_pct <= 100")
        rules.append(CancellationRule(hours, pct))
    if len({rule.hours_before for rule in rules}) != len(rules):
        raise InvalidPricingData("hours_before values must be distinct")
    return tuple(sorted(rules, key=lambda rule: rule.hours_before, reverse=True))


@dataclass(frozen=True, slots=True)
class Policy:
    deposit: Money
    late_fee_per_hour: Money
    cancellation_rules: tuple[CancellationRule, ...]
    fuel_policy: str = ""

    def __post_init__(self) -> None:
        if self.deposit.is_negative or self.late_fee_per_hour.is_negative:
            raise InvalidPricingData("deposit and late fee cannot be negative")


@dataclass(frozen=True, slots=True)
class ExtraLine:
    extra_id: UUID
    quantity: int


@dataclass(frozen=True, slots=True)
class QuoteRequest:
    category_id: UUID
    period: DateRange
    service: ServiceKind = ServiceKind.SELF_DRIVE
    extras: tuple[ExtraLine, ...] = ()
