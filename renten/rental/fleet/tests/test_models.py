"""The database constraints themselves, written through the ORM so no
service pre-check can hide a missing constraint."""

from datetime import datetime

import pytest
from django.db import IntegrityError, transaction
from psycopg.types.range import Range

from renten.rental.fleet.models import Vehicle, VehicleBlock
from renten.rental.fleet.tests.conftest import at

pytestmark = pytest.mark.django_db


def block(vehicle: Vehicle, period: Range[datetime]) -> VehicleBlock:
    return VehicleBlock.objects.create(vehicle=vehicle, period=period, reason="MANUAL")


def test_overlapping_blocks_on_one_vehicle_are_refused(vehicle: Vehicle) -> None:
    block(vehicle, Range(at(2), at(5), "[)"))

    with pytest.raises(IntegrityError), transaction.atomic():
        block(vehicle, Range(at(4), at(6), "[)"))


def test_back_to_back_blocks_are_allowed(vehicle: Vehicle) -> None:
    block(vehicle, Range(at(2), at(5), "[)"))
    block(vehicle, Range(at(5), at(6), "[)"))

    assert VehicleBlock.objects.count() == 2


def test_blocks_on_different_vehicles_may_overlap(vehicle: Vehicle) -> None:
    other = Vehicle.objects.create(
        category=vehicle.category,
        home_location=vehicle.home_location,
        registration_no="Dhaka Metro-Cha 51-9999",
        registration_key="DHAKA METRO CHA 51 9999",
        model_year=2020,
    )
    block(vehicle, Range(at(2), at(5), "[)"))
    block(other, Range(at(2), at(5), "[)"))

    assert VehicleBlock.objects.count() == 2


@pytest.mark.parametrize(
    "period",
    [Range(at(2), at(5), "[]"), Range(at(2), None, "[)"), Range(None, at(5), "[)")],
    ids=["closed", "no-end", "no-start"],
)
def test_block_periods_must_be_bounded_and_half_open(
    vehicle: Vehicle, period: Range[datetime]
) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        block(vehicle, period)


def test_registration_key_is_unique(vehicle: Vehicle) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        Vehicle.objects.create(
            category=vehicle.category,
            home_location=vehicle.home_location,
            registration_no="dhaka metro cha 51 1234",
            registration_key=vehicle.registration_key,
            model_year=2020,
        )
