"""Payment use cases against the fake gateway (FR-05)."""

from __future__ import annotations

from datetime import timedelta
from uuid import uuid4

import pytest

from renten.rental.bookings.tests.conftest import at
from renten.rental.payments.domain import (
    GatewayError,
    GatewayState,
    GatewayUnavailable,
    PaymentStatus,
)
from renten.rental.payments.models import GatewayAccount, Payment
from renten.rental.payments.services import NoGatewayConfigured, NotPayable
from renten.rental.payments.tests.conftest import EPS_FIELDS, OPERATOR, Setup, urls
from renten.shared.audit.models import AuditLog
from renten.shared.errors import NotFound
from renten.shared.money import Money
from renten.shared.outbox.models import OutboxEvent
from renten.shared.permissions import BOOKINGS_VIEW, PermissionDenied
from renten.shared.secrets import unseal
from renten.shared.testing import actor_with

pytestmark = pytest.mark.django_db


def names() -> list[str]:
    return list(OutboxEvent.objects.order_by("id").values_list("name", flat=True))


# --- configuration -------------------------------------------------------------


def test_credentials_are_sealed_and_only_a_hint_is_kept(s: Setup) -> None:
    account = GatewayAccount.objects.get()

    assert EPS_FIELDS["merchant_id"] not in account.sealed_credentials
    assert unseal(account.sealed_credentials) == EPS_FIELDS
    assert (account.hint, account.is_live) == ("5555", False)
    entry = AuditLog.objects.get(action="payments.configure_gateway")
    assert entry.after == {"gateway": "eps", "live": False, "hint": "5555"}


def test_configuring_again_replaces_the_account(s: Setup) -> None:
    s.payments.configure_gateway(
        "eps", {**EPS_FIELDS, "password": "new", "junk": "x"}, live=True, by=OPERATOR
    )

    account = GatewayAccount.objects.get()
    assert account.is_live
    assert unseal(account.sealed_credentials)["password"] == "new"
    assert "junk" not in unseal(account.sealed_credentials)


def test_incomplete_credentials_are_refused(s: Setup) -> None:
    with pytest.raises(GatewayError, match="hash_key"):
        s.payments.configure_gateway(
            "eps", {**EPS_FIELDS, "hash_key": ""}, live=False, by=OPERATOR
        )


# --- starting a checkout ----------------------------------------------------------


def test_a_held_booking_gets_a_payment_link_for_the_full_amount(s: Setup) -> None:
    booking = s.hold()

    row = s.payments.start_checkout(s.world.owner, booking.public_id, urls)

    assert row.status is PaymentStatus.PENDING
    assert row.amount == Money(20_000_00)  # 2 days + deposit
    assert row.redirect_url.startswith("https://fake.gateway.test/pay/")
    (sent,) = s.gateway.requests.values()
    assert sent.order_id == booking.ref
    assert sent.customer_phone == "+8801711000001"
    assert sent.return_urls == urls(row.public_id)
    assert AuditLog.objects.filter(action="payments.start_checkout").count() == 1


def test_asking_again_returns_the_same_pending_link(s: Setup) -> None:
    booking = s.hold()
    first = s.start(booking)

    second = s.start(booking)

    assert first.pk == second.pk
    assert len(s.gateway.requests) == 1


def test_only_a_running_hold_can_be_paid(s: Setup) -> None:
    counter = s.world.bookings.book_at_counter(
        s.world.owner, s.world.request(at(6), at(7))
    )
    with pytest.raises(NotPayable):
        s.start(counter)

    booking = s.hold()
    s.world.clock.advance(timedelta(minutes=15))
    with pytest.raises(NotPayable):
        s.start(booking)
    assert not Payment.objects.exists()


def test_without_a_gateway_only_counter_payment_works(s: Setup) -> None:
    GatewayAccount.objects.update(is_active=False)

    with pytest.raises(NoGatewayConfigured):
        s.start(s.hold())


def test_starting_needs_payments_collect(s: Setup) -> None:
    booking = s.hold()

    with pytest.raises(PermissionDenied):
        s.payments.start_checkout(actor_with(BOOKINGS_VIEW), booking.public_id, urls)


def test_a_refused_checkout_is_recorded_failed_and_a_retry_starts_fresh(
    s: Setup,
) -> None:
    booking = s.hold()
    s.gateway.fail_next_checkout = GatewayUnavailable("down")

    with pytest.raises(GatewayUnavailable):
        s.start(booking)

    assert Payment.objects.get().status == PaymentStatus.FAILED
    retry = s.start(booking)
    assert retry.status == PaymentStatus.PENDING
    assert Payment.objects.count() == 2


# --- settling ----------------------------------------------------------------------


def test_a_verified_payment_confirms_the_booking_once(s: Setup) -> None:
    booking = s.hold()
    payment = s.start(booking)
    s.gateway.pay(payment.merchant_txn_id)

    row = s.payments.settle(payment.public_id)
    again = s.payments.settle(payment.public_id)

    assert row.status is again.status is PaymentStatus.SUCCEEDED
    assert row.method == "bKash"
    booking.refresh_from_db()
    assert booking.status == "CONFIRMED"
    assert names().count("payment.succeeded") == 1
    assert names().count("booking.confirmed") == 1
    succeeded = OutboxEvent.objects.get(name="payment.succeeded")
    assert succeeded.payload["amount_paisa"] == 20_000_00
    assert succeeded.payload["late"] is False


def test_the_return_alone_never_confirms(s: Setup) -> None:
    booking = s.hold()
    payment = s.start(booking)

    row = s.payments.settle(payment.public_id)  # customer is back, nothing paid

    assert row.status is PaymentStatus.PENDING
    booking.refresh_from_db()
    assert booking.status == "HELD"


@pytest.mark.parametrize(
    ("state", "status"),
    [
        (GatewayState.FAILED, PaymentStatus.FAILED),
        (GatewayState.CANCELLED, PaymentStatus.CANCELLED),
    ],
)
def test_failed_or_cancelled_payments_leave_the_hold(
    s: Setup, state: GatewayState, status: PaymentStatus
) -> None:
    booking = s.hold()
    payment = s.start(booking)
    s.gateway.answer(payment.merchant_txn_id, state)

    assert s.payments.settle(payment.public_id).status is status
    booking.refresh_from_db()
    assert booking.status == "HELD"
    # The customer may try again within the hold.
    assert s.start(booking).status == PaymentStatus.PENDING


def test_a_wrong_amount_is_never_accepted(s: Setup) -> None:
    booking = s.hold()
    payment = s.start(booking)
    s.gateway.pay(payment.merchant_txn_id, paisa=1_00)

    row = s.payments.settle(payment.public_id)

    assert (row.status, row.refund_reason) == (
        PaymentStatus.REFUND_DUE,
        "AMOUNT_MISMATCH",
    )
    booking.refresh_from_db()
    assert booking.status == "HELD"
    assert names().count("payment.refund_due") == 1


def test_a_late_payment_confirms_when_the_car_is_still_free(s: Setup) -> None:
    booking = s.hold()
    payment = s.start(booking)
    s.world.clock.advance(timedelta(minutes=30))
    s.world.bookings.expire_due_holds()
    s.gateway.pay(payment.merchant_txn_id)

    row = s.payments.settle(payment.public_id)

    assert row.status is PaymentStatus.SUCCEEDED
    booking.refresh_from_db()
    assert booking.status == "CONFIRMED"
    assert OutboxEvent.objects.get(name="payment.succeeded").payload["late"] is True


def test_a_late_payment_for_a_taken_car_is_refund_due(s: Setup) -> None:
    booking = s.hold()
    payment = s.start(booking)
    s.world.clock.advance(timedelta(minutes=30))
    s.world.bookings.expire_due_holds()
    for _ in s.world.vehicles:
        s.world.bookings.book_at_counter(s.world.owner, s.world.request(at(3), at(5)))
    s.gateway.pay(payment.merchant_txn_id)

    row = s.payments.settle(payment.public_id)

    assert (row.status, row.refund_reason) == (PaymentStatus.REFUND_DUE, "CAR_TAKEN")
    booking.refresh_from_db()
    assert booking.status == "EXPIRED"
    due = OutboxEvent.objects.get(name="payment.refund_due")
    assert due.payload["reason"] == "CAR_TAKEN"
    assert [r.public_id for r in s.payments.refunds_due(s.world.owner)] == [
        payment.public_id
    ]


def test_a_second_payment_for_a_paid_booking_is_refund_due(s: Setup) -> None:
    booking = s.hold()
    first = s.start(booking)
    s.gateway.answer(first.merchant_txn_id, GatewayState.CANCELLED)
    s.payments.settle(first.public_id)
    second = s.start(booking)
    s.gateway.pay(second.merchant_txn_id)
    s.payments.settle(second.public_id)
    # The customer had also paid on the "cancelled" page after all.
    Payment.objects.filter(pk=first.pk).update(status="PENDING", settled_at=None)
    s.gateway.pay(first.merchant_txn_id)

    row = s.payments.settle(first.public_id)

    assert (row.status, row.refund_reason) == (PaymentStatus.REFUND_DUE, "ALREADY_PAID")


def test_a_gateway_outage_leaves_the_payment_pending(s: Setup) -> None:
    payment = s.start(s.hold())
    s.gateway.fail_next_query = GatewayUnavailable("down")

    with pytest.raises(GatewayUnavailable):
        s.payments.settle(payment.public_id)

    assert Payment.objects.get().status == PaymentStatus.PENDING


def test_an_unknown_payment_is_not_found(s: Setup) -> None:
    with pytest.raises(NotFound):
        s.payments.settle(uuid4())


# --- reconciliation ------------------------------------------------------------


def test_reconciliation_settles_payments_whose_customer_never_returned(
    s: Setup,
) -> None:
    paid = s.start(s.hold())
    other = s.world.bookings.hold(s.world.owner, s.world.request(at(3), at(5)))
    unpaid = s.start(other)
    s.gateway.pay(paid.merchant_txn_id)

    assert s.payments.reconcile()["checked"] == 0  # too fresh: the customer may return
    s.world.clock.advance(timedelta(minutes=3))
    counts = s.payments.reconcile()

    assert counts == {"checked": 2, "settled": 1, "abandoned": 0, "errors": 0}
    assert Payment.objects.get(pk=paid.pk).status == PaymentStatus.SUCCEEDED
    assert Payment.objects.get(pk=unpaid.pk).status == PaymentStatus.PENDING


def test_reconciliation_gives_up_on_day_old_unpaid_checkouts(s: Setup) -> None:
    payment = s.start(s.hold())
    s.world.clock.advance(timedelta(hours=25))

    counts = s.payments.reconcile()

    assert counts["abandoned"] == 1
    assert Payment.objects.get(pk=payment.pk).status == PaymentStatus.FAILED


def test_reconciliation_survives_a_gateway_outage(s: Setup) -> None:
    payment = s.start(s.hold())
    s.world.clock.advance(timedelta(minutes=3))
    s.gateway.fail_next_query = GatewayUnavailable("down")

    assert s.payments.reconcile()["errors"] == 1
    assert Payment.objects.get(pk=payment.pk).status == PaymentStatus.PENDING


def test_reading_payments_needs_bookings_view(s: Setup) -> None:
    booking = s.hold()
    s.start(booking)

    assert len(s.payments.for_booking(s.world.owner, booking.public_id)) == 1
    with pytest.raises(PermissionDenied):
        s.payments.for_booking(actor_with(), booking.public_id)
