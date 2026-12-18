from enum import StrEnum
from uuid import uuid4

from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import DateTimeRangeField, RangeOperators
from django.db import models

from renten.rental.fleet.domain import (
    BlockReason,
    Fuel,
    Transmission,
    VehicleKind,
    VehicleStatus,
)


def choices(enum: type[StrEnum]) -> list[tuple[str, str]]:
    return [(m.value, m.value.replace("_", " ").title()) for m in enum]


class Location(models.Model):
    public_id = models.UUIDField(default=uuid4, unique=True, editable=False)
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=100, unique=True)
    address = models.TextField()
    latitude = models.DecimalField(
        max_digits=9, decimal_places=6, null=True, blank=True
    )
    longitude = models.DecimalField(
        max_digits=9, decimal_places=6, null=True, blank=True
    )
    # {"mon": [["09:00", "18:00"]], ...}; shape to be confirmed with the
    # first /manage/ screen.
    opening_hours = models.JSONField(default=dict, blank=True)
    timezone = models.CharField(max_length=64, default="Asia/Dhaka")

    def __str__(self) -> str:
        return self.name


class VehicleCategory(models.Model):
    """What a customer books: "Toyota Noah or similar"."""

    public_id = models.UUIDField(default=uuid4, unique=True, editable=False)
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=100, unique=True)
    kind = models.CharField(max_length=20, choices=choices(VehicleKind))
    seats = models.PositiveSmallIntegerField()
    transmission = models.CharField(max_length=20, choices=choices(Transmission))
    fuel = models.CharField(max_length=20, choices=choices(Fuel))
    bags = models.PositiveSmallIntegerField(default=0)
    description = models.TextField(blank=True)
    # Shown on the customer site. Stored in the "default" storage (public
    # media); written only by FleetService, as a cleaned WebP.
    photo = models.ImageField(upload_to="car-types/", blank=True)

    class Meta:
        verbose_name_plural = "vehicle categories"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(seats__gte=1), name="fleet_category_has_seats"
            )
        ]

    def __str__(self) -> str:
        return self.name


class Vehicle(models.Model):
    """One physical vehicle; a booking holds exactly one."""

    public_id = models.UUIDField(default=uuid4, unique=True, editable=False)
    category = models.ForeignKey(
        VehicleCategory, on_delete=models.PROTECT, related_name="vehicles"
    )
    registration_no = models.CharField(max_length=40)  # as written by staff
    registration_key = models.CharField(max_length=40, unique=True)
    model_year = models.PositiveSmallIntegerField()
    colour = models.CharField(max_length=30, blank=True)
    home_location = models.ForeignKey(
        Location, on_delete=models.PROTECT, related_name="vehicles"
    )
    status = models.CharField(
        max_length=20,
        choices=choices(VehicleStatus),
        default=VehicleStatus.ACTIVE.value,
    )
    odometer_km = models.PositiveIntegerField(default=0)

    def __str__(self) -> str:
        return self.registration_no


class VehicleBlock(models.Model):
    """A period when a vehicle cannot be rented (FR-10)."""

    public_id = models.UUIDField(default=uuid4, unique=True, editable=False)
    vehicle = models.ForeignKey(
        Vehicle, on_delete=models.PROTECT, related_name="blocks"
    )
    period = DateTimeRangeField()
    reason = models.CharField(max_length=20, choices=choices(BlockReason))
    note = models.TextField(blank=True)

    class Meta:
        constraints = [
            # Half-open, bounded and non-empty, like every DateRange.
            models.CheckConstraint(
                condition=models.Q(
                    period__isempty=False,
                    period__lower_inf=False,
                    period__upper_inf=False,
                    period__lower_inc=True,
                    period__upper_inc=False,
                ),
                name="fleet_block_period_half_open",
            ),
            # The database, not the service, refuses overlapping blocks.
            ExclusionConstraint(
                name="fleet_block_no_overlap",
                expressions=[
                    ("vehicle", RangeOperators.EQUAL),
                    ("period", RangeOperators.OVERLAPS),
                ],
            ),
        ]

    def __str__(self) -> str:
        return f"{self.vehicle} blocked {self.period}"
