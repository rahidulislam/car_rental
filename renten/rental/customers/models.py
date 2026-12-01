from enum import StrEnum
from uuid import uuid4

from django.db import models
from django.db.models import Q

from renten.rental.customers.domain import DocumentKind, DocumentStatus


def choices(enum: type[StrEnum]) -> list[tuple[str, str]]:
    return [(m.value, m.value.title()) for m in enum]


class Customer(models.Model):
    """A renter of this company. The same phone at another company is a
    different customer (accounts are per tenant)."""

    public_id = models.UUIDField(default=uuid4, unique=True, editable=False)
    name = models.CharField(max_length=150)
    phone = models.CharField(max_length=20, unique=True)  # E.164, see phone_key
    email = models.EmailField(blank=True)
    preferred_language = models.CharField(
        max_length=2, choices=[("bn", "বাংলা"), ("en", "English")], default="bn"
    )
    created_at = models.DateTimeField()
    blacklisted_at = models.DateTimeField(null=True, blank=True)
    blacklist_reason = models.TextField(blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(blacklisted_at__isnull=True, blacklist_reason="")
                | (Q(blacklisted_at__isnull=False) & ~Q(blacklist_reason="")),
                name="customers_blacklist_has_reason",
            )
        ]

    def __str__(self) -> str:
        return str(self.public_id)  # not the name: str() ends up in logs


class Document(models.Model):
    """An identity or licence document; the file lives in the private
    ``kyc`` storage under ``storage_key``."""

    public_id = models.UUIDField(default=uuid4, unique=True, editable=False)
    customer = models.ForeignKey(
        Customer, on_delete=models.PROTECT, related_name="documents"
    )
    kind = models.CharField(max_length=10, choices=choices(DocumentKind))
    storage_key = models.CharField(max_length=255, unique=True)
    content_type = models.CharField(max_length=50)
    size_bytes = models.PositiveIntegerField()
    uploaded_at = models.DateTimeField()
    status = models.CharField(
        max_length=10,
        choices=choices(DocumentStatus),
        default=DocumentStatus.PENDING.value,
    )
    expires_on = models.DateField(null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by_id = models.CharField(max_length=64, blank=True)
    reviewed_by_label = models.CharField(max_length=255, blank=True)
    review_note = models.TextField(blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(status="PENDING", reviewed_at__isnull=True)
                | (~Q(status="PENDING") & Q(reviewed_at__isnull=False)),
                name="customers_document_reviewed_iff_decided",
            )
        ]

    def __str__(self) -> str:
        return f"{self.kind} {self.public_id}"
