"""The immutable result of pricing, stored on a booking as ``price_snapshot``.

The snapshot is a permanent contract: bookings keep it for good. Adding an
optional key keeps ``SNAPSHOT_SCHEMA``; anything else needs a new schema
number and a reader for the old one. No tax is computed yet (VAT is an open
question); tax lines will be an additional key.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

from renten.rental.pricing.domain.terms import (
    CancellationRule,
    ExtraUnit,
    ServiceKind,
)
from renten.shared.money import Money
from renten.shared.periods import DateRange

SNAPSHOT_SCHEMA = 1


class LineKind(StrEnum):
    RENTAL = "RENTAL"
    CHAUFFEUR = "CHAUFFEUR"
    EXTRA = "EXTRA"
    DEPOSIT = "DEPOSIT"  # refundable; not revenue


@dataclass(frozen=True, slots=True)
class QuoteLine:
    """``unit_price`` x ``quantity`` x ``charged_days``.

    Extras keep their catalogue price and unit, so an amendment can re-price
    them for the remaining days from the snapshot alone.
    """

    kind: LineKind
    label: str  # "day", "week", "month", "driver", or the extra's name
    unit_price: Money
    quantity: int
    charged_days: int = 1
    ref: str | None = None  # the extra's public ID
    extra_unit: ExtraUnit | None = None

    @property
    def amount(self) -> Money:
        return self.unit_price * self.quantity * self.charged_days


@dataclass(frozen=True, slots=True)
class QuoteTerms:
    """What later steps (return check, late fee, cancellation) read."""

    km_per_day: int | None
    km_allowance: int | None  # None: unlimited
    extra_km: Money
    late_fee_per_hour: Money
    cancellation_rules: tuple[CancellationRule, ...]
    fuel_policy: str


@dataclass(frozen=True, slots=True)
class Quote:
    rate_plan_id: UUID
    category_id: UUID
    period: DateRange
    service: ServiceKind
    rental_days: int
    lines: tuple[QuoteLine, ...]
    terms: QuoteTerms

    def total(self, *kinds: LineKind) -> Money:
        return sum((line.amount for line in self.lines if line.kind in kinds), Money(0))

    @property
    def revenue(self) -> Money:
        """Everything except the deposit."""
        return self.total(LineKind.RENTAL, LineKind.CHAUFFEUR, LineKind.EXTRA)

    @property
    def deposit(self) -> Money:
        return self.total(LineKind.DEPOSIT)

    @property
    def payable(self) -> Money:
        """What the customer pays now: revenue plus the refundable deposit."""
        return self.revenue + self.deposit

    def to_snapshot(self) -> dict[str, Any]:
        """JSON-ready; money as integer paisa, times as ISO 8601."""
        return {
            "schema": SNAPSHOT_SCHEMA,
            "rate_plan_id": str(self.rate_plan_id),
            "category_id": str(self.category_id),
            "period": {
                "start": self.period.start.isoformat(),
                "end": self.period.end.isoformat(),
            },
            "service": self.service.value,
            "rental_days": self.rental_days,
            "lines": [
                {
                    "kind": line.kind.value,
                    "label": line.label,
                    "unit_paisa": line.unit_price.paisa,
                    "quantity": line.quantity,
                    "charged_days": line.charged_days,
                    "amount_paisa": line.amount.paisa,
                    "ref": line.ref,
                    "extra_unit": line.extra_unit and line.extra_unit.value,
                }
                for line in self.lines
            ],
            "terms": {
                "km_per_day": self.terms.km_per_day,
                "km_allowance": self.terms.km_allowance,
                "extra_km_paisa": self.terms.extra_km.paisa,
                "late_fee_paisa_per_hour": self.terms.late_fee_per_hour.paisa,
                "cancellation_rules": [
                    {"hours_before": r.hours_before, "refund_pct": r.refund_pct}
                    for r in self.terms.cancellation_rules
                ],
                "fuel_policy": self.terms.fuel_policy,
            },
            "totals": {
                "revenue_paisa": self.revenue.paisa,
                "deposit_paisa": self.deposit.paisa,
                "payable_paisa": self.payable.paisa,
            },
        }

    @classmethod
    def from_snapshot(cls, data: dict[str, Any]) -> Quote:
        if data.get("schema") != SNAPSHOT_SCHEMA:
            raise ValueError(f"unknown quote snapshot schema {data.get('schema')!r}")
        terms = data["terms"]
        return cls(
            rate_plan_id=UUID(data["rate_plan_id"]),
            category_id=UUID(data["category_id"]),
            period=DateRange(
                datetime.fromisoformat(data["period"]["start"]),
                datetime.fromisoformat(data["period"]["end"]),
            ),
            service=ServiceKind(data["service"]),
            rental_days=data["rental_days"],
            lines=tuple(
                QuoteLine(
                    kind=LineKind(line["kind"]),
                    label=line["label"],
                    unit_price=Money(line["unit_paisa"]),
                    quantity=line["quantity"],
                    charged_days=line["charged_days"],
                    ref=line["ref"],
                    extra_unit=line["extra_unit"] and ExtraUnit(line["extra_unit"]),
                )
                for line in data["lines"]
            ),
            terms=QuoteTerms(
                km_per_day=terms["km_per_day"],
                km_allowance=terms["km_allowance"],
                extra_km=Money(terms["extra_km_paisa"]),
                late_fee_per_hour=Money(terms["late_fee_paisa_per_hour"]),
                cancellation_rules=tuple(
                    CancellationRule(r["hours_before"], r["refund_pct"])
                    for r in terms["cancellation_rules"]
                ),
                fuel_policy=terms["fuel_policy"],
            ),
        )
