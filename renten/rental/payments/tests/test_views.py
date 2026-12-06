from __future__ import annotations

import os
from io import StringIO
from typing import Any
from unittest import mock
from uuid import uuid4

import pytest
from django.core.management import CommandError, call_command
from django.test import Client, RequestFactory
from django.urls import reverse

from renten.rental.payments import views
from renten.rental.payments.domain import GatewayUnavailable
from renten.rental.payments.models import GatewayAccount, Payment
from renten.rental.payments.tests.conftest import Setup
from renten.shared.secrets import unseal

pytestmark = pytest.mark.django_db


def back(payment: Payment, via: str) -> str:
    return reverse(
        "payments:return", kwargs={"payment_id": payment.public_id, "via": via}
    )


@pytest.fixture
def client(s: Setup, monkeypatch: pytest.MonkeyPatch) -> Client:
    monkeypatch.setattr(views, "service", lambda: s.payments)
    return Client()


def test_coming_back_settles_with_the_gateway_and_shows_the_result(
    s: Setup, client: Client
) -> None:
    booking = s.hold()
    payment = s.start(booking)
    s.gateway.pay(payment.merchant_txn_id)
    back = reverse(
        "payments:return", kwargs={"payment_id": payment.public_id, "via": "success"}
    )

    # The gateway's own query string is ignored.
    response = client.get(back + "?Status=Failed&MerchantTransactionId=1")

    assert response.status_code == 302
    page = client.get(response["Location"])
    assert page.status_code == 200
    assert "Payment received" in page.content.decode()
    assert booking.ref in page.content.decode()
    assert "৳" in page.content.decode() or "20,000" in page.content.decode()
    assert Payment.objects.get().status == "SUCCEEDED"
    assert page["Cache-Control"].startswith("max-age=0")


def test_a_success_return_without_payment_shows_pending_and_polls(
    s: Setup, client: Client
) -> None:
    payment = s.start(s.hold())

    response = client.get(
        reverse(
            "payments:return",
            kwargs={"payment_id": payment.public_id, "via": "success"},
        ),
        follow=True,
    )

    body = response.content.decode()
    assert "Checking your payment" in body
    assert 'http-equiv="refresh"' in body
    assert Payment.objects.get().status == "PENDING"


def test_a_gateway_outage_on_return_still_shows_a_page(
    s: Setup, client: Client
) -> None:
    payment = s.start(s.hold())
    s.gateway.fail_next_query = GatewayUnavailable("down")

    response = client.get(
        reverse(
            "payments:return", kwargs={"payment_id": payment.public_id, "via": "fail"}
        ),
        follow=True,
    )

    assert response.status_code == 200


def test_unknown_payments_and_returns_are_404(s: Setup, client: Client) -> None:
    payment = s.start(s.hold())

    assert client.get(reverse("payments:result", args=[uuid4()])).status_code == 404
    bad = f"/payments/{payment.public_id}/return/other/"
    assert client.get(bad).status_code == 404
    assert (
        client.post(reverse("payments:result", args=[payment.public_id])).status_code
        == 405
    )


def test_the_page_shows_no_customer_details(s: Setup, client: Client) -> None:
    payment = s.start(s.hold())

    body = client.get(reverse("payments:result", args=[payment.public_id])).content
    assert b"+8801711000001" not in body


def test_return_urls_use_this_host(settings: Any) -> None:
    settings.ALLOWED_HOSTS = ["rent.example.com"]
    request = RequestFactory().get("/", HTTP_HOST="rent.example.com", secure=True)
    payment_id = uuid4()

    built = views.return_urls(request, payment_id)

    assert (
        built.success
        == f"https://rent.example.com/payments/{payment_id}/return/success/"
    )
    assert built.cancel.endswith("/return/cancel/")


# --- commands --------------------------------------------------------------------


def test_set_gateway_account_reads_credentials_from_the_environment(db: None) -> None:
    env = {
        "EPS_MERCHANT_ID": "abcd-1234",
        "EPS_STORE_ID": "store",
        "EPS_USERNAME": "user",
        "EPS_PASSWORD": "pass",
        "EPS_HASH_KEY": "key",
    }
    out = StringIO()
    with mock.patch.dict(os.environ, env):
        call_command("set_gateway_account", "eps", stdout=out)

    assert out.getvalue().strip() == "eps account ...1234 saved (sandbox)"
    assert "pass" not in out.getvalue()
    assert unseal(GatewayAccount.objects.get().sealed_credentials)["password"] == "pass"


def test_set_gateway_account_refuses_missing_values(db: None) -> None:
    with mock.patch.dict(os.environ, {"EPS_MERCHANT_ID": "m"}, clear=True):
        with pytest.raises(CommandError, match="store_id"):
            call_command("set_gateway_account", "eps")
    with pytest.raises(CommandError):
        call_command("set_gateway_account", "paypal")


def test_reconcile_payments_command(s: Setup, monkeypatch: pytest.MonkeyPatch) -> None:
    from renten.rental.payments.management.commands import reconcile_payments

    monkeypatch.setattr(reconcile_payments, "PaymentService", lambda clock: s.payments)
    out = StringIO()

    call_command("reconcile_payments", stdout=out)

    assert out.getvalue().strip() == "checked 0, settled 0, abandoned 0, errors 0"
