"""Pricing use cases. Writes need ``pricing.manage`` and are audited; quoting
is public (the design's ``POST /quotes/``) and takes no actor."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.db import IntegrityError, models, transaction
from django.db.models import Case, Q, Value, When

from renten.rental.fleet.services import category_pk
from renten.rental.pricing.domain.engine import PricingEngine
from renten.rental.pricing.domain.quote import Quote
from renten.rental.pricing.domain.terms import (
    ExtraOffer,
    ExtraUnit,
    InvalidPricingData,
    Policy,
    QuoteRequest,
    RateCard,
    parse_cancellation_rules,
)
from renten.rental.pricing.models import Extra, PolicySet, RatePlan
from renten.shared.audit.services import record_audit
from renten.shared.clock import Clock
from renten.shared.errors import DomainError, NotFound
from renten.shared.money import Money
from renten.shared.periods import DateRange
from renten.shared.permissions import PRICING_MANAGE, Actor, authorize
from renten.shared.ranges import to_tstzrange

NO_CHARGE = Money(0)


class AmbiguousRatePlan(DomainError):
    """Another plan with the same priority could apply at the same time."""


class DuplicateSlug(DomainError):
    pass


class NoRatePlan(DomainError):
    """The category has no plan valid at pickup, so it cannot be booked."""


def _get[M: models.Model](queryset: models.QuerySet[M], public_id: UUID) -> M:
    try:
        return queryset.get(public_id=public_id)
    except ObjectDoesNotExist:
        raise NotFound(f"{queryset.model.__name__} {public_id}") from None


def _insert(instance: models.Model, conflict: DomainError) -> None:
    try:
        instance.full_clean(validate_unique=False, validate_constraints=False)
    except ValidationError as exc:
        raise InvalidPricingData(exc.message_dict) from None
    try:
        with transaction.atomic():
            instance.save(force_insert=True)
    except IntegrityError:
        raise conflict from None


def _paisa(amount: Money | None) -> int | None:
    return None if amount is None else amount.paisa


def _money(paisa: int | None) -> Money | None:
    return None if paisa is None else Money(paisa)


class PricingService:
    def __init__(self, clock: Clock, engine: PricingEngine | None = None) -> None:
        self.clock = clock
        self.engine = engine or PricingEngine()

    def _audit(
        self, actor: Actor, action: str, target: Any, after: dict[str, Any]
    ) -> None:
        record_audit(
            actor=actor.ref,
            action=action,
            target_type=target._meta.label_lower,
            target_id=str(target.public_id),
            after=after,
            clock=self.clock,
        )

    # --- writes ---------------------------------------------------------------

    @transaction.atomic
    def create_policy(
        self,
        actor: Actor,
        *,
        name: str,
        deposit: Money,
        cancellation_rules: object,
        late_fee_per_hour: Money = NO_CHARGE,
        fuel_policy: str = "",
    ) -> PolicySet:
        authorize(actor, PRICING_MANAGE)
        rules = parse_cancellation_rules(cancellation_rules)
        Policy(deposit, late_fee_per_hour, rules, fuel_policy)  # validates amounts
        policy = PolicySet(
            name=name,
            deposit_paisa=deposit.paisa,
            cancellation_rules=[
                {"hours_before": r.hours_before, "refund_pct": r.refund_pct}
                for r in rules
            ],
            late_fee_paisa_per_hour=late_fee_per_hour.paisa,
            fuel_policy=fuel_policy,
        )
        _insert(policy, DuplicateSlug("policy already exists"))
        self._audit(
            actor,
            "pricing.policy_created",
            policy,
            {"name": name, "deposit_paisa": deposit.paisa},
        )
        return policy

    @transaction.atomic
    def create_rate_plan(
        self,
        actor: Actor,
        *,
        category_id: UUID,
        policy_id: UUID,
        name: str,
        daily: Money,
        weekly: Money | None = None,
        monthly: Money | None = None,
        chauffeur_daily: Money | None = None,
        km_per_day: int | None = None,
        extra_km: Money = NO_CHARGE,
        valid_period: DateRange | None = None,
        priority: int = 0,
    ) -> RatePlan:
        authorize(actor, PRICING_MANAGE)
        # Validates the amounts with the same rules the engine relies on.
        RateCard(
            UUID(int=0), daily, weekly, monthly, chauffeur_daily, km_per_day, extra_km
        )
        plan = RatePlan(
            category_id=category_pk(category_id),
            policy=_get(PolicySet.objects.all(), policy_id),
            name=name,
            daily_paisa=daily.paisa,
            weekly_paisa=_paisa(weekly),
            monthly_paisa=_paisa(monthly),
            chauffeur_daily_paisa=_paisa(chauffeur_daily),
            km_per_day=km_per_day,
            extra_km_paisa=extra_km.paisa,
            valid_period=None if valid_period is None else to_tstzrange(valid_period),
            priority=priority,
        )
        _insert(
            plan,
            AmbiguousRatePlan(
                f"another plan with priority {priority} applies in that period"
            ),
        )
        self._audit(
            actor,
            "pricing.rate_plan_created",
            plan,
            {
                "name": name,
                "category": str(category_id),
                "daily_paisa": daily.paisa,
                "priority": priority,
            },
        )
        return plan

    @transaction.atomic
    def create_extra(
        self,
        actor: Actor,
        *,
        name: str,
        slug: str,
        price: Money,
        unit: ExtraUnit,
        max_qty: int = 1,
        stock: int | None = None,
    ) -> Extra:
        authorize(actor, PRICING_MANAGE)
        if price.is_negative or max_qty < 1:
            raise InvalidPricingData("price must be >= 0 and max_qty >= 1")
        extra = Extra(
            name=name,
            slug=slug,
            price_paisa=price.paisa,
            unit=unit,
            max_qty=max_qty,
            stock=stock,
        )
        _insert(extra, DuplicateSlug(f"extra slug {slug!r} is taken"))
        self._audit(
            actor,
            "pricing.extra_created",
            extra,
            {"name": name, "price_paisa": price.paisa},
        )
        return extra

    # --- quoting -------------------------------------------------------------

    def extras(self) -> list[ExtraOffer]:
        """The add-on catalogue, by name. Public, like quotes."""
        return [
            ExtraOffer(
                extra.public_id,
                extra.name,
                Money(extra.price_paisa),
                ExtraUnit(extra.unit),
                extra.max_qty,
            )
            for extra in Extra.objects.order_by("name")
        ]

    def quote(self, request: QuoteRequest) -> Quote:
        plan = self._plan_at_pickup(request)
        extras = {
            extra.public_id: ExtraOffer(
                extra.public_id,
                extra.name,
                Money(extra.price_paisa),
                ExtraUnit(extra.unit),
                extra.max_qty,
            )
            for extra in Extra.objects.filter(
                public_id__in=[line.extra_id for line in request.extras]
            )
        }
        policy = plan.policy
        return self.engine.quote(
            request,
            RateCard(
                plan_id=plan.public_id,
                daily=Money(plan.daily_paisa),
                weekly=_money(plan.weekly_paisa),
                monthly=_money(plan.monthly_paisa),
                chauffeur_daily=_money(plan.chauffeur_daily_paisa),
                km_per_day=plan.km_per_day,
                extra_km=Money(plan.extra_km_paisa),
            ),
            extras,
            Policy(
                deposit=Money(policy.deposit_paisa),
                late_fee_per_hour=Money(policy.late_fee_paisa_per_hour),
                cancellation_rules=parse_cancellation_rules(policy.cancellation_rules),
                fuel_policy=policy.fuel_policy,
            ),
        )

    def daily_rates(self, at: datetime) -> dict[UUID, Money]:
        """Each category's daily self-drive rate, from the plan that would
        price a pickup at ``at``; categories with no plan are left out.
        Public: the booking site shows "from ৳X a day"."""
        rates: dict[UUID, Money] = {}
        for plan in _plans_valid_at(at).select_related("category"):
            rates.setdefault(plan.category.public_id, Money(plan.daily_paisa))
        return rates

    def _plan_at_pickup(self, request: QuoteRequest) -> RatePlan:
        pickup = request.period.start
        plan = (
            _plans_valid_at(pickup)
            .select_related("policy")
            .filter(category__public_id=request.category_id)
            .first()
        )
        if plan is None:
            raise NoRatePlan(f"no rate plan for {request.category_id} at {pickup}")
        return plan


def _plans_valid_at(at: datetime) -> models.QuerySet[RatePlan]:
    """Plans that apply to a pickup at ``at``, the winning plan first for
    each category: highest priority, then dated (seasonal) over undated."""
    return (
        RatePlan.objects.filter(
            Q(valid_period__isnull=True) | Q(valid_period__contains=at)
        )
        .annotate(
            dated=Case(
                When(valid_period__isnull=True, then=Value(0)),
                default=Value(1),
                output_field=models.IntegerField(),
            )
        )
        .order_by("-priority", "-dated")
    )
