from enum import StrEnum
from uuid import uuid4

from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import DateTimeRangeField, RangeOperators
from django.db import models
from django.db.models import Q

from renten.rental.bookings.domain import ACTIVE_STATUSES, BookingStatus, Channel

NO_OVERLAP = "bookings_no_overlap"


def choices(enum: type[StrEnum]) -> list[tuple[str, str]]:
    return [(m.value, m.value.replace("_", " ").title()) for m in enum]


def _half_open(field: str) -> Q:
    return Q(
        **{
            f"{field}__isempty": False,
            f"{field}__lower_inf": False,
            f"{field}__upper_inf": False,
            f"{field}__lower_inc": True,
            f"{field}__upper_inc": False,
        }
    )


class Booking(models.Model):
    public_id = models.UUIDField(default=uuid4, unique=True, editable=False)
    ref = models.CharField(max_length=16, unique=True)
    customer = models.ForeignKey(
        "customers.Customer", on_delete=models.PROTECT, related_name="bookings"
    )
    category = models.ForeignKey(
        "fleet.VehicleCategory", on_delete=models.PROTECT, related_name="bookings"
    )
    vehicle = models.ForeignKey(
        "fleet.Vehicle", on_delete=models.PROTECT, related_name="bookings"
    )
    period = DateTimeRangeField()
    # period plus the cleaning buffer after return; what the vehicle is
    # unavailable for, and what the exclusion constraint compares.
    buffered_period = DateTimeRangeField()
    service = models.CharField(max_length=20)  # pricing ServiceKind value
    channel = models.CharField(max_length=10, choices=choices(Channel))
    status = models.CharField(max_length=10, choices=choices(BookingStatus))
    hold_expires_at = models.DateTimeField(null=True, blank=True)
    price_snapshot = models.JSONField()  # pricing Quote.to_snapshot(), schema 1
    created_at = models.DateTimeField()
    # FR-08: set together when the booking is cancelled, never otherwise.
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancellation_reason = models.TextField(blank=True)
    # domain.CancellationRefund.to_record(): the rule applied and the amounts.
    cancellation = models.JSONField(null=True, blank=True)

    class Meta:
        constraints = [
            # ADR-005: the database refuses double bookings of a vehicle.
            ExclusionConstraint(
                name=NO_OVERLAP,
                expressions=[
                    ("vehicle", RangeOperators.EQUAL),
                    ("buffered_period", RangeOperators.OVERLAPS),
                ],
                condition=Q(status__in=sorted(s.value for s in ACTIVE_STATUSES)),
            ),
            models.CheckConstraint(
                condition=_half_open("period") & _half_open("buffered_period"),
                name="bookings_periods_half_open",
            ),
            models.CheckConstraint(
                condition=~Q(status__in=["HELD", "EXPIRED"])
                | Q(hold_expires_at__isnull=False),
                name="bookings_hold_has_expiry",
            ),
            models.CheckConstraint(
                condition=(
                    Q(
                        status="CANCELLED",
                        cancelled_at__isnull=False,
                        cancellation__isnull=False,
                    )
                    & ~Q(cancellation_reason="")
                )
                | Q(
                    ~Q(status="CANCELLED"),
                    cancelled_at__isnull=True,
                    cancellation__isnull=True,
                    cancellation_reason="",
                ),
                name="bookings_cancellation_recorded",
            ),
        ]
        indexes = [
            models.Index(
                fields=["hold_expires_at"],
                condition=Q(status="HELD"),
                name="bookings_held_expiry_idx",
            )
        ]

    def __str__(self) -> str:
        return self.ref
