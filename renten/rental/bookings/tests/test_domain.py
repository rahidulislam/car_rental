import re
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from renten.rental.bookings.domain import (
    ACTIVE_STATUSES,
    CLEANING_BUFFER,
    BookingStatus,
    InvalidTransition,
    applicable_rule,
    buffered,
    cancellation_refund,
    check_transition,
    new_booking_ref,
)
from renten.rental.pricing.domain.quote import LineKind, Quote, QuoteLine, QuoteTerms
from renten.rental.pricing.domain.terms import CancellationRule, ServiceKind
from renten.shared.money import Money
from renten.shared.periods import DateRange

S = BookingStatus
ALLOWED = {
    (S.HELD, S.CONFIRMED),
    (S.HELD, S.EXPIRED),
    (S.EXPIRED, S.CONFIRMED),  # late payment, vehicle still free
    (S.CONFIRMED, S.CANCELLED),
    (S.CONFIRMED, S.PICKED_UP),
    (S.PICKED_UP, S.RETURNED),
    (S.RETURNED, S.CLOSED),
}


@pytest.mark.parametrize("current", list(S))
@pytest.mark.parametrize("new", list(S))
def test_only_the_designed_transitions_are_allowed(
    current: BookingStatus, new: BookingStatus
) -> None:
    if (current, new) in ALLOWED:
        check_transition(current, new)
    else:
        with pytest.raises(InvalidTransition):
            check_transition(current, new)


def test_only_held_confirmed_and_picked_up_occupy_the_vehicle() -> None:
    assert ACTIVE_STATUSES == {S.HELD, S.CONFIRMED, S.PICKED_UP}


def test_cleaning_buffer_is_added_after_return_only() -> None:
    start = datetime(2026, 12, 1, 10, tzinfo=UTC)
    period = DateRange(start, start + timedelta(days=2))

    assert buffered(period) == DateRange(start, period.end + CLEANING_BUFFER)
    assert CLEANING_BUFFER == timedelta(hours=2)


def test_booking_refs_are_readable_and_distinct() -> None:
    refs = {new_booking_ref() for _ in range(500)}

    assert len(refs) == 500
    assert all(re.fullmatch(r"BK-[A-HJKMNP-Z2-9]{8}", ref) for ref in refs)


# --- cancellation refund (FR-08) ----------------------------------------------------

PICKUP = datetime(2026, 12, 10, 10, tzinfo=UTC)


def quote(
    rules: tuple[CancellationRule, ...],
    revenue_paisa: int = 10_000_00,
    deposit_paisa: int = 5_000_00,
) -> Quote:
    lines = [QuoteLine(LineKind.RENTAL, "day", Money(revenue_paisa), 1)]
    if deposit_paisa:
        lines.append(QuoteLine(LineKind.DEPOSIT, "deposit", Money(deposit_paisa), 1))
    return Quote(
        rate_plan_id=uuid4(),
        category_id=uuid4(),
        period=DateRange(PICKUP, PICKUP + timedelta(days=2)),
        service=ServiceKind.SELF_DRIVE,
        rental_days=2,
        lines=tuple(lines),
        terms=QuoteTerms(
            km_per_day=None,
            km_allowance=None,
            extra_km=Money(0),
            late_fee_per_hour=Money(0),
            cancellation_rules=rules,
            fuel_policy="",
        ),
    )


DESIGN_RULES = (CancellationRule(48, 100), CancellationRule(24, 50))


def test_fr08_acceptance_30_hours_before_refunds_half_the_rental_and_the_deposit() -> (
    None
):
    refund = cancellation_refund(quote(DESIGN_RULES), PICKUP - timedelta(hours=30))

    assert refund.rule == CancellationRule(24, 50)
    assert refund.rental_refund == Money(5_000_00)
    assert refund.deposit_refund == Money(5_000_00)
    assert refund.total == Money(10_000_00)
    assert refund.notice == timedelta(hours=30)


@pytest.mark.parametrize(
    ("notice", "pct"),
    [
        (timedelta(days=10), 100),
        (timedelta(hours=48), 100),  # "at least 48 h" includes exactly 48 h
        (timedelta(hours=48) - timedelta(seconds=1), 50),
        (timedelta(hours=24), 50),
        (timedelta(hours=24) - timedelta(seconds=1), 0),  # no rule met
        (timedelta(0), 0),
        (-timedelta(hours=3), 0),  # after the pickup time (no-show)
    ],
)
def test_the_largest_rule_the_notice_meets_applies(notice: timedelta, pct: int) -> None:
    refund = cancellation_refund(quote(DESIGN_RULES), PICKUP - notice)

    assert refund.rental_refund == Money(10_000_00 * pct // 100)
    assert refund.deposit_refund == Money(5_000_00)


def test_rule_order_does_not_matter() -> None:
    rules = (
        CancellationRule(24, 50),
        CancellationRule(0, 10),
        CancellationRule(48, 100),
    )

    assert applicable_rule(rules, timedelta(hours=30)) == CancellationRule(24, 50)
    assert applicable_rule(rules, timedelta(hours=1)) == CancellationRule(0, 10)
    assert applicable_rule(rules, -timedelta(seconds=1)) is None


def test_the_refund_rounds_down_to_the_paisa() -> None:
    refund = cancellation_refund(
        quote((CancellationRule(0, 33),), revenue_paisa=101, deposit_paisa=0),
        PICKUP - timedelta(hours=1),
    )

    assert refund.rental_refund == Money(33)  # 33.33 paisa
    assert refund.total == Money(33)


def test_the_refund_record_is_json_ready() -> None:
    refund = cancellation_refund(quote(DESIGN_RULES), PICKUP - timedelta(hours=30))

    assert refund.to_record() == {
        "cancelled_at": (PICKUP - timedelta(hours=30)).isoformat(),
        "notice_seconds": 30 * 3600,
        "rule": {"hours_before": 24, "refund_pct": 50},
        "rental_refund_paisa": 5_000_00,
        "deposit_refund_paisa": 5_000_00,
        "total_refund_paisa": 10_000_00,
    }
