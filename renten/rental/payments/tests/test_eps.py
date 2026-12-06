"""EPS specifics: the hash, the requests we send and how answers map."""

from __future__ import annotations

import base64
import json

import httpx
import pytest

from renten.rental.payments.adapters import build_gateway, credential_fields
from renten.rental.payments.adapters.eps import (
    LIVE_API,
    SANDBOX_API,
    EpsCredentials,
    EpsGateway,
    x_hash,
)
from renten.rental.payments.domain import (
    GatewayError,
    GatewayState,
    GatewayUnavailable,
)
from renten.rental.payments.tests.eps_stub import CREDENTIALS, EpsStub
from renten.rental.payments.tests.test_gateway_contract import checkout


def test_x_hash_is_base64_hmac_sha512() -> None:
    # RFC 4231 test case 2.
    expected = bytes.fromhex(
        "164b7a7bfcf819e2e395fbe73b56e0a387bd64222e831fd610270cd7ea250554"
        "9758bf75c05a994a6d034f65f8f0e6fdcaeab1a34d4a6b4b636e070a38bce737"
    )
    assert (
        x_hash("what do ya want for nothing?", "Jefe")
        == base64.b64encode(expected).decode()
    )


def test_sandbox_and_live_hosts() -> None:
    stub = EpsStub()
    stub.gateway().create_checkout(checkout("20261206063005000001"))
    stub.gateway(live=True).create_checkout(checkout("20261206063005000002"))

    hosts = {f"{c.url.scheme}://{c.url.host}" for c in stub.calls}
    assert hosts == {SANDBOX_API, LIVE_API}


def test_the_initialize_request_carries_what_eps_requires() -> None:
    stub = EpsStub()
    stub.gateway().create_checkout(checkout())

    body = stub.initialized[checkout().merchant_txn_id]
    assert body["merchantId"] == CREDENTIALS.merchant_id
    assert body["storeId"] == CREDENTIALS.store_id
    assert body["totalAmount"] == 20000.50
    assert body["transactionTypeId"] == 1
    assert body["successUrl"] == "https://x.test/s"
    assert body["failUrl"] == "https://x.test/f"
    assert body["cancelUrl"] == "https://x.test/c"
    # No customer email: the company's address stands in.
    assert body["customerEmail"] == "desk@company.test"
    assert body["CustomerOrderId"].startswith("RB7K2M-")
    mandatory = ["CustomerAddress", "CustomerCity", "CustomerState", "CustomerPostcode"]
    assert all(body[name] for name in mandatory)


def test_one_sign_in_serves_several_calls() -> None:
    stub = EpsStub()
    gateway = stub.gateway()
    gateway.create_checkout(checkout())
    gateway.query_status(checkout().merchant_txn_id)

    assert [c.url.path for c in stub.calls].count("/v1/Auth/GetToken") == 1


def test_a_refused_sign_in_is_a_gateway_error() -> None:
    stub = EpsStub()
    wrong = EpsCredentials(**{**CREDENTIALS.__dict__, "password": "wrong"})
    client = httpx.Client(transport=httpx.MockTransport(stub.handle))

    with pytest.raises(GatewayError, match="sign-in failed"):
        EpsGateway(wrong, live=False, client=client).create_checkout(checkout())


@pytest.mark.parametrize(
    ("status", "state"),
    [
        ("Success", GatewayState.PAID),
        ("Failed", GatewayState.FAILED),
        ("Cancel", GatewayState.CANCELLED),
        ("Cancelled", GatewayState.CANCELLED),
        ("Pending", GatewayState.PENDING),
        ("Processing", GatewayState.PENDING),
        ("", GatewayState.PENDING),
    ],
)
def test_eps_statuses_map_safely(status: str, state: GatewayState) -> None:
    stub = EpsStub()
    gateway = stub.gateway()
    gateway.create_checkout(checkout())
    txn = checkout().merchant_txn_id
    stub.statuses[txn] = status
    stub.amounts[txn] = "20000.50"

    assert gateway.query_status(txn).state is state


def test_an_answer_for_another_transaction_is_refused() -> None:
    def other(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/Auth/GetToken":
            return httpx.Response(200, json={"token": "t"})
        return httpx.Response(
            200,
            json={
                "MerchantTransactionId": "999",
                "Status": "Success",
                "TotalAmount": "1",
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(other))
    gateway = EpsGateway(CREDENTIALS, live=False, client=client)

    with pytest.raises(GatewayError, match="another transaction"):
        gateway.query_status("20261206063005123456")


def test_server_errors_and_timeouts_are_retryable() -> None:
    stub = EpsStub()
    gateway = stub.gateway()
    gateway.create_checkout(checkout())
    stub.next_status_code = 503
    with pytest.raises(GatewayUnavailable):
        gateway.query_status(checkout().merchant_txn_id)

    def timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("slow", request=request)

    client = httpx.Client(transport=httpx.MockTransport(timeout))
    with pytest.raises(GatewayUnavailable):
        EpsGateway(CREDENTIALS, live=False, client=client).query_status("1")


def test_a_non_https_redirect_is_refused() -> None:
    def plain(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/Auth/GetToken":
            return httpx.Response(200, json={"token": "t"})
        return httpx.Response(200, json={"RedirectURL": "http://evil.test/pay"})

    client = httpx.Client(transport=httpx.MockTransport(plain))
    with pytest.raises(GatewayError):
        EpsGateway(CREDENTIALS, live=False, client=client).create_checkout(checkout())


def test_credentials_never_show_in_repr_or_errors() -> None:
    assert CREDENTIALS.password not in repr(CREDENTIALS)
    assert CREDENTIALS.hash_key not in repr(CREDENTIALS)
    with pytest.raises(GatewayError) as error:
        EpsCredentials.from_mapping({"merchant_id": "m", "password": "secret-pass"})
    assert "secret-pass" not in str(error.value)


def test_the_registry_builds_eps_from_stored_fields() -> None:
    required, optional = credential_fields("eps")
    assert required == ("merchant_id", "store_id", "username", "password", "hash_key")
    assert optional == ("fallback_email",)
    gateway = build_gateway(
        "eps", json.loads(json.dumps(CREDENTIALS.__dict__)), live=False
    )
    assert gateway.code == "eps"
    with pytest.raises(GatewayError):
        build_gateway("paypal", {}, live=False)
