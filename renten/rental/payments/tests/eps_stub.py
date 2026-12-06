"""A stand-in for the EPS API, shaped like the V4 integration guide's
examples, served through ``httpx.MockTransport``. No network in tests."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

import httpx

from renten.rental.payments.adapters.eps import EpsCredentials, EpsGateway, x_hash

CREDENTIALS = EpsCredentials(
    merchant_id="11111111-2222-3333-4444-555555555555",
    store_id="66666666-7777-8888-9999-000000000000",
    username="merchant@test",
    password="not-a-real-password",
    hash_key="dGVzdC1oYXNoLWtleQ==",
    fallback_email="desk@company.test",
)


@dataclass
class EpsStub:
    """Answers like EPS, checks the hash and token on every call, and
    remembers what it was sent."""

    token: str = "token-1"
    statuses: dict[str, str] = field(default_factory=dict)  # txn -> Status
    amounts: dict[str, str] = field(default_factory=dict)  # txn -> TotalAmount
    calls: list[httpx.Request] = field(default_factory=list)
    initialized: dict[str, dict[str, Any]] = field(default_factory=dict)
    next_status_code: int | None = None

    def gateway(self, *, live: bool = False) -> EpsGateway:
        client = httpx.Client(transport=httpx.MockTransport(self.handle))
        return EpsGateway(CREDENTIALS, live=live, client=client)

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request)
        if self.next_status_code is not None:
            code, self.next_status_code = self.next_status_code, None
            return httpx.Response(code, text="Service Unavailable")
        path = request.url.path
        if path == "/v1/Auth/GetToken":
            return self._token(request)
        if request.headers.get("Authorization") != f"Bearer {self.token}":
            return httpx.Response(401, json={"ErrorMessage": "Unauthorized"})
        if path == "/v1/EPSEngine/InitializeEPS":
            return self._initialize(request)
        if path == "/v1/EPSEngine/CheckMerchantTransactionStatus":
            return self._verify(request)
        return httpx.Response(404, json={"ErrorMessage": "Not found"})

    def pay(self, txn: str, amount: str | None = None) -> None:
        self.statuses[txn] = "Success"
        self.amounts[txn] = amount or str(self.initialized[txn]["totalAmount"])

    def _token(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        good = body == {
            "userName": CREDENTIALS.username,
            "password": CREDENTIALS.password,
        } and request.headers.get("x-hash") == x_hash(
            CREDENTIALS.username, CREDENTIALS.hash_key
        )
        if not good:
            return httpx.Response(
                200,
                json={
                    "token": None,
                    "expireDate": None,
                    "errorMessage": "Invalid credentials",
                    "errorCode": "401",
                },
            )
        return httpx.Response(
            200,
            json={
                "token": self.token,
                "expireDate": "2026-12-06T16:27:23.3751441",
                "errorMessage": None,
                "errorCode": None,
            },
        )

    def _initialize(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        txn = body["merchantTransactionId"]
        if request.headers.get("x-hash") != x_hash(txn, CREDENTIALS.hash_key):
            return httpx.Response(
                200, json={"ErrorMessage": "Invalid hash", "ErrorCode": "11"}
            )
        if txn in self.initialized:
            return httpx.Response(
                200, json={"ErrorMessage": "Duplicate transaction", "ErrorCode": "12"}
            )
        self.initialized[txn] = body
        eps_id = f"23e02880-f378-4594-86f8-{len(self.initialized):012d}"
        return httpx.Response(
            200,
            json={
                "TransactionId": eps_id,
                "RedirectURL": f"https://sandboxpg.eps.com.bd/PG?data={eps_id}",
                "ErrorMessage": "",
                "ErrorCode": None,
                "FinancialEntityList": None,
            },
        )

    def _verify(self, request: httpx.Request) -> httpx.Response:
        txn = request.url.params.get("merchantTransactionId", "")
        if request.headers.get("x-hash") != x_hash(txn, CREDENTIALS.hash_key):
            return httpx.Response(
                200, json={"ErrorMessage": "Invalid hash", "ErrorCode": "11"}
            )
        if txn not in self.initialized:
            return httpx.Response(
                200, json={"ErrorMessage": "Transaction not found", "ErrorCode": "404"}
            )
        return httpx.Response(
            200,
            json={
                "MerchantTransactionId": txn,
                "Status": self.statuses.get(txn, "Pending"),
                "TotalAmount": self.amounts.get(
                    txn, f"{self.initialized[txn]['totalAmount']:.2f}"
                ),
                "TransactionDate": "06 Dec 2026 12:06:19 PM",
                "TransactionType": "Purchase",
                "FinancialEntity": "bKash" if txn in self.statuses else "",
                "EpsTransactionId": f"C{txn[-8:]}",
                "ErrorCode": "",
                "ErrorMessage": "",
                "CustomerName": self.initialized[txn]["customerName"],
            },
        )
