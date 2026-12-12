from datetime import timedelta
from io import StringIO
from uuid import UUID, uuid4

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.db import IntegrityError

from renten.rental.bookings import services as booking_services
from renten.rental.bookings.domain import HOLD_TTL, MAX_ACTIVE_HOLDS, InvalidTransition
from renten.rental.bookings.models import Booking
from renten.rental.bookings.services import (
    BookingService,
    HoldExpired,
    NoVehicleAvailable,
    PickupInThePast,
    ReasonRequired,
    RefundChanged,
    TooManyHolds,
)
from renten.rental.bookings.tests.conftest import NOW, World, at, build_world
from renten.rental.customers.services import CustomerBlacklisted
from renten.rental.fleet import services as fleet_services
from renten.rental.fleet.domain import BlockReason, VehicleStatus
from renten.rental.fleet.models import Vehicle
from renten.rental.fleet.services import FleetService, VehicleHasBookings
from renten.rental.pricing.domain.quote import Quote
from renten.rental.pricing.models import PolicySet
from renten.shared.actors import ActorRef
from renten.shared.audit.models import AuditLog
from renten.shared.errors import NotFound
from renten.shared.money import Money
from renten.shared.outbox.models import OutboxEvent
from renten.shared.periods import DateRange
from renten.shared.permissions import (
    BOOKINGS_CREATE,
    BOOKINGS_REFUND,
    BOOKINGS_VIEW,
    ONLINE_GUEST_PERMISSIONS,
    PermissionDenied,
)
from renten.shared.ranges import from_tstzrange
from renten.shared.testing import StaticActor, actor_with

pytestmark = pytest.mark.django_db
PAYMENTS = ActorRef.system("payments")


def events(name: str) -> list[OutboxEvent]:
    return list(OutboxEvent.objects.filter(name=name).order_by("id"))


def counts() -> tuple[int, int, int]:
    return (
        Booking.objects.count(),
        AuditLog.objects.count(),
        OutboxEvent.objects.count(),
    )


# --- holds (FR-05) ----------------------------------------------------------------


def test_a_hold_takes_a_vehicle_for_15_minutes_with_a_price_snapshot(
    world: World,
) -> None:
    request = world.request(at(3), at(5))

    booking = world.bookings.hold(world.owner, request)

    assert booking.status == "HELD"
    assert booking.channel == "WEB"
    assert booking.hold_expires_at == NOW + timedelta(minutes=15)
    assert Quote.from_snapshot(booking.price_snapshot).revenue == Money(10_000_00)
    assert from_tstzrange(booking.buffered_period).end == at(5, hour=12)
    (held,) = events("booking.held")
    assert held.payload["booking_ref"] == booking.ref
    assert held.payload["tenant"] == "default"
    assert AuditLog.objects.filter(action="bookings.held").count() == 1
    assert world.bookings.available_count(world.category.public_id, request.period) == 1


def test_holds_use_each_vehicle_once_then_refuse_without_a_trace(world: World) -> None:
    first = world.bookings.hold(world.owner, world.request(at(3), at(5)))
    other = world.add_customer("01711000002")
    second = world.bookings.hold(world.owner, world.request(at(3), at(5), other))
    third = world.add_customer("01711000003")
    before = counts()

    with pytest.raises(NoVehicleAvailable):
        world.bookings.hold(world.owner, world.request(at(3), at(5), third))

    assert {first.vehicle_id, second.vehicle_id} == {v.pk for v in world.vehicles}
    assert counts() == before


def test_availability_agrees_with_holds(world: World) -> None:
    """Availability is above zero exactly when a hold succeeds."""
    category = world.category.public_id
    world.fleet.block_vehicle(
        world.owner,
        world.vehicles[0].public_id,
        period=DateRange(at(3), at(4)),
        reason=BlockReason.MAINTENANCE,
    )
    world.bookings.book_at_counter(world.owner, world.request(at(6), at(8)))

    scenarios = [
        (at(3, hour=12), at(4)),  # one vehicle blocked
        (at(6), at(7)),  # one vehicle booked
        (at(8, hour=11), at(9)),  # inside the counter booking's buffer
        (at(10), at(11)),
    ]
    phones = (f"0171100{n:04d}" for n in range(100, 200))
    for start, end in scenarios:
        while world.bookings.available_count(category, DateRange(start, end)) > 0:
            customer = world.add_customer(next(phones))
            world.bookings.hold(world.owner, world.request(start, end, customer))
        with pytest.raises(NoVehicleAvailable):
            customer = world.add_customer(next(phones))
            world.bookings.hold(world.owner, world.request(start, end, customer))


def test_blocked_vehicles_are_not_held(world: World) -> None:
    for vehicle in world.vehicles:
        world.fleet.block_vehicle(
            world.owner,
            vehicle.public_id,
            period=DateRange(at(5, hour=11), at(6)),  # inside the buffer only
            reason=BlockReason.MAINTENANCE,
        )

    with pytest.raises(NoVehicleAvailable):
        world.bookings.hold(world.owner, world.request(at(3), at(5)))


def test_blacklisted_customers_cannot_book(world: World) -> None:
    world.customers.blacklist(world.owner, world.customer.public_id, reason="r")
    before = counts()

    with pytest.raises(CustomerBlacklisted):
        world.bookings.hold(world.owner, world.request(at(3), at(5)))
    with pytest.raises(CustomerBlacklisted):
        world.bookings.book_at_counter(world.owner, world.request(at(3), at(5)))
    assert counts() == before


def test_pickup_in_the_past_is_refused(world: World) -> None:
    with pytest.raises(PickupInThePast):
        world.bookings.hold(world.owner, world.request(NOW - timedelta(hours=1), at(3)))


def test_booking_needs_bookings_create_and_leaves_no_trace(world: World) -> None:
    before = counts()

    for book in (world.bookings.hold, world.bookings.book_at_counter):
        with pytest.raises(PermissionDenied):
            book(actor_with(BOOKINGS_VIEW), world.request(at(3), at(5)))

    assert counts() == before


# --- counter bookings (FR-06) and confirmation ----------------------------------------


def test_counter_booking_is_confirmed_at_once(world: World) -> None:
    booking = world.bookings.book_at_counter(world.owner, world.request(at(3), at(5)))

    assert (booking.status, booking.channel, booking.hold_expires_at) == (
        "CONFIRMED",
        "COUNTER",
        None,
    )
    (confirmed,) = events("booking.confirmed")
    assert confirmed.payload["total_paisa"] == 20_000_00  # 2 days + deposit
    assert confirmed.payload["deposit_paisa"] == 10_000_00
    assert confirmed.payload["channel"] == "COUNTER"


def test_payment_confirms_a_hold(world: World) -> None:
    booking = world.bookings.hold(world.owner, world.request(at(3), at(5)))
    world.clock.advance(timedelta(minutes=14))

    world.bookings.confirm_hold(booking.public_id, by=PAYMENTS)

    booking.refresh_from_db()
    assert booking.status == "CONFIRMED"
    assert len(events("booking.confirmed")) == 1
    entry = AuditLog.objects.get(action="bookings.transition")
    assert (entry.actor_id, entry.before, entry.after) == (
        "payments",
        {"status": "HELD"},
        {"status": "CONFIRMED"},
    )
    with pytest.raises(InvalidTransition):
        world.bookings.confirm_hold(booking.public_id, by=PAYMENTS)


def test_a_lapsed_hold_cannot_be_confirmed(world: World) -> None:
    booking = world.bookings.hold(world.owner, world.request(at(3), at(5)))
    world.clock.advance(timedelta(minutes=15))

    with pytest.raises(HoldExpired):
        world.bookings.confirm_hold(booking.public_id, by=PAYMENTS)


# --- expiry ---------------------------------------------------------------------


def test_expired_holds_free_the_vehicle(world: World) -> None:
    request = world.request(at(3), at(5))
    booking = world.bookings.hold(world.owner, request)
    world.clock.advance(timedelta(minutes=14, seconds=59))
    assert world.bookings.expire_due_holds() == 0

    world.clock.advance(timedelta(seconds=1))
    assert world.bookings.expire_due_holds() == 1
    assert world.bookings.expire_due_holds() == 0

    booking.refresh_from_db()
    assert booking.status == "EXPIRED"
    assert len(events("booking.expired")) == 1
    assert AuditLog.objects.filter(actor_id="expire_hold").count() == 1
    assert world.bookings.available_count(world.category.public_id, request.period) == 2


def test_a_lapsed_hold_is_free_before_the_sweep_and_a_new_hold_expires_it(
    world: World,
) -> None:
    request = world.request(at(3), at(5))
    held = [world.bookings.hold(world.owner, request) for _ in world.vehicles]
    world.clock.advance(timedelta(minutes=20))

    assert world.bookings.available_count(world.category.public_id, request.period) == 2
    new = world.bookings.hold(world.owner, request)

    assert new.status == "HELD"
    assert Booking.objects.get(pk=held[0].pk).status == "EXPIRED"


def test_expire_holds_command(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    from renten.rental.bookings.management.commands import expire_holds

    booking = world.bookings.hold(world.owner, world.request(at(3), at(5)))
    world.clock.advance(timedelta(minutes=15))
    monkeypatch.setattr(expire_holds, "SystemClock", lambda: world.clock)
    out = StringIO()

    call_command("expire_holds", stdout=out)

    assert out.getvalue().strip() == "expired 1 hold(s)"
    booking.refresh_from_db()
    assert booking.status == "EXPIRED"


# --- fleet asks bookings (real app wiring) -------------------------------------------


def test_fleet_refuses_a_block_over_an_active_booking(world: World) -> None:
    booking = world.bookings.book_at_counter(world.owner, world.request(at(3), at(5)))
    vehicle = next(v for v in world.vehicles if v.pk == booking.vehicle_id)

    with pytest.raises(VehicleHasBookings):
        world.fleet.block_vehicle(
            world.owner,
            vehicle.public_id,
            period=DateRange(at(5, hour=11), at(6)),  # inside the cleaning buffer
            reason=BlockReason.MAINTENANCE,
        )
    world.fleet.block_vehicle(
        world.owner,
        vehicle.public_id,
        period=DateRange(at(5, hour=12), at(6)),
        reason=BlockReason.MAINTENANCE,
    )


def test_fleet_refuses_to_retire_a_vehicle_with_upcoming_bookings(world: World) -> None:
    booking = world.bookings.hold(world.owner, world.request(at(3), at(5)))
    vehicle = next(v for v in world.vehicles if v.pk == booking.vehicle_id)

    with pytest.raises(VehicleHasBookings):
        world.fleet.change_vehicle_status(
            world.owner, vehicle.public_id, VehicleStatus.RETIRED
        )

    world.clock.advance(timedelta(minutes=15))
    world.bookings.expire_due_holds()
    world.fleet.change_vehicle_status(
        world.owner, vehicle.public_id, VehicleStatus.RETIRED
    )


# --- races the candidate list cannot see -----------------------------------------


class StaleFleet(FleetService):
    """Returns every vehicle, as a candidate list read just before a block
    or status change committed would."""

    def unblocked_vehicle_ids(self, category_id: UUID, period: DateRange) -> list[UUID]:
        return [v.public_id for v in Vehicle.objects.order_by("id")]


def test_the_vehicle_is_rechecked_under_its_lock(world: World) -> None:
    blocked, in_service = world.vehicles
    world.fleet.block_vehicle(
        world.owner,
        blocked.public_id,
        period=DateRange(at(3), at(4)),
        reason=BlockReason.MAINTENANCE,
    )
    world.fleet.change_vehicle_status(
        world.owner, in_service.public_id, VehicleStatus.IN_SERVICE
    )
    stale = BookingService(world.clock, world.bookings.pricing, StaleFleet(world.clock))

    with pytest.raises(NoVehicleAvailable):
        stale.hold(world.owner, world.request(at(3), at(5)))
    assert not Booking.objects.exists()


def test_fleet_refuses_changes_when_no_booking_check_is_registered(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fleet_services, "_booking_check", None)
    vehicle = world.vehicles[0].public_id

    with pytest.raises(ImproperlyConfigured):
        world.fleet.block_vehicle(
            world.owner,
            vehicle,
            period=DateRange(at(3), at(4)),
            reason=BlockReason.MANUAL,
        )
    with pytest.raises(ImproperlyConfigured):
        world.fleet.change_vehicle_status(world.owner, vehicle, VehicleStatus.RETIRED)


def test_a_reference_collision_retries_with_a_new_ref(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = world.bookings.book_at_counter(world.owner, world.request(at(3), at(5)))
    refs = iter([first.ref, "BK-FRESHREF"])
    monkeypatch.setattr(booking_services, "new_booking_ref", lambda: next(refs))

    second = world.bookings.book_at_counter(world.owner, world.request(at(3), at(5)))

    assert second.ref == "BK-FRESHREF"


def test_other_integrity_errors_are_not_mistaken_for_a_lost_race(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(**kwargs: object) -> None:
        raise IntegrityError("something else")

    monkeypatch.setattr(Booking.objects, "create", broken)

    with pytest.raises(IntegrityError):
        world.bookings.hold(world.owner, world.request(at(3), at(5)))


# --- cancellation (FR-08) ----------------------------------------------------------

MANAGER = actor_with(BOOKINGS_VIEW, BOOKINGS_REFUND)
DESIGN_RULES = [
    {"hours_before": 48, "refund_pct": 100},
    {"hours_before": 24, "refund_pct": 50},
]


def test_fr08_acceptance_cancel_30_hours_before_refunds_half_and_the_deposit(
    db: None,
) -> None:
    world = build_world(rules=DESIGN_RULES)
    booking = world.bookings.book_at_counter(world.owner, world.request(at(3), at(5)))
    world.clock.advance(at(3) - timedelta(hours=30) - NOW)

    preview = world.bookings.cancellation_preview(MANAGER, booking.public_id)
    cancelled = world.bookings.cancel(
        MANAGER,
        booking.public_id,
        reason="customer changed plans",
        expected_refund=preview.total,
    )

    # rental 2 days x 5,000 = 10,000: half back, plus the full 10,000 deposit
    assert preview.rental_refund == Money(5_000_00)
    assert preview.total == Money(15_000_00)
    cancelled.refresh_from_db()
    assert cancelled.status == "CANCELLED"
    assert cancelled.cancelled_at == world.clock.now()
    assert cancelled.cancellation_reason == "customer changed plans"
    assert cancelled.cancellation == preview.to_record()
    (event,) = events("booking.cancelled")
    assert event.payload["refund_paisa"] == 15_000_00
    assert event.payload["deposit_refund_paisa"] == 10_000_00
    assert event.payload["booking_ref"] == booking.ref
    entry = AuditLog.objects.get(action="bookings.transition")
    assert entry.before == {"status": "CONFIRMED"}
    assert entry.after is not None
    assert entry.after["status"] == "CANCELLED"
    assert entry.after["reason"] == "customer changed plans"
    assert entry.after["total_refund_paisa"] == 15_000_00


def test_cancelling_frees_the_vehicle_for_bookings_and_fleet(world: World) -> None:
    request = world.request(at(3), at(5))
    first = world.bookings.book_at_counter(world.owner, request)
    world.bookings.book_at_counter(world.owner, request)
    assert world.bookings.available_count(world.category.public_id, request.period) == 0
    vehicle = next(v for v in world.vehicles if v.pk == first.vehicle_id)

    world.bookings.cancel(MANAGER, first.public_id, reason="duplicate entry")

    assert world.bookings.available_count(world.category.public_id, request.period) == 1
    world.fleet.block_vehicle(
        world.owner,
        vehicle.public_id,
        period=DateRange(at(3), at(4)),
        reason=BlockReason.MAINTENANCE,
    )
    world.fleet.change_vehicle_status(
        world.owner, vehicle.public_id, VehicleStatus.RETIRED
    )


def test_previewing_changes_nothing(world: World) -> None:
    booking = world.bookings.book_at_counter(world.owner, world.request(at(3), at(5)))
    before = counts()

    world.bookings.cancellation_preview(actor_with(BOOKINGS_VIEW), booking.public_id)

    booking.refresh_from_db()
    assert booking.status == "CONFIRMED"
    assert counts() == before


def test_a_refund_that_moved_since_the_preview_is_refused(world: World) -> None:
    booking = world.bookings.book_at_counter(world.owner, world.request(at(3), at(5)))
    world.clock.advance(at(3) - timedelta(hours=48) - NOW)
    shown = world.bookings.cancellation_preview(MANAGER, booking.public_id)
    world.clock.advance(timedelta(seconds=1))  # now under the 48 h step
    before = counts()

    with pytest.raises(RefundChanged):
        world.bookings.cancel(
            MANAGER, booking.public_id, reason="asked", expected_refund=shown.total
        )
    assert counts() == before
    booking.refresh_from_db()
    assert booking.status == "CONFIRMED"


def test_a_no_show_can_be_cancelled_and_gets_only_the_deposit(world: World) -> None:
    booking = world.bookings.book_at_counter(world.owner, world.request(at(3), at(5)))
    world.clock.advance(at(3, hour=13) - NOW)

    world.bookings.cancel(MANAGER, booking.public_id, reason="no-show")

    (event,) = events("booking.cancelled")
    assert event.payload["refund_paisa"] == event.payload["deposit_refund_paisa"]


def test_cancelling_needs_bookings_refund_and_leaves_no_trace(world: World) -> None:
    booking = world.bookings.book_at_counter(world.owner, world.request(at(3), at(5)))
    before = counts()

    with pytest.raises(PermissionDenied):
        world.bookings.cancel(
            actor_with(BOOKINGS_VIEW, BOOKINGS_CREATE), booking.public_id, reason="x"
        )
    with pytest.raises(PermissionDenied):
        world.bookings.cancellation_preview(actor_with(), booking.public_id)
    assert counts() == before


@pytest.mark.parametrize("reason", ["", "   ", "x" * 501])
def test_a_cancellation_needs_a_short_reason(world: World, reason: str) -> None:
    booking = world.bookings.book_at_counter(world.owner, world.request(at(3), at(5)))

    with pytest.raises(ReasonRequired):
        world.bookings.cancel(MANAGER, booking.public_id, reason=reason)


def test_only_confirmed_bookings_can_be_cancelled(world: World) -> None:
    held = world.bookings.hold(world.owner, world.request(at(3), at(5)))
    confirmed = world.bookings.book_at_counter(world.owner, world.request(at(3), at(5)))
    world.bookings.cancel(MANAGER, confirmed.public_id, reason="asked")

    for booking in (held, confirmed):
        with pytest.raises(InvalidTransition):
            world.bookings.cancellation_preview(MANAGER, booking.public_id)
        with pytest.raises(InvalidTransition):
            world.bookings.cancel(MANAGER, booking.public_id, reason="again")
    assert len(events("booking.cancelled")) == 1


def test_cancelling_an_unknown_booking_is_not_found(world: World) -> None:
    with pytest.raises(NotFound):
        world.bookings.cancel(MANAGER, uuid4(), reason="x")
    with pytest.raises(NotFound):
        world.bookings.cancellation_preview(MANAGER, uuid4())


def test_the_refund_uses_the_policy_at_booking_time(world: World) -> None:
    booking = world.bookings.book_at_counter(world.owner, world.request(at(3), at(5)))
    snapshot = dict(booking.price_snapshot)
    # Later policy edits change PolicySet rows, never this snapshot.
    PolicySet.objects.update(
        cancellation_rules=[{"hours_before": 0, "refund_pct": 0}], deposit_paisa=0
    )

    preview = world.bookings.cancellation_preview(MANAGER, booking.public_id)

    assert booking.price_snapshot == snapshot
    assert preview.rental_refund == Money(10_000_00)  # 48 h / 100 % still applies
    assert preview.deposit_refund == Money(10_000_00)


def test_one_customer_may_hold_only_a_few_cars_at_once(world: World) -> None:
    for day in range(3, 3 + MAX_ACTIVE_HOLDS):
        world.bookings.hold(world.owner, world.request(at(day), at(day, hour=20)))
    with pytest.raises(TooManyHolds):
        world.bookings.hold(world.owner, world.request(at(9), at(10)))


def test_a_lapsed_hold_does_not_count_towards_the_limit(world: World) -> None:
    for day in range(3, 3 + MAX_ACTIVE_HOLDS):
        world.bookings.hold(world.owner, world.request(at(day), at(day, hour=20)))
    world.clock.advance(HOLD_TTL)
    world.bookings.hold(world.owner, world.request(at(9), at(10)))


def test_a_guest_may_hold_but_not_book_at_the_counter(world: World) -> None:
    guest = StaticActor(ONLINE_GUEST_PERMISSIONS)
    world.bookings.hold(guest, world.request(at(3), at(5)))
    with pytest.raises(PermissionDenied):
        world.bookings.book_at_counter(guest, world.request(at(6), at(8)))
