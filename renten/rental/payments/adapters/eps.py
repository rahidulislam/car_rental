"""EPS (Easy Payment System, eps.com.bd) hosted checkout.

One EPS checkout offers bKash, Nagad, Rocket, cards and internet banking.
Source: EPS Merchant API Integration Guide V4 (owner's sandbox pack).

- GetToken: ``POST /v1/Auth/GetToken`` with ``x-hash`` of the user name.
- InitializeEPS: ``POST /v1/EPSEngine/InitializeEPS`` with a bearer token and
  ``x-hash`` of our merchant transaction id; answers ``RedirectURL``.
- Verify: ``GET /v1/EPSEngine/CheckMerchantTransactionStatus`` with the same
  hash; the only answer we trust.

``x-hash`` = Base64(HMAC-SHA512(key = hash key as UTF-8, message as UTF-8)).
EPS has no refund API, so this adapter implements ``Checkout`` only.
Credentials and tokens are never logged.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import logging
from dataclasses import dataclass
from typing import Any

import httpx

from renten.rental.payments.domain import (
    CheckoutRequest,
    CheckoutSession,
    GatewayError,
    GatewayState,
    GatewayStatus,
    GatewayUnavailable,
    parse_taka,
    taka_text,
)

logger = logging.getLogger(__name__)

SANDBOX_API = "https://sandboxpgapi.eps.com.bd"
LIVE_API = "https://pgapi.eps.com.bd"
TIMEOUT = httpx.Timeout(20.0, connect=5.0)
WEB = 1  # TransactionTypeId: 1 web, 2 Android, 3 iOS

# EPS marks these fields mandatory; customers at the counter often have no
# email or postal address, so we send neutral values instead.
_FALLBACK_CITY = "Dhaka"
_FALLBACK_POSTCODE = "1000"
_FALLBACK_ADDRESS = "Not given"

_STATES = {
    "success": GatewayState.PAID,
    "failed": GatewayState.FAILED,
    "fail": GatewayState.FAILED,
    "cancel": GatewayState.CANCELLED,
    "cancelled": GatewayState.CANCELLED,
    "canceled": GatewayState.CANCELLED,
}


@dataclass(frozen=True)
class EpsCredentials:
    merchant_id: str
    store_id: str
    username: str
    password: str
    hash_key: str
    fallback_email: str = ""  # the company's address, for customers without one

    FIELDS = ("merchant_id", "store_id", "username", "password", "hash_key")
    OPTIONAL = ("fallback_email",)

    @classmethod
    def from_mapping(cls, values: dict[str, Any]) -> EpsCredentials:
        missing = [name for name in cls.FIELDS if not values.get(name)]
        if missing:
            raise GatewayError(f"EPS credentials lack {', '.join(missing)}")
        return cls(
            **{k: str(values[k]) for k in (*cls.FIELDS, *cls.OPTIONAL) if k in values}
        )

    def __repr__(self) -> str:  # never print secrets
        return f"EpsCredentials(merchant_id=...{self.merchant_id[-4:]})"


def x_hash(value: str, hash_key: str) -> str:
    digest = hmac.new(hash_key.encode(), value.encode(), hashlib.sha512).digest()
    return base64.b64encode(digest).decode()


class EpsGateway:
    code = "eps"

    def __init__(
        self,
        credentials: EpsCredentials,
        *,
        live: bool,
        client: httpx.Client | None = None,
    ) -> None:
        self._credentials = credentials
        self._base = LIVE_API if live else SANDBOX_API
        self._client = client or httpx.Client(timeout=TIMEOUT)
        self._token: str | None = None

    # --- Checkout --------------------------------------------------------------

    def create_checkout(self, request: CheckoutRequest) -> CheckoutSession:
        c = self._credentials
        body = {
            "merchantId": c.merchant_id,
            "storeId": c.store_id,
            "CustomerOrderId": f"{request.order_id}-{request.merchant_txn_id[-6:]}",
            "merchantTransactionId": request.merchant_txn_id,
            "transactionTypeId": WEB,
            "financialEntityId": 0,
            "transitionStatusId": 0,
            # A JSON number as the guide shows; exact for two decimals.
            "totalAmount": float(taka_text(request.amount)),
            "ipAddress": "0.0.0.0",
            "version": "1",
            "successUrl": request.return_urls.success,
            "failUrl": request.return_urls.fail,
            "cancelUrl": request.return_urls.cancel,
            "customerName": request.customer_name,
            "customerEmail": request.customer_email or c.fallback_email,
            "CustomerAddress": _FALLBACK_ADDRESS,
            "CustomerAddress2": "",
            "CustomerCity": _FALLBACK_CITY,
            "CustomerState": _FALLBACK_CITY,
            "CustomerPostcode": _FALLBACK_POSTCODE,
            "CustomerCountry": "BD",
            "CustomerPhone": request.customer_phone,
            "ShippingMethod": "NO",
            "NoOfItem": "1",
            "ProductName": request.product_name,
            "ProductProfile": "general",
            "ProductCategory": "Car rental",
            "ProductList": [],
        }
        data = self._call(
            "POST",
            "/v1/EPSEngine/InitializeEPS",
            hash_of=request.merchant_txn_id,
            json=body,
        )
        redirect = str(data.get("RedirectURL") or "")
        if _error(data) or not redirect.startswith("https://"):
            raise GatewayError(f"EPS refused the checkout: {_error(data) or 'no URL'}")
        return CheckoutSession(redirect, str(data.get("TransactionId") or ""))

    def query_status(self, merchant_txn_id: str) -> GatewayStatus:
        data = self._call(
            "GET",
            "/v1/EPSEngine/CheckMerchantTransactionStatus",
            hash_of=merchant_txn_id,
            params={"merchantTransactionId": merchant_txn_id},
        )
        if _error(data):
            raise GatewayError(f"EPS could not verify: {_error(data)}")
        if str(data.get("MerchantTransactionId") or "") != merchant_txn_id:
            raise GatewayError("EPS answered for another transaction")
        state = _STATES.get(str(data.get("Status") or "").strip().lower())
        if state is None:
            return GatewayStatus(GatewayState.PENDING)
        amount = (
            parse_taka(str(data.get("TotalAmount") or ""))
            if state is GatewayState.PAID
            else None
        )
        return GatewayStatus(
            state,
            amount,
            str(data.get("EpsTransactionId") or ""),
            str(data.get("FinancialEntity") or ""),
        )

    # --- HTTP ---------------------------------------------------------------------

    def _call(
        self, method: str, path: str, *, hash_of: str, **kwargs: Any
    ) -> dict[str, Any]:
        headers = {
            "x-hash": x_hash(hash_of, self._credentials.hash_key),
            "Authorization": f"Bearer {self._get_token()}",
        }
        return self._send(method, path, headers=headers, **kwargs)

    def _get_token(self) -> str:
        if self._token is None:
            c = self._credentials
            data = self._send(
                "POST",
                "/v1/Auth/GetToken",
                headers={"x-hash": x_hash(c.username, c.hash_key)},
                json={"userName": c.username, "password": c.password},
            )
            token = data.get("token")
            if _error(data) or not token:
                raise GatewayError(f"EPS sign-in failed: {_error(data) or 'no token'}")
            self._token = str(token)
        return self._token

    def _send(
        self, method: str, path: str, *, headers: dict[str, str], **kwargs: Any
    ) -> dict[str, Any]:
        try:
            response = self._client.request(
                method,
                self._base + path,
                headers={"Content-Type": "application/json", **headers},
                **kwargs,
            )
        except httpx.HTTPError as error:
            logger.warning(
                "EPS %s %s unreachable: %s", method, path, type(error).__name__
            )
            raise GatewayUnavailable("EPS could not be reached") from error
        if response.status_code >= 500:
            raise GatewayUnavailable(f"EPS answered {response.status_code}")
        try:
            data = response.json()
        except ValueError as error:
            raise GatewayError(
                f"EPS answered {response.status_code}, not JSON"
            ) from error
        if not isinstance(data, dict):
            raise GatewayError("EPS answered an unexpected shape")
        if response.status_code >= 400 and not _error(data):
            raise GatewayError(f"EPS answered {response.status_code}")
        return data


def _error(data: dict[str, Any]) -> str:
    """EPS puts errors in ErrorMessage/ErrorCode (or camelCase on GetToken)."""
    for key in ("ErrorMessage", "errorMessage", "ErrorCode", "errorCode"):
        value = data.get(key)
        if value not in (None, ""):
            return str(value)
    return ""
