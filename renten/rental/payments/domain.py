"""Payments domain: payment states, the gateway contract and the rules that
turn a gateway's answer into a payment outcome. Pure Python, no Django.

A browser redirect is never proof of payment: only ``Checkout.query_status``
(the gateway's server-side verification) settles a payment.
"""

from __future__ import annotations

import re
import secrets
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from typing import Protocol

from renten.shared.errors import DomainError
from renten.shared.money import PAISA_PER_TAKA, Money


class PaymentStatus(StrEnum):
    PENDING = "PENDING"  # checkout started, no verified result yet
    SUCCEEDED = "SUCCEEDED"  # verified paid and the booking is confirmed
    FAILED = "FAILED"  # gateway says failed, or abandoned
    CANCELLED = "CANCELLED"  # customer cancelled on the gateway's page
    REFUND_DUE = "REFUND_DUE"  # money received but no booking for it: refund


class RefundReason(StrEnum):
    CAR_TAKEN = "CAR_TAKEN"  # paid after the hold and the car was gone
    ALREADY_PAID = "ALREADY_PAID"  # the booking was already paid by another payment
    AMOUNT_MISMATCH = "AMOUNT_MISMATCH"  # gateway reports a different amount


_TRANSITIONS: dict[PaymentStatus, frozenset[PaymentStatus]] = {
    PaymentStatus.PENDING: frozenset(
        {
            PaymentStatus.SUCCEEDED,
            PaymentStatus.FAILED,
            PaymentStatus.CANCELLED,
            PaymentStatus.REFUND_DUE,
        }
    ),
    PaymentStatus.SUCCEEDED: frozenset(),
    PaymentStatus.FAILED: frozenset(),
    PaymentStatus.CANCELLED: frozenset(),
    PaymentStatus.REFUND_DUE: frozenset(),
}


class InvalidPaymentTransition(DomainError):
    pass


def check_transition(current: PaymentStatus, new: PaymentStatus) -> None:
    if new not in _TRANSITIONS[current]:
        raise InvalidPaymentTransition(f"{current} -> {new} is not allowed")


class GatewayState(StrEnum):
    """A gateway's answer, normalised by each adapter."""

    PAID = "PAID"
    PENDING = "PENDING"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


@dataclass(frozen=True, slots=True)
class GatewayStatus:
    state: GatewayState
    amount: Money | None = None  # what the gateway says was paid
    gateway_txn_id: str = ""
    method: str = ""  # e.g. "bKash", "Nagad", "VISA"


@dataclass(frozen=True, slots=True)
class ReturnUrls:
    success: str
    fail: str
    cancel: str


@dataclass(frozen=True, slots=True)
class CheckoutRequest:
    merchant_txn_id: str  # ours, unique per attempt
    order_id: str  # the booking reference
    amount: Money
    customer_name: str
    customer_phone: str
    customer_email: str  # may be empty; adapters supply a fallback if required
    product_name: str
    return_urls: ReturnUrls


@dataclass(frozen=True, slots=True)
class CheckoutSession:
    redirect_url: str
    gateway_txn_id: str = ""


class GatewayError(DomainError):
    """The gateway refused a request or answered something unusable."""


class GatewayUnavailable(GatewayError):
    """The gateway could not be reached or timed out; safe to retry."""


class Checkout(Protocol):
    """Every gateway adapter implements this and passes the contract tests.

    ``query_status`` must be safe to call repeatedly and must never report
    ``PAID`` for a payment the gateway has not verified.
    """

    code: str

    def create_checkout(self, request: CheckoutRequest) -> CheckoutSession: ...

    def query_status(self, merchant_txn_id: str) -> GatewayStatus: ...


# --- what to charge ------------------------------------------------------------


def charge_amount(payable: Money) -> Money:
    """What the customer pays online for a booking.

    Phase 1 charges the full payable amount (owner decision 2026-12-06). An
    advance percentage per company would change only this function.
    """
    if payable.paisa <= 0:
        raise ValueError("a payment needs a positive amount")
    return payable


# --- settling --------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Verdict:
    """What a verified gateway answer means for a payment."""

    status: PaymentStatus | None  # None: still pending, change nothing
    confirm_booking: bool = False
    refund_reason: RefundReason | None = None


def judge(expected: Money, answer: GatewayStatus) -> Verdict:
    """Turn a gateway answer into a verdict, before the booking is touched."""
    match answer.state:
        case GatewayState.PENDING:
            return Verdict(None)
        case GatewayState.FAILED:
            return Verdict(PaymentStatus.FAILED)
        case GatewayState.CANCELLED:
            return Verdict(PaymentStatus.CANCELLED)
        case GatewayState.PAID if answer.amount != expected:
            return Verdict(
                PaymentStatus.REFUND_DUE, refund_reason=RefundReason.AMOUNT_MISMATCH
            )
        case GatewayState.PAID:
            return Verdict(PaymentStatus.SUCCEEDED, confirm_booking=True)


# --- identifiers and amounts --------------------------------------------------------


def new_merchant_txn_id(now: datetime) -> str:
    """Digits only, 20 long: UTC timestamp to the second plus 6 random digits.
    EPS asks for a unique id of at least 10 digits."""
    return now.strftime("%Y%m%d%H%M%S") + f"{secrets.randbelow(10**6):06d}"


def taka_text(amount: Money) -> str:
    """``Money(150_050)`` -> ``"1500.50"``: the decimal taka gateways expect."""
    if amount.paisa < 0:
        raise ValueError("gateway amounts are never negative")
    taka, paisa = divmod(amount.paisa, PAISA_PER_TAKA)
    return f"{taka}.{paisa:02d}"


_TAKA = re.compile(r"^\d+(\.\d{1,2})?$")


def parse_taka(text: str) -> Money:
    """``"1500.50"`` -> ``Money(150_050)``. Refuses anything that is not an
    exact amount of at most two decimals, rather than rounding it."""
    cleaned = text.strip().replace(",", "")
    if not _TAKA.match(cleaned):
        raise GatewayError(f"not an amount of taka: {text!r}")
    try:
        paisa = Decimal(cleaned) * PAISA_PER_TAKA
    except InvalidOperation as error:
        raise GatewayError(f"not an amount of taka: {text!r}") from error
    return Money(int(paisa))
