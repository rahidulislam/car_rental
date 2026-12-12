"""Customer-facing payment pages. No sign-in: the payment's unguessable id
is the key, and the pages show no personal data.

The gateway sends the customer back here with its own status in the query
string; we ignore it and ask the gateway (``PaymentService.settle``).
"""

from __future__ import annotations

import logging
from uuid import UUID

from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from renten.rental.bookings.links import booking_token
from renten.rental.payments.domain import GatewayError, PaymentStatus, ReturnUrls
from renten.rental.payments.services import PaymentService
from renten.shared.clock import Clock, SystemClock
from renten.shared.errors import DomainError, NotFound
from renten.shared.formatting import format_taka

logger = logging.getLogger(__name__)
POLL_SECONDS = 5
RETURN_KINDS = frozenset({"success", "fail", "cancel"})


def clock() -> Clock:
    """The time source for views; tests patch this."""
    return SystemClock()


def service() -> PaymentService:
    """The service for views; tests patch this to use a fake gateway."""
    return PaymentService(clock())


def return_urls(request: HttpRequest, payment_id: UUID) -> ReturnUrls:
    """Where the gateway sends the customer back, on this site's host."""

    def url(via: str) -> str:
        path = reverse("payments:return", kwargs={"payment_id": payment_id, "via": via})
        return request.build_absolute_uri(path)

    return ReturnUrls(url("success"), url("fail"), url("cancel"))


def _settle_quietly(payments: PaymentService, payment_id: UUID) -> None:
    try:
        payments.settle(payment_id)
    except NotFound as error:
        raise Http404(str(error)) from error
    except (GatewayError, DomainError) as error:
        # Reconciliation will retry; the page shows "pending" meanwhile.
        logger.warning("settling %s on return failed: %s", payment_id, error)


@require_GET
@never_cache
def back_from_gateway(request: HttpRequest, payment_id: UUID, via: str) -> HttpResponse:
    if via not in RETURN_KINDS:
        raise Http404("no such return")
    _settle_quietly(service(), payment_id)
    return redirect("payments:result", payment_id=payment_id)


@require_GET
@never_cache
def result(request: HttpRequest, payment_id: UUID) -> HttpResponse:
    payments = service()
    try:
        row = payments.find(payment_id)
    except NotFound as error:
        raise Http404(str(error)) from error
    if row.status is PaymentStatus.PENDING:
        _settle_quietly(payments, payment_id)
        row = payments.find(payment_id)
    return render(
        request,
        "payments/result.html",
        {
            "p": row,
            "amount": format_taka(row.amount),
            "pending": row.status is PaymentStatus.PENDING,
            "poll_seconds": POLL_SECONDS,
            "booking_url": (
                reverse("storefront:booking", args=[booking_token(row.booking_id)])
                if row.status is PaymentStatus.SUCCEEDED
                else ""
            ),
        },
    )
