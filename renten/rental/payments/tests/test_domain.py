from datetime import UTC, datetime

import pytest

from renten.rental.payments.domain import (
    GatewayError,
    GatewayState,
    GatewayStatus,
    InvalidPaymentTransition,
    PaymentStatus,
    RefundReason,
    Verdict,
    charge_amount,
    check_transition,
    judge,
    new_merchant_txn_id,
    parse_taka,
    taka_text,
)
from renten.shared.money import Money

S = PaymentStatus
TEN_TAKA = Money(10_00)


@pytest.mark.parametrize(
    ("paisa", "text"), [(0, "0.00"), (5, "0.05"), (150_050, "1500.50"), (100, "1.00")]
)
def test_taka_text_and_back(paisa: int, text: str) -> None:
    assert taka_text(Money(paisa)) == text
    assert parse_taka(text) == Money(paisa)


@pytest.mark.parametrize(
    ("text", "paisa"), [("1", 100), ("1.5", 150), ("1,500.00", 150_000)]
)
def test_gateway_amounts_in_other_shapes_parse_exactly(text: str, paisa: int) -> None:
    assert parse_taka(text) == Money(paisa)


@pytest.mark.parametrize("text", ["", "1.005", "-1.00", "abc", "1e3", "NaN"])
def test_inexact_or_odd_amounts_are_refused_not_rounded(text: str) -> None:
    with pytest.raises(GatewayError):
        parse_taka(text)


def test_negative_amounts_are_never_sent() -> None:
    with pytest.raises(ValueError):
        taka_text(Money(-1))


def test_phase_1_charges_the_full_payable_amount() -> None:
    assert charge_amount(Money(20_000_00)) == Money(20_000_00)
    with pytest.raises(ValueError):
        charge_amount(Money(0))


def test_merchant_txn_ids_are_20_unique_digits() -> None:
    now = datetime(2026, 12, 6, 6, 30, 5, tzinfo=UTC)
    ids = {new_merchant_txn_id(now) for _ in range(50)}

    assert all(
        i.isdigit() and len(i) == 20 and i.startswith("20261206063005") for i in ids
    )
    assert len(ids) > 45  # random suffix


@pytest.mark.parametrize(
    ("answer", "verdict"),
    [
        (GatewayStatus(GatewayState.PENDING), Verdict(None)),
        (GatewayStatus(GatewayState.FAILED), Verdict(S.FAILED)),
        (GatewayStatus(GatewayState.CANCELLED), Verdict(S.CANCELLED)),
        (
            GatewayStatus(GatewayState.PAID, TEN_TAKA),
            Verdict(S.SUCCEEDED, confirm_booking=True),
        ),
        (
            GatewayStatus(GatewayState.PAID, Money(9_99)),
            Verdict(S.REFUND_DUE, refund_reason=RefundReason.AMOUNT_MISMATCH),
        ),
        (
            GatewayStatus(GatewayState.PAID, None),
            Verdict(S.REFUND_DUE, refund_reason=RefundReason.AMOUNT_MISMATCH),
        ),
    ],
)
def test_judging_a_gateway_answer(answer: GatewayStatus, verdict: Verdict) -> None:
    assert judge(TEN_TAKA, answer) == verdict


@pytest.mark.parametrize("current", list(S))
@pytest.mark.parametrize("new", list(S))
def test_only_pending_payments_change(
    current: PaymentStatus, new: PaymentStatus
) -> None:
    if current is S.PENDING and new is not S.PENDING:
        check_transition(current, new)
    else:
        with pytest.raises(InvalidPaymentTransition):
            check_transition(current, new)
