import itertools
import json
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from renten.rental.pricing.domain.engine import PricingEngine
from renten.rental.pricing.domain.quote import LineKind, Quote
from renten.rental.pricing.domain.rules import (
    ChauffeurNotOffered,
    InvalidExtra,
    cheapest_cover,
    rental_days,
)
from renten.rental.pricing.domain.terms import (
    CancellationRule,
    ExtraLine,
    ExtraOffer,
    ExtraUnit,
    InvalidPricingData,
    Policy,
    QuoteRequest,
    RateCard,
    ServiceKind,
    parse_cancellation_rules,
)
from renten.shared.money import Money
from renten.shared.periods import DateRange

DHAKA = timezone(timedelta(hours=6))
START = datetime(2026, 12, 10, 10, tzinfo=DHAKA)


def period(days: float) -> DateRange:
    return DateRange(START, START + timedelta(days=days))


def card(
    daily: int = 5_000_00,
    weekly: int | None = None,
    monthly: int | None = None,
    **kwargs: object,
) -> RateCard:
    return RateCard(
        uuid4(),
        Money(daily),
        None if weekly is None else Money(weekly),
        None if monthly is None else Money(monthly),
        **kwargs,  # type: ignore[arg-type]
    )


POLICY = Policy(
    deposit=Money(10_000_00),
    late_fee_per_hour=Money(500_00),
    cancellation_rules=(CancellationRule(48, 100), CancellationRule(0, 0)),
    fuel_policy="Return at the same level",
)


# --- rental days -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("days", "expected"),
    [(1 / 24, 1), (1, 1), (1 + 1 / 24, 2), (3, 3), (6.5, 7), (365, 365)],
)
def test_rental_days_counts_started_24_hour_days(days: float, expected: int) -> None:
    assert rental_days(period(days)) == expected


def test_rentals_longer_than_a_year_are_refused() -> None:
    with pytest.raises(InvalidPricingData):
        rental_days(period(366))


# --- cheapest cover ----------------------------------------------------------------


def brute_force(days: int, rate: RateCard) -> int:
    weekly = rate.weekly.paisa if rate.weekly else None
    monthly = rate.monthly.paisa if rate.monthly else None
    best = None
    for months in range(days // 30 + 2 if monthly else 1):
        for weeks in range(days // 7 + 2 if weekly else 1):
            covered = months * 30 + weeks * 7
            singles = max(0, days - covered)
            cost = (
                months * (monthly or 0)
                + weeks * (weekly or 0)
                + singles * rate.daily.paisa
            )
            best = cost if best is None else min(best, cost)
    assert best is not None
    return best


RATE_CARDS = {
    "daily only": card(5_000_00),
    "weekly discount": card(5_000_00, weekly=30_000_00),
    "weekly dearer than 7 days": card(5_000_00, weekly=40_000_00),
    "monthly cheaper than weekly": card(5_000_00, weekly=30_000_00, monthly=90_000_00),
    "monthly only": card(5_000_00, monthly=100_000_00),
    "awkward": card(3_333_00, weekly=19_999_00, monthly=85_001_00),
}


@pytest.mark.parametrize("name", RATE_CARDS)
def test_cheapest_cover_matches_brute_force(name: str) -> None:
    rate = RATE_CARDS[name]

    for days in range(1, 100):
        mix = cheapest_cover(days, rate)
        cost = sum(price.paisa * count for _, price, count in mix)
        covered = sum(
            {"day": 1, "week": 7, "month": 30}[label] * count for label, _, count in mix
        )
        assert cost == brute_force(days, rate), (name, days)
        assert covered >= days, (name, days)


@pytest.mark.parametrize("name", RATE_CARDS)
def test_a_longer_rental_never_costs_less(name: str) -> None:
    rate = RATE_CARDS[name]
    costs = [
        sum(p.paisa * c for _, p, c in cheapest_cover(days, rate))
        for days in range(1, 100)
    ]

    assert all(a <= b for a, b in itertools.pairwise(costs))


def test_six_days_can_cost_one_week() -> None:
    assert cheapest_cover(6, card(5_000_00, weekly=28_000_00)) == [
        ("week", Money(28_000_00), 1)
    ]


# --- engine ------------------------------------------------------------------------


def test_quote_matches_the_checkout_mockup() -> None:
    child_seat = ExtraOffer(uuid4(), "Child seat", Money(300_00), ExtraUnit.PER_DAY, 2)
    airport = ExtraOffer(
        uuid4(), "Airport delivery", Money(1_500_00), ExtraUnit.ONCE, 1
    )
    rate = card(5_000_00, chauffeur_daily=Money(1_200_00), km_per_day=200)
    request = QuoteRequest(
        uuid4(),
        period(3),
        ServiceKind.CHAUFFEUR,
        (ExtraLine(child_seat.extra_id, 2), ExtraLine(airport.extra_id, 1)),
    )

    quote = PricingEngine().quote(
        request, rate, {e.extra_id: e for e in (child_seat, airport)}, POLICY
    )

    assert [(ln.kind, ln.label, ln.amount) for ln in quote.lines] == [
        (LineKind.RENTAL, "day", Money(15_000_00)),
        (LineKind.CHAUFFEUR, "driver", Money(3_600_00)),
        (LineKind.EXTRA, "Child seat", Money(1_800_00)),
        (LineKind.EXTRA, "Airport delivery", Money(1_500_00)),
        (LineKind.DEPOSIT, "deposit", Money(10_000_00)),
    ]
    assert quote.revenue == Money(21_900_00)
    assert quote.deposit == Money(10_000_00)
    assert quote.payable == Money(31_900_00)
    assert quote.terms.km_allowance == 600


def test_self_drive_has_no_driver_line_and_unlimited_km() -> None:
    quote = PricingEngine().quote(QuoteRequest(uuid4(), period(2)), card(), {}, POLICY)

    assert LineKind.CHAUFFEUR not in {line.kind for line in quote.lines}
    assert quote.terms.km_allowance is None


def test_driver_requested_where_none_is_offered() -> None:
    with pytest.raises(ChauffeurNotOffered):
        PricingEngine().quote(
            QuoteRequest(uuid4(), period(2), ServiceKind.CHAUFFEUR), card(), {}, POLICY
        )


@pytest.mark.parametrize("quantity", [0, -1, 3])
def test_extra_quantity_must_be_within_its_maximum(quantity: int) -> None:
    seat = ExtraOffer(uuid4(), "Child seat", Money(300_00), ExtraUnit.PER_DAY, 2)

    with pytest.raises(InvalidExtra):
        PricingEngine().quote(
            QuoteRequest(
                uuid4(), period(2), extras=(ExtraLine(seat.extra_id, quantity),)
            ),
            card(),
            {seat.extra_id: seat},
            POLICY,
        )


def test_an_extra_listed_twice_or_not_offered_is_refused() -> None:
    seat = ExtraOffer(uuid4(), "Child seat", Money(300_00), ExtraUnit.PER_DAY, 2)
    offers = {seat.extra_id: seat}

    for extras in [
        (ExtraLine(seat.extra_id, 1), ExtraLine(seat.extra_id, 1)),
        (ExtraLine(uuid4(), 1),),
    ]:
        with pytest.raises(InvalidExtra):
            PricingEngine().quote(
                QuoteRequest(uuid4(), period(2), extras=extras), card(), offers, POLICY
            )


def test_zero_deposit_adds_no_line() -> None:
    policy = Policy(Money(0), Money(0), (CancellationRule(0, 0),))

    quote = PricingEngine().quote(QuoteRequest(uuid4(), period(1)), card(), {}, policy)

    assert quote.payable == quote.revenue == Money(5_000_00)


def test_snapshot_round_trips_to_an_equal_quote() -> None:
    seat = ExtraOffer(uuid4(), "Child seat", Money(300_00), ExtraUnit.PER_DAY, 2)
    quote = PricingEngine().quote(
        QuoteRequest(
            uuid4(),
            period(9),
            ServiceKind.CHAUFFEUR,
            (ExtraLine(seat.extra_id, 1),),
        ),
        card(5_000_00, weekly=30_000_00, chauffeur_daily=Money(1_000_00)),
        {seat.extra_id: seat},
        POLICY,
    )

    snapshot = json.loads(json.dumps(quote.to_snapshot()))  # as a JSON column

    assert Quote.from_snapshot(snapshot) == quote
    assert snapshot["schema"] == 1
    assert snapshot["totals"]["payable_paisa"] == quote.payable.paisa
    assert all(type(line["amount_paisa"]) is int for line in snapshot["lines"])


def test_unknown_snapshot_schema_is_refused() -> None:
    with pytest.raises(ValueError):
        Quote.from_snapshot({"schema": 2})


@pytest.mark.parametrize("field", ["daily", "weekly", "chauffeur_daily"])
def test_rates_must_be_positive(field: str) -> None:
    rates = {"daily": Money(1), field: Money(0)}

    with pytest.raises(InvalidPricingData):
        RateCard(uuid4(), **rates)  # type: ignore[arg-type]


# --- cancellation rules ---------------------------------------------------------


def test_cancellation_rules_are_validated_and_sorted() -> None:
    rules = parse_cancellation_rules(
        [
            {"hours_before": 0, "refund_pct": 0},
            {"hours_before": 48, "refund_pct": 100},
            {"hours_before": 24, "refund_pct": 50},
        ]
    )

    assert [r.hours_before for r in rules] == [48, 24, 0]


@pytest.mark.parametrize(
    "raw",
    [
        [],
        {"hours_before": 0, "refund_pct": 0},
        [{"hours_before": 0}],
        [{"hours_before": 0, "refund_pct": 0, "x": 1}],
        [{"hours_before": -1, "refund_pct": 0}],
        [{"hours_before": 0, "refund_pct": 101}],
        [{"hours_before": 1.5, "refund_pct": 0}],
        [{"hours_before": True, "refund_pct": 0}],
        [{"hours_before": 24, "refund_pct": 50}, {"hours_before": 24, "refund_pct": 0}],
    ],
)
def test_invalid_cancellation_rules_are_refused(raw: object) -> None:
    with pytest.raises(InvalidPricingData):
        parse_cancellation_rules(raw)


def test_snapshot_keeps_each_extras_catalogue_price_and_unit() -> None:
    seat = ExtraOffer(uuid4(), "Child seat", Money(300_00), ExtraUnit.PER_DAY, 2)
    airport = ExtraOffer(uuid4(), "Airport", Money(1_500_00), ExtraUnit.ONCE, 1)
    quote = PricingEngine().quote(
        QuoteRequest(
            uuid4(),
            period(1),
            extras=(ExtraLine(seat.extra_id, 2), ExtraLine(airport.extra_id, 1)),
        ),
        card(),
        {e.extra_id: e for e in (seat, airport)},
        POLICY,
    )

    extras = {
        line["ref"]: line
        for line in quote.to_snapshot()["lines"]
        if line["kind"] == "EXTRA"
    }

    # With a one-day rental, per-day and once differ only by the stored unit.
    seat_line, airport_line = extras[str(seat.extra_id)], extras[str(airport.extra_id)]
    assert (
        seat_line["unit_paisa"],
        seat_line["quantity"],
        seat_line["charged_days"],
        seat_line["extra_unit"],
    ) == (300_00, 2, 1, "PER_DAY")
    assert (airport_line["unit_paisa"], airport_line["extra_unit"]) == (
        1_500_00,
        "ONCE",
    )


def test_per_day_extras_and_driver_are_charged_for_every_day() -> None:
    seat = ExtraOffer(uuid4(), "Child seat", Money(300_00), ExtraUnit.PER_DAY, 2)
    quote = PricingEngine().quote(
        QuoteRequest(
            uuid4(),
            period(4),
            ServiceKind.CHAUFFEUR,
            (ExtraLine(seat.extra_id, 2),),
        ),
        card(chauffeur_daily=Money(1_000_00)),
        {seat.extra_id: seat},
        POLICY,
    )

    by_kind = {line.kind: line for line in quote.lines}
    assert by_kind[LineKind.EXTRA].charged_days == 4
    assert by_kind[LineKind.EXTRA].amount == Money(2_400_00)
    assert by_kind[LineKind.CHAUFFEUR].amount == Money(4_000_00)
