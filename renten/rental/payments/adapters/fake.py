"""An in-memory gateway for tests and local development. Passes the same
contract tests as the real adapters."""

from __future__ import annotations

from dataclasses import dataclass, field

from renten.rental.payments.domain import (
    CheckoutRequest,
    CheckoutSession,
    GatewayError,
    GatewayState,
    GatewayStatus,
)
from renten.shared.money import Money


@dataclass
class FakeGateway:
    code: str = "fake"
    requests: dict[str, CheckoutRequest] = field(default_factory=dict)
    answers: dict[str, GatewayStatus] = field(default_factory=dict)
    fail_next_checkout: GatewayError | None = None
    fail_next_query: GatewayError | None = None

    def create_checkout(self, request: CheckoutRequest) -> CheckoutSession:
        if self.fail_next_checkout is not None:
            error, self.fail_next_checkout = self.fail_next_checkout, None
            raise error
        if request.merchant_txn_id in self.requests:
            raise GatewayError("merchant transaction id already used")
        self.requests[request.merchant_txn_id] = request
        return CheckoutSession(
            redirect_url=f"https://fake.gateway.test/pay/{request.merchant_txn_id}",
            gateway_txn_id=f"F{request.merchant_txn_id}",
        )

    def query_status(self, merchant_txn_id: str) -> GatewayStatus:
        if self.fail_next_query is not None:
            error, self.fail_next_query = self.fail_next_query, None
            raise error
        if merchant_txn_id not in self.requests:
            raise GatewayError("unknown merchant transaction id")
        return self.answers.get(merchant_txn_id, GatewayStatus(GatewayState.PENDING))

    # --- test controls ------------------------------------------------------------

    def pay(self, merchant_txn_id: str, *, paisa: int | None = None) -> None:
        """The customer pays (the requested amount unless ``paisa`` is given)."""
        request = self.requests[merchant_txn_id]
        self.answers[merchant_txn_id] = GatewayStatus(
            GatewayState.PAID,
            Money(paisa) if paisa is not None else request.amount,
            f"F{merchant_txn_id}",
            "bKash",
        )

    def answer(self, merchant_txn_id: str, state: GatewayState) -> None:
        self.answers[merchant_txn_id] = GatewayStatus(state)
