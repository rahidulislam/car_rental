"""The contract every gateway adapter passes (Liskov: the fake and the real
ones behave the same to the payments service)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import pytest

from renten.rental.payments.adapters.fake import FakeGateway
from renten.rental.payments.domain import (
    Checkout,
    CheckoutRequest,
    GatewayError,
    GatewayState,
    ReturnUrls,
)
from renten.rental.payments.tests.eps_stub import EpsStub
from renten.shared.money import Money


@dataclass
class Harness:
    gateway: Checkout
    pay: Callable[[str], None]


def fake() -> Harness:
    gateway = FakeGateway()
    return Harness(gateway, gateway.pay)


def eps() -> Harness:
    stub = EpsStub()
    return Harness(stub.gateway(), stub.pay)


HARNESSES = {"fake": fake, "eps": eps}


@pytest.fixture(params=sorted(HARNESSES))
def harness(request: pytest.FixtureRequest) -> Harness:
    return HARNESSES[request.param]()


def checkout(txn: str = "20261206063005123456") -> CheckoutRequest:
    return CheckoutRequest(
        merchant_txn_id=txn,
        order_id="RB7K2M",
        amount=Money(20_000_50),
        customer_name="Rahim Uddin",
        customer_phone="+8801711000001",
        customer_email="",
        product_name="Car rental RB7K2M",
        return_urls=ReturnUrls(
            "https://x.test/s", "https://x.test/f", "https://x.test/c"
        ),
    )


def test_a_checkout_gives_an_https_redirect(harness: Harness) -> None:
    session = harness.gateway.create_checkout(checkout())

    assert session.redirect_url.startswith("https://")


def test_a_new_checkout_is_pending(harness: Harness) -> None:
    harness.gateway.create_checkout(checkout())

    assert harness.gateway.query_status(checkout().merchant_txn_id).state is (
        GatewayState.PENDING
    )


def test_a_paid_checkout_reports_the_exact_amount_and_method(harness: Harness) -> None:
    request = checkout()
    harness.gateway.create_checkout(request)
    harness.pay(request.merchant_txn_id)

    status = harness.gateway.query_status(request.merchant_txn_id)

    assert status.state is GatewayState.PAID
    assert status.amount == Money(20_000_50)
    assert status.method == "bKash"
    assert status.gateway_txn_id


def test_reusing_a_merchant_txn_id_is_refused(harness: Harness) -> None:
    harness.gateway.create_checkout(checkout())

    with pytest.raises(GatewayError):
        harness.gateway.create_checkout(checkout())


def test_an_unknown_transaction_is_an_error_not_a_payment(harness: Harness) -> None:
    with pytest.raises(GatewayError):
        harness.gateway.query_status("20000101000000000000")


def test_asking_again_is_harmless(harness: Harness) -> None:
    request = checkout()
    harness.gateway.create_checkout(request)
    harness.pay(request.merchant_txn_id)

    first = harness.gateway.query_status(request.merchant_txn_id)
    assert harness.gateway.query_status(request.merchant_txn_id) == first
