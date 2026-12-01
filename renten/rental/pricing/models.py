from enum import StrEnum
from uuid import uuid4

from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import DateTimeRangeField, RangeOperators
from django.db import models
from django.db.models import Q

from renten.rental.pricing.domain.terms import ExtraUnit


def choices(enum: type[StrEnum]) -> list[tuple[str, str]]:
    return [(m.value, m.value.replace("_", " ").title()) for m in enum]


class PolicySet(models.Model):
    """Deposit, late fee, fuel and cancellation terms a rate plan applies."""

    public_id = models.UUIDField(default=uuid4, unique=True, editable=False)
    name = models.CharField(max_length=100)
    deposit_paisa = models.PositiveIntegerField(default=0)
    # [{"hours_before": 48, "refund_pct": 100}, ...]; validated by the service.
    cancellation_rules = models.JSONField()
    late_fee_paisa_per_hour = models.PositiveIntegerField(default=0)
    fuel_policy = models.TextField(blank=True)

    def __str__(self) -> str:
        return self.name


class RatePlan(models.Model):
    """Prices for one vehicle category, optionally limited to a season.

    The highest priority plan valid at pickup prices the whole rental; at
    equal priority a dated (seasonal) plan beats an undated one. The database
    refuses two plans that could apply at once with the same priority.
    """

    public_id = models.UUIDField(default=uuid4, unique=True, editable=False)
    category = models.ForeignKey(
        "fleet.VehicleCategory", on_delete=models.PROTECT, related_name="rate_plans"
    )
    policy = models.ForeignKey(
        PolicySet, on_delete=models.PROTECT, related_name="rate_plans"
    )
    name = models.CharField(max_length=100)
    daily_paisa = models.PositiveIntegerField()
    weekly_paisa = models.PositiveIntegerField(null=True, blank=True)
    monthly_paisa = models.PositiveIntegerField(null=True, blank=True)
    chauffeur_daily_paisa = models.PositiveIntegerField(null=True, blank=True)
    km_per_day = models.PositiveIntegerField(null=True, blank=True)  # None: unlimited
    extra_km_paisa = models.PositiveIntegerField(default=0)
    valid_period = DateTimeRangeField(null=True, blank=True)  # None: always
    priority = models.PositiveSmallIntegerField(default=0)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(daily_paisa__gt=0)
                & (Q(weekly_paisa__isnull=True) | Q(weekly_paisa__gt=0))
                & (Q(monthly_paisa__isnull=True) | Q(monthly_paisa__gt=0))
                & (
                    Q(chauffeur_daily_paisa__isnull=True)
                    | Q(chauffeur_daily_paisa__gt=0)
                )
                & (Q(km_per_day__isnull=True) | Q(km_per_day__gt=0)),
                name="pricing_rates_positive",
            ),
            models.CheckConstraint(
                condition=Q(valid_period__isnull=True)
                | Q(
                    valid_period__isempty=False,
                    valid_period__lower_inf=False,
                    valid_period__upper_inf=False,
                    valid_period__lower_inc=True,
                    valid_period__upper_inc=False,
                ),
                name="pricing_valid_period_half_open",
            ),
            ExclusionConstraint(
                name="pricing_dated_plans_unambiguous",
                expressions=[
                    ("category", RangeOperators.EQUAL),
                    ("priority", RangeOperators.EQUAL),
                    ("valid_period", RangeOperators.OVERLAPS),
                ],
            ),
            models.UniqueConstraint(
                fields=["category", "priority"],
                condition=Q(valid_period__isnull=True),
                name="pricing_undated_plans_unambiguous",
            ),
        ]

    def __str__(self) -> str:
        return self.name


class Extra(models.Model):
    """An add-on: child seat, airport delivery... (FR-04)."""

    public_id = models.UUIDField(default=uuid4, unique=True, editable=False)
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=100, unique=True)
    price_paisa = models.PositiveIntegerField()
    unit = models.CharField(max_length=10, choices=choices(ExtraUnit))
    max_qty = models.PositiveSmallIntegerField(default=1)
    stock = models.PositiveIntegerField(null=True, blank=True)  # None: unlimited

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(max_qty__gte=1), name="pricing_extra_max_qty_positive"
            )
        ]

    def __str__(self) -> str:
        return self.name
