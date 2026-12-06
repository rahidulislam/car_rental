"""Gateway adapters. A new gateway is one module plus one entry here, and it
must pass ``tests/test_gateway_contract.py``."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from renten.rental.payments.adapters.eps import EpsCredentials, EpsGateway
from renten.rental.payments.domain import Checkout, GatewayError

# code -> (credential field names, optional field names, factory)
Factory = Callable[[dict[str, Any], bool], Checkout]


def _eps(credentials: dict[str, Any], live: bool) -> Checkout:
    return EpsGateway(EpsCredentials.from_mapping(credentials), live=live)


GATEWAYS: dict[str, tuple[tuple[str, ...], tuple[str, ...], Factory]] = {
    "eps": (EpsCredentials.FIELDS, EpsCredentials.OPTIONAL, _eps),
}


def credential_fields(code: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
    required, optional, _ = _entry(code)
    return required, optional


def build_gateway(code: str, credentials: dict[str, Any], *, live: bool) -> Checkout:
    _, _, factory = _entry(code)
    return factory(credentials, live)


def _entry(code: str) -> tuple[tuple[str, ...], tuple[str, ...], Factory]:
    try:
        return GATEWAYS[code]
    except KeyError:
        raise GatewayError(f"no gateway adapter called {code!r}") from None
