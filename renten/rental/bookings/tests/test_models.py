"""The exclusion constraint itself, written through the ORM so no service
check can hide a missing constraint (ADR-005)."""

from datetime import datetime, timedelta

import pytest
from django.db import IntegrityError, transaction
from psycopg.types.range import Range

from renten.rental.bookings.domain import CLEANING_BUFFER, new_booking_ref
from renten.rental.bookings.models import Booking
from renten.rental.bookings.tests.conftest import NOW, World, at

pytestmark = pytest.mark.django_db


def insert(
    world: World, start: datetime, end: datetime, status: str = "CONFIRMED"
) -> Booking:
    return Booking.objects.create(
        ref=new_booking_ref(),
        customer=world.customer,
        category=world.category,
        vehicle=world.vehicles[0],
        period=Range(start, end, "[)"),
        buffered_period=Range(start, end + CLEANING_BUFFER, "[)"),
        service="SELF_DRIVE",
        channel="COUNTER",
        status=status,
        hold_expires_at=(
            NOW + timedelta(minutes=15) if status in ("HELD", "EXPIRED") else None
        ),
        price_snapshot={},
        created_at=NOW,
        **(CANCELLED if status == "CANCELLED" else {}),
    )


CANCELLED = {
    "cancelled_at": NOW,
    "cancellation_reason": "customer asked",
    "cancellation": {"total_refund_paisa": 0},
}


@pytest.mark.parametrize("status", ["HELD", "CONFIRMED", "PICKED_UP"])
def test_active_bookings_cannot_overlap(world: World, status: str) -> None:
    insert(world, at(2), at(4))

    with pytest.raises(IntegrityError), transaction.atomic():
        insert(world, at(3), at(5), status)


@pytest.mark.parametrize("status", ["EXPIRED", "CANCELLED", "RETURNED", "CLOSED"])
def test_finished_bookings_do_not_occupy_the_vehicle(world: World, status: str) -> None:
    insert(world, at(2), at(4), status)

    insert(world, at(3), at(5))


def test_the_cleaning_buffer_is_enforced(world: World) -> None:
    insert(world, at(2), at(4))  # occupied until 12:00 on the 4th

    with pytest.raises(IntegrityError), transaction.atomic():
        insert(world, at(4, hour=11), at(6))
    insert(world, at(4, hour=12), at(6))


def test_an_expired_booking_cannot_be_revived_over_another(world: World) -> None:
    old = insert(world, at(2), at(4), "EXPIRED")
    insert(world, at(3), at(5))

    with pytest.raises(IntegrityError), transaction.atomic():
        Booking.objects.filter(pk=old.pk).update(status="HELD")


def test_a_hold_needs_an_expiry_time(world: World) -> None:
    booking = insert(world, at(2), at(4))

    with pytest.raises(IntegrityError), transaction.atomic():
        Booking.objects.filter(pk=booking.pk).update(status="HELD")


# --- cancellation record (FR-08) ------------------------------------------------


def test_a_cancelled_booking_records_when_why_and_the_refund(world: World) -> None:
    booking = insert(world, at(2), at(4))

    for missing in CANCELLED:
        partial = {
            **CANCELLED,
            missing: "" if missing == "cancellation_reason" else None,
        }
        with pytest.raises(IntegrityError), transaction.atomic():
            Booking.objects.filter(pk=booking.pk).update(status="CANCELLED", **partial)
    Booking.objects.filter(pk=booking.pk).update(status="CANCELLED", **CANCELLED)


def test_only_a_cancelled_booking_has_a_cancellation_record(world: World) -> None:
    booking = insert(world, at(2), at(4))

    for field, value in CANCELLED.items():
        with pytest.raises(IntegrityError), transaction.atomic():
            Booking.objects.filter(pk=booking.pk).update(**{field: value})
