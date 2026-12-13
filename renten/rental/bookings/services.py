"""Booking use cases: availability (FR-02), holds (FR-05), counter bookings
(FR-06), confirmation, expiry and cancellation (FR-08).

The exclusion constraint is the guarantee against double booking; the
service only chooses which vehicle to try next. Every status change goes
through ``_transition``: state machine check, audit entry, outbox event.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID, uuid4

from django.db import IntegrityError, transaction
from django.db.models import Q, QuerySet

from renten.rental.bookings.domain import (
    ACTIVE_STATUSES,
    HOLD_TTL,
    MAX_ACTIVE_HOLDS,
    BookingStatus,
    CancellationRefund,
    Channel,
    buffered,
    cancellation_refund,
    check_transition,
    new_booking_ref,
)
from renten.rental.bookings.events import (
    BookingCancelledV1,
    BookingConfirmedV1,
    BookingExpiredV1,
    BookingHeldV1,
)
from renten.rental.bookings.models import NO_OVERLAP, Booking
from renten.rental.customers.services import check_may_book
from renten.rental.fleet.services import (
    FleetService,
    category_pk,
    lock_unblocked_vehicle,
)
from renten.rental.pricing.domain.quote import Quote
from renten.rental.pricing.domain.terms import ExtraLine, QuoteRequest, ServiceKind
from renten.rental.pricing.services import PricingService
from renten.shared.actors import ActorRef
from renten.shared.audit.services import record_audit
from renten.shared.clock import Clock
from renten.shared.errors import DomainError, NotFound
from renten.shared.money import Money
from renten.shared.outbox.services import publish
from renten.shared.periods import DateRange
from renten.shared.permissions import (
    BOOKINGS_CREATE,
    BOOKINGS_HOLD_ONLINE,
    BOOKINGS_REFUND,
    BOOKINGS_VIEW,
    Actor,
    authorize,
)
from renten.shared.ranges import from_tstzrange, to_tstzrange
from renten.shared.tenancy import current_tenant

EXPIRY_JOB = ActorRef.system("expire_hold")
_REF_ATTEMPTS = 3


class NoVehicleAvailable(DomainError):
    pass


class TooManyHolds(DomainError):
    """The customer already has ``MAX_ACTIVE_HOLDS`` unpaid holds."""


class PickupInThePast(DomainError):
    pass


class HoldExpired(DomainError):
    pass


class RefundChanged(DomainError):
    """The refund differs from the one shown to the customer, for example
    because a policy step passed between the preview and the cancellation."""


class ReasonRequired(DomainError):
    pass


MAX_REASON_LENGTH = 500


class PaidOutcome(StrEnum):
    """What a verified payment did to its booking (``confirm_paid``)."""

    CONFIRMED = "CONFIRMED"  # paid within the hold
    CONFIRMED_LATE = "CONFIRMED_LATE"  # paid after the hold lapsed, car still free
    ALREADY_CONFIRMED = "ALREADY_CONFIRMED"  # confirmed before this payment
    NOT_CONFIRMABLE = "NOT_CONFIRMABLE"  # car taken or booking cancelled


@dataclass(frozen=True, slots=True)
class PayableBooking:
    """What the payments context needs to charge for a booking."""

    public_id: UUID
    ref: str
    status: BookingStatus
    hold_expires_at: datetime | None
    payable: Money  # rental, driver, extras and deposit
    customer_name: str
    customer_phone: str
    customer_email: str


def booking_pk(booking_id: UUID) -> int:
    """For contexts that keep a foreign key to a booking."""
    found = Booking.objects.filter(public_id=booking_id).values_list("pk", flat=True)
    pk = found.first()
    if pk is None:
        raise NotFound(f"Booking {booking_id}")
    return pk


def payable_booking(booking_id: UUID) -> PayableBooking:
    """For the payments context: the booking's amount and customer contact.
    Authorization is the caller's."""
    booking = (
        Booking.objects.select_related("customer").filter(public_id=booking_id).first()
    )
    if booking is None:
        raise NotFound(f"Booking {booking_id}")
    return PayableBooking(
        public_id=booking.public_id,
        ref=booking.ref,
        status=BookingStatus(booking.status),
        hold_expires_at=booking.hold_expires_at,
        payable=Quote.from_snapshot(booking.price_snapshot).payable,
        customer_name=booking.customer.name,
        customer_phone=booking.customer.phone,
        customer_email=booking.customer.email,
    )


@dataclass(frozen=True, slots=True)
class BookingNotice:
    """What the customer is told about their booking: the confirmation email
    and the booking page reached from it. Read through ``booking_notice``."""

    public_id: UUID
    ref: str
    status: BookingStatus
    category_name: str
    quote: Quote
    customer_name: str
    customer_email: str
    customer_language: str


def _notice(booking: Booking) -> BookingNotice:
    return BookingNotice(
        public_id=booking.public_id,
        ref=booking.ref,
        status=BookingStatus(booking.status),
        category_name=booking.category.name,
        quote=Quote.from_snapshot(booking.price_snapshot),
        customer_name=booking.customer.name,
        customer_email=booking.customer.email,
        customer_language=booking.customer.preferred_language,
    )


def bookings_for_email(email: str) -> list[BookingNotice]:
    """My bookings: every booking of the customers with this email, latest
    pickup first. Authorization is the caller's (a signed link sent to that
    address)."""
    found = (
        Booking.objects.select_related("customer", "category")
        .filter(customer__email__iexact=email.strip())
        .order_by("-period")
    )
    return [_notice(booking) for booking in found]


def booking_notice(booking_id: UUID) -> BookingNotice:
    """For notifications and the customer site. Authorization is the
    caller's: a signed link (``bookings.links``) or a system event."""
    booking = (
        Booking.objects.select_related("customer", "category")
        .filter(public_id=booking_id)
        .first()
    )
    if booking is None:
        raise NotFound(f"Booking {booking_id}")
    return _notice(booking)


@dataclass(frozen=True, slots=True)
class BookingRequest:
    customer_id: UUID
    category_id: UUID
    period: DateRange
    service: ServiceKind = ServiceKind.SELF_DRIVE
    extras: tuple[ExtraLine, ...] = ()


def _constraint_name(error: IntegrityError) -> str | None:
    diag = getattr(error.__cause__, "diag", None)
    return getattr(diag, "constraint_name", None)


def _occupying(now: datetime) -> Q:
    """Bookings that hold their vehicle at ``now``: active, and not a hold
    whose time has run out (a lapsed hold is free even before the sweep)."""
    return Q(status__in=ACTIVE_STATUSES) & ~Q(
        status=BookingStatus.HELD, hold_expires_at__lte=now
    )


class BookingService:
    def __init__(
        self,
        clock: Clock,
        pricing: PricingService | None = None,
        fleet: FleetService | None = None,
    ) -> None:
        self.clock = clock
        self.pricing = pricing or PricingService(clock)
        self.fleet = fleet or FleetService(clock)

    # --- availability (FR-02) -------------------------------------------------

    def free_vehicle_ids(self, category_id: UUID, period: DateRange) -> list[UUID]:
        """Vehicles of the category free for ``period`` plus its cleaning
        buffer: active, unblocked and not occupied by a booking."""
        window = buffered(period)
        candidates = self.fleet.unblocked_vehicle_ids(category_id, window)
        taken = set(
            Booking.objects.filter(
                _occupying(self.clock.now()),
                vehicle__public_id__in=candidates,
                buffered_period__overlap=to_tstzrange(window),
            ).values_list("vehicle__public_id", flat=True)
        )
        return [vehicle for vehicle in candidates if vehicle not in taken]

    def available_count(self, category_id: UUID, period: DateRange) -> int:
        return len(self.free_vehicle_ids(category_id, period))

    # --- creating bookings ------------------------------------------------------

    def hold(self, actor: Actor, request: BookingRequest) -> Booking:
        """Hold a vehicle for ``HOLD_TTL`` until payment confirms it (FR-05).

        Staff call this for a payment link, and guests on the public site
        for checkout; both need ``bookings.hold_online``. A customer may have
        at most ``MAX_ACTIVE_HOLDS`` unpaid holds at once.
        """
        authorize(actor, BOOKINGS_HOLD_ONLINE)
        return self._book(actor, request, Channel.WEB, BookingStatus.HELD)

    def book_at_counter(self, actor: Actor, request: BookingRequest) -> Booking:
        """A staff booking paid in cash or later: confirmed at once (FR-06)."""
        authorize(actor, BOOKINGS_CREATE)
        return self._book(actor, request, Channel.COUNTER, BookingStatus.CONFIRMED)

    @transaction.atomic
    def _book(
        self,
        actor: Actor,
        request: BookingRequest,
        channel: Channel,
        status: BookingStatus,
    ) -> Booking:
        now = self.clock.now()
        if request.period.start < now:
            raise PickupInThePast("pickup must be in the future")
        customer = check_may_book(request.customer_id)
        if status is BookingStatus.HELD and (
            Booking.objects.filter(
                customer_id=customer,
                status=BookingStatus.HELD,
                hold_expires_at__gt=now,
            ).count()
            >= MAX_ACTIVE_HOLDS
        ):
            raise TooManyHolds("too many unpaid holds; pay or wait for one to end")
        category = category_pk(request.category_id)
        quote = self.pricing.quote(
            QuoteRequest(
                request.category_id, request.period, request.service, request.extras
            )
        )
        window = buffered(request.period)
        self._expire_lapsed_holds(request.category_id, window)
        for vehicle_id in self.free_vehicle_ids(request.category_id, request.period):
            booking = self._try_vehicle(
                vehicle_id, window, request, quote, customer, category, channel, status
            )
            if booking is not None:
                break
        else:
            raise NoVehicleAvailable("no vehicle in this category is free then")

        record_audit(
            actor=actor.ref,
            action=f"bookings.{status.lower()}",
            target_type="bookings.booking",
            target_id=str(booking.public_id),
            after={"status": status, "channel": channel},
            clock=self.clock,
        )
        if status is BookingStatus.HELD:
            assert booking.hold_expires_at is not None
            publish(
                BookingHeldV1(
                    uuid4(),
                    now,
                    current_tenant(),
                    booking.public_id,
                    booking.ref,
                    booking.hold_expires_at,
                )
            )
        else:
            publish(self._confirmed_event(booking, quote))
        return booking

    def _try_vehicle(
        self,
        vehicle_id: UUID,
        window: DateRange,
        request: BookingRequest,
        quote: Quote,
        customer: int,
        category: int,
        channel: Channel,
        status: BookingStatus,
    ) -> Booking | None:
        """Insert in a savepoint. ``None`` means this vehicle was taken or
        blocked meanwhile; any other integrity error propagates."""
        now = self.clock.now()
        for _ in range(_REF_ATTEMPTS):
            try:
                with transaction.atomic():
                    vehicle = lock_unblocked_vehicle(vehicle_id, window, category)
                    if vehicle is None:
                        return None
                    return Booking.objects.create(
                        ref=new_booking_ref(),
                        customer_id=customer,
                        category_id=category,
                        vehicle_id=vehicle,
                        period=to_tstzrange(request.period),
                        buffered_period=to_tstzrange(window),
                        service=request.service,
                        channel=channel,
                        status=status,
                        hold_expires_at=(
                            now + HOLD_TTL if status is BookingStatus.HELD else None
                        ),
                        price_snapshot=quote.to_snapshot(),
                        created_at=now,
                    )
            except IntegrityError as error:
                if _constraint_name(error) == NO_OVERLAP:
                    return None  # lost the race for this vehicle
                if "ref" not in (_constraint_name(error) or ""):
                    raise
                # A reference collision: try a new one.
        raise RuntimeError("could not generate a unique booking reference")

    # --- status changes ---------------------------------------------------------

    @transaction.atomic
    def confirm_hold(self, booking_id: UUID, *, by: ActorRef) -> Booking:
        """HELD -> CONFIRMED after a verified payment. Called by the payments
        context (``by`` is its system actor); a lapsed hold is refused, and
        late payments are the payments context's decision."""
        booking = self._locked(booking_id)
        if (
            booking.status == BookingStatus.HELD
            and booking.hold_expires_at is not None
            and booking.hold_expires_at <= self.clock.now()
        ):
            raise HoldExpired("the hold ran out before payment")
        self._transition(booking, BookingStatus.CONFIRMED, by)
        publish(
            self._confirmed_event(booking, Quote.from_snapshot(booking.price_snapshot))
        )
        return booking

    @transaction.atomic
    def confirm_paid(self, booking_id: UUID, *, by: ActorRef) -> PaidOutcome:
        """Confirm a booking after the payments context verified its payment.

        A hold confirms even if it lapsed a moment ago, since it still holds
        the car. An expired booking confirms only if its car is still free
        and unblocked; otherwise the payment needs a refund, which is the
        caller's to record. Repeating the call changes nothing.
        """
        booking = self._locked(booking_id)
        status = BookingStatus(booking.status)
        if status in (
            BookingStatus.CONFIRMED,
            BookingStatus.PICKED_UP,
            BookingStatus.RETURNED,
            BookingStatus.CLOSED,
        ):
            return PaidOutcome.ALREADY_CONFIRMED
        if status is BookingStatus.HELD:
            assert booking.hold_expires_at is not None
            late = booking.hold_expires_at <= self.clock.now()
            self._confirm_paid(booking, by, late=late)
            return PaidOutcome.CONFIRMED_LATE if late else PaidOutcome.CONFIRMED
        if status is BookingStatus.EXPIRED and self._reclaim(booking, by):
            return PaidOutcome.CONFIRMED_LATE
        return PaidOutcome.NOT_CONFIRMABLE

    def _reclaim(self, booking: Booking, by: ActorRef) -> bool:
        """EXPIRED -> CONFIRMED if the car is still free; in a savepoint, so a
        lost race leaves the booking expired."""
        window = from_tstzrange(booking.buffered_period)
        try:
            with transaction.atomic():
                vehicle = lock_unblocked_vehicle(
                    booking.vehicle.public_id, window, booking.category_id
                )
                if vehicle is None:
                    return False
                self._confirm_paid(booking, by, late=True)
        except IntegrityError as error:
            if _constraint_name(error) != NO_OVERLAP:
                raise
            booking.status = BookingStatus.EXPIRED
            return False
        return True

    def _confirm_paid(self, booking: Booking, by: ActorRef, *, late: bool) -> None:
        self._transition(
            booking, BookingStatus.CONFIRMED, by, details={"late_payment": late}
        )
        publish(
            self._confirmed_event(booking, Quote.from_snapshot(booking.price_snapshot))
        )

    # --- cancellation (FR-08) ---------------------------------------------------

    def cancellation_preview(
        self, actor: Actor, booking_id: UUID
    ) -> CancellationRefund:
        """The refund cancelling now would give, to show before confirming.
        Changes nothing."""
        authorize(actor, BOOKINGS_VIEW)
        booking = Booking.objects.filter(public_id=booking_id).first()
        if booking is None:
            raise NotFound(f"Booking {booking_id}")
        check_transition(BookingStatus(booking.status), BookingStatus.CANCELLED)
        return self._refund(booking)

    @transaction.atomic
    def cancel(
        self,
        actor: Actor,
        booking_id: UUID,
        *,
        reason: str,
        expected_refund: Money | None = None,
    ) -> Booking:
        """CONFIRMED -> CANCELLED with the refund the booking's policy
        snapshot gives; the vehicle is free again at once.

        Pass ``expected_refund`` (the preview's ``total``) to refuse with
        ``RefundChanged`` if the amount moved since it was shown. Needs
        ``bookings.refund``. Paying the refund is the payments context's job,
        on ``booking.cancelled``.
        """
        authorize(actor, BOOKINGS_REFUND)
        reason = reason.strip()
        if not reason:
            raise ReasonRequired("say why the booking is cancelled")
        if len(reason) > MAX_REASON_LENGTH:
            raise ReasonRequired(f"keep the reason under {MAX_REASON_LENGTH} chars")
        booking = self._locked(booking_id)
        check_transition(BookingStatus(booking.status), BookingStatus.CANCELLED)
        refund = self._refund(booking)
        if expected_refund is not None and refund.total != expected_refund:
            raise RefundChanged(
                f"refund is now {refund.total.paisa} paisa, "
                f"not {expected_refund.paisa}"
            )
        record = refund.to_record()
        booking.cancelled_at = refund.cancelled_at
        booking.cancellation_reason = reason
        booking.cancellation = record
        self._transition(
            booking,
            BookingStatus.CANCELLED,
            actor.ref,
            also=("cancelled_at", "cancellation_reason", "cancellation"),
            details={"reason": reason, **record},
        )
        publish(
            BookingCancelledV1(
                uuid4(),
                refund.cancelled_at,
                current_tenant(),
                booking.public_id,
                booking.ref,
                refund.total.paisa,
                refund.deposit_refund.paisa,
            )
        )
        return booking

    def _refund(self, booking: Booking) -> CancellationRefund:
        quote = Quote.from_snapshot(booking.price_snapshot)
        return cancellation_refund(quote, self.clock.now())

    # --- expiry -------------------------------------------------------------------

    def expire_due_holds(self, limit: int = 500) -> int:
        """Expire lapsed holds, one booking per transaction, oldest first.
        Safe to run from several workers at once (SKIP LOCKED)."""
        expired = 0
        for _ in range(limit):
            with transaction.atomic():
                booking = (
                    self._lapsed_holds(Booking.objects.all())
                    .order_by("hold_expires_at", "id")
                    .first()
                )
                if booking is None:
                    break
                self._expire(booking)
                expired += 1
        return expired

    def _expire_lapsed_holds(self, category_id: UUID, window: DateRange) -> None:
        lapsed = self._lapsed_holds(
            Booking.objects.filter(
                category__public_id=category_id,
                buffered_period__overlap=to_tstzrange(window),
            )
        )
        for booking in lapsed:
            self._expire(booking)

    def _lapsed_holds(self, bookings: QuerySet[Booking]) -> QuerySet[Booking]:
        return bookings.select_for_update(skip_locked=True).filter(
            status=BookingStatus.HELD, hold_expires_at__lte=self.clock.now()
        )

    def _expire(self, booking: Booking) -> None:
        self._transition(booking, BookingStatus.EXPIRED, EXPIRY_JOB)
        publish(
            BookingExpiredV1(
                uuid4(),
                self.clock.now(),
                current_tenant(),
                booking.public_id,
                booking.ref,
            )
        )

    def _locked(self, booking_id: UUID) -> Booking:
        booking = Booking.objects.select_for_update().filter(public_id=booking_id)
        found = booking.first()
        if found is None:
            raise NotFound(f"Booking {booking_id}")
        return found

    def _transition(
        self,
        booking: Booking,
        new: BookingStatus,
        by: ActorRef,
        *,
        also: tuple[str, ...] = (),
        details: Mapping[str, Any] | None = None,
    ) -> None:
        """Change the status, saving ``also`` (fields the caller set) in the
        same update; ``details`` go into the audit entry."""
        old = BookingStatus(booking.status)
        check_transition(old, new)
        booking.status = new
        booking.save(update_fields=["status", *also])
        record_audit(
            actor=by,
            action="bookings.transition",
            target_type="bookings.booking",
            target_id=str(booking.public_id),
            before={"status": old},
            after={"status": new, **(details or {})},
            clock=self.clock,
        )

    def _confirmed_event(self, booking: Booking, quote: Quote) -> BookingConfirmedV1:
        return BookingConfirmedV1(
            uuid4(),
            self.clock.now(),
            current_tenant(),
            booking.public_id,
            booking.ref,
            booking.channel,
            quote.period.start,
            quote.period.end,
            quote.payable.paisa,
            quote.deposit.paisa,
        )


class FleetBookingCheck:
    """Registered with fleet at startup (see ``BookingsConfig.ready``)."""

    def overlaps(self, vehicle_pk: int, period: DateRange) -> bool:
        return Booking.objects.filter(
            vehicle_id=vehicle_pk,
            status__in=ACTIVE_STATUSES,
            buffered_period__overlap=to_tstzrange(period),
        ).exists()

    def has_upcoming(self, vehicle_pk: int, after: datetime) -> bool:
        return Booking.objects.filter(
            vehicle_id=vehicle_pk,
            status__in=ACTIVE_STATUSES,
            period__endswith__gt=after,
        ).exists()
