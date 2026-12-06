from enum import StrEnum
from uuid import uuid4

from django.db import models
from django.db.models import Q

from renten.rental.payments.domain import PaymentStatus, RefundReason


def choices(enum: type[StrEnum]) -> list[tuple[str, str]]:
    return [(m.value, m.value.replace("_", " ").title()) for m in enum]


class GatewayAccount(models.Model):
    """The company's own merchant account at a gateway (SR-06, ADR-004):
    customers pay the company directly, never Renten."""

    public_id = models.UUIDField(default=uuid4, unique=True, editable=False)
    gateway = models.CharField(max_length=20, unique=True)  # adapter code
    # renten.shared.secrets.seal() of the adapter's credential fields.
    sealed_credentials = models.TextField()
    hint = models.CharField(max_length=8)  # last 4 of the merchant id, for display
    is_live = models.BooleanField(default=False)  # False: the gateway's sandbox
    is_active = models.BooleanField(default=True)
    updated_at = models.DateTimeField()


class Payment(models.Model):
    """One attempt to pay for a booking online."""

    public_id = models.UUIDField(default=uuid4, unique=True, editable=False)
    booking = models.ForeignKey(
        "bookings.Booking", on_delete=models.PROTECT, related_name="payments"
    )
    gateway = models.CharField(max_length=20)
    is_live = models.BooleanField()
    amount_paisa = models.BigIntegerField()
    status = models.CharField(max_length=10, choices=choices(PaymentStatus))
    # Our id at the gateway: unique, so a repeated callback or reconciliation
    # can only ever settle the same row (the idempotency key).
    merchant_txn_id = models.CharField(max_length=40, unique=True)
    gateway_txn_id = models.CharField(max_length=64, blank=True)
    method = models.CharField(max_length=40, blank=True)  # bKash, Nagad, VISA...
    redirect_url = models.URLField(max_length=500, blank=True)
    refund_reason = models.CharField(
        max_length=20, choices=choices(RefundReason), blank=True
    )
    created_at = models.DateTimeField()
    settled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(amount_paisa__gt=0), name="payments_amount_positive"
            ),
            # One live checkout per booking: a second link reuses the first.
            models.UniqueConstraint(
                fields=["booking"],
                condition=Q(status="PENDING"),
                name="payments_one_pending_per_booking",
            ),
            # A booking is paid once; a second payment becomes REFUND_DUE.
            models.UniqueConstraint(
                fields=["booking"],
                condition=Q(status="SUCCEEDED"),
                name="payments_one_success_per_booking",
            ),
            models.CheckConstraint(
                condition=Q(status="PENDING", settled_at__isnull=True)
                | Q(~Q(status="PENDING"), settled_at__isnull=False),
                name="payments_settled_when_not_pending",
            ),
            models.CheckConstraint(
                condition=Q(status="REFUND_DUE") & ~Q(refund_reason="")
                | ~Q(status="REFUND_DUE") & Q(refund_reason=""),
                name="payments_refund_reason_iff_refund_due",
            ),
        ]
        indexes = [
            models.Index(
                fields=["created_at"],
                condition=Q(status="PENDING"),
                name="payments_pending_idx",
            ),
        ]
