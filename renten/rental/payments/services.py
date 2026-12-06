"""Payment use cases: start an online checkout for a held booking, settle it
from the gateway's verification, and reconcile payments whose result never
came back (FR-05).

Rules (renten-payments skill):
- A redirect or callback is only a hint. ``settle`` asks the gateway.
- No network call runs inside a database transaction.
- Payment, booking and outbox change in one transaction; repeating a settle
  changes nothing (the payment row is locked and checked first).
- A late payment confirms the booking if its car is still free; otherwise the
  payment becomes ``REFUND_DUE`` for staff to refund by hand (owner decision
  2026-12-06; EPS has no refund API).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID, uuid4

from django.db import IntegrityError, transaction

from renten.rental.bookings.domain import BookingStatus
from renten.rental.bookings.services import (
    BookingService,
    PaidOutcome,
    booking_pk,
    payable_booking,
)
from renten.rental.payments import adapters
from renten.rental.payments.domain import (
    Checkout,
    CheckoutRequest,
    GatewayError,
    GatewayStatus,
    PaymentStatus,
    RefundReason,
    ReturnUrls,
    Verdict,
    charge_amount,
    check_transition,
    judge,
    new_merchant_txn_id,
)
from renten.rental.payments.events import PaymentRefundDueV1, PaymentSucceededV1
from renten.rental.payments.models import GatewayAccount, Payment
from renten.shared.actors import ActorRef
from renten.shared.audit.services import record_audit
from renten.shared.clock import Clock
from renten.shared.errors import DomainError, NotFound
from renten.shared.money import Money
from renten.shared.outbox.services import publish
from renten.shared.permissions import (
    BOOKINGS_VIEW,
    PAYMENTS_COLLECT,
    Actor,
    authorize,
)
from renten.shared.secrets import seal, unseal
from renten.shared.tenancy import current_tenant

logger = logging.getLogger(__name__)

PAYMENTS_ACTOR = ActorRef.system("payments")
# Reconciliation leaves fresh checkouts to the customer's own return first.
RECONCILE_AFTER = timedelta(minutes=2)
# A checkout nobody paid for this long is given up on, unless the gateway
# says it was paid.
ABANDON_AFTER = timedelta(hours=24)


class NotPayable(DomainError):
    """Only a held booking whose hold is still running can be paid online."""


class NoGatewayConfigured(DomainError):
    """The company has no active payment gateway: counter payments only."""


@dataclass(frozen=True, slots=True)
class PaymentRow:
    public_id: UUID
    booking_id: UUID
    booking_ref: str
    gateway: str
    amount: Money
    status: PaymentStatus
    method: str
    redirect_url: str
    refund_reason: str
    created_at: datetime
    settled_at: datetime | None


GatewayFor = Callable[[GatewayAccount], Checkout]


def _real_gateway(account: GatewayAccount) -> Checkout:
    return adapters.build_gateway(
        account.gateway, unseal(account.sealed_credentials), live=account.is_live
    )


class PaymentService:
    def __init__(
        self,
        clock: Clock,
        bookings: BookingService | None = None,
        gateway_for: GatewayFor | None = None,
    ) -> None:
        self.clock = clock
        self.bookings = bookings or BookingService(clock)
        self.gateway_for = gateway_for or _real_gateway

    # --- configuration ----------------------------------------------------------------

    @transaction.atomic
    def configure_gateway(
        self,
        code: str,
        credentials: dict[str, str],
        *,
        live: bool,
        by: ActorRef,
    ) -> GatewayAccount:
        """Store (or replace) the company's merchant credentials, sealed.
        The audit entry names the gateway and mode, never the values."""
        required, optional = adapters.credential_fields(code)
        missing = [name for name in required if not credentials.get(name)]
        if missing:
            raise GatewayError(f"missing credential fields: {', '.join(missing)}")
        kept = {k: v for k, v in credentials.items() if k in (*required, *optional)}
        merchant = kept[required[0]]
        account, _ = GatewayAccount.objects.update_or_create(
            gateway=code,
            defaults={
                "sealed_credentials": seal(kept),
                "hint": merchant[-4:],
                "is_live": live,
                "is_active": True,
                "updated_at": self.clock.now(),
            },
        )
        record_audit(
            actor=by,
            action="payments.configure_gateway",
            target_type="payments.gatewayaccount",
            target_id=str(account.public_id),
            after={"gateway": code, "live": live, "hint": account.hint},
            clock=self.clock,
        )
        return account

    def gateway_ready(self) -> bool:
        """Whether online payment can be offered at all."""
        return GatewayAccount.objects.filter(is_active=True).exists()

    # --- starting a checkout ----------------------------------------------------------

    def start_checkout(
        self,
        actor: Actor,
        booking_id: UUID,
        urls: Callable[[UUID], ReturnUrls],
    ) -> PaymentRow:
        """A payment link for a held booking. Asking again while a checkout is
        pending returns the same link. ``urls`` builds the return addresses
        from the new payment's public id."""
        authorize(actor, PAYMENTS_COLLECT)
        booking = payable_booking(booking_id)
        self._check_payable(booking.status, booking.hold_expires_at)
        pending = Payment.objects.filter(
            booking__public_id=booking_id, status=PaymentStatus.PENDING
        ).first()
        if pending is not None and pending.redirect_url:
            return _row(pending, booking.ref)
        account = self._account()
        gateway = self.gateway_for(account)

        payment = pending or self._create_pending(booking_id, account, booking.payable)
        try:
            session = gateway.create_checkout(
                CheckoutRequest(
                    merchant_txn_id=payment.merchant_txn_id,
                    order_id=booking.ref,
                    amount=Money(payment.amount_paisa),
                    customer_name=booking.customer_name,
                    customer_phone=booking.customer_phone,
                    customer_email=booking.customer_email,
                    product_name=f"Car rental {booking.ref}",
                    return_urls=urls(payment.public_id),
                )
            )
        except GatewayError:
            self._settle_locally(payment.pk, PaymentStatus.FAILED)
            raise
        Payment.objects.filter(pk=payment.pk).update(
            redirect_url=session.redirect_url,
            gateway_txn_id=session.gateway_txn_id,
        )
        payment.refresh_from_db()
        record_audit(
            actor=actor.ref,
            action="payments.start_checkout",
            target_type="payments.payment",
            target_id=str(payment.public_id),
            after={
                "booking": booking.ref,
                "gateway": payment.gateway,
                "amount_paisa": payment.amount_paisa,
            },
            clock=self.clock,
        )
        return _row(payment, booking.ref)

    def _check_payable(
        self, status: BookingStatus, hold_expires_at: datetime | None
    ) -> None:
        if status is not BookingStatus.HELD:
            raise NotPayable("only a held booking can be paid online")
        if hold_expires_at is None or hold_expires_at <= self.clock.now():
            raise NotPayable("the hold has run out; hold the car again")

    def _account(self) -> GatewayAccount:
        account = GatewayAccount.objects.filter(is_active=True).order_by("id").first()
        if account is None:
            raise NoGatewayConfigured("no payment gateway is set up")
        return account

    def _create_pending(
        self, booking_id: UUID, account: GatewayAccount, payable: Money
    ) -> Payment:
        try:
            with transaction.atomic():
                return Payment.objects.create(
                    booking_id=booking_pk(booking_id),
                    gateway=account.gateway,
                    is_live=account.is_live,
                    amount_paisa=charge_amount(payable).paisa,
                    status=PaymentStatus.PENDING,
                    merchant_txn_id=new_merchant_txn_id(self.clock.now()),
                    created_at=self.clock.now(),
                )
        except IntegrityError:
            # Another request started a checkout for this booking meanwhile.
            existing = Payment.objects.filter(
                booking__public_id=booking_id, status=PaymentStatus.PENDING
            ).first()
            if existing is None:
                raise
            return existing

    # --- settling ---------------------------------------------------------------------

    def settle(self, payment_id: UUID) -> PaymentRow:
        """Ask the gateway about a pending payment and apply its answer.
        Safe to call any number of times, from callbacks, the result page and
        the reconciliation job at once."""
        payment = Payment.objects.filter(public_id=payment_id).first()
        if payment is None:
            raise NotFound(f"Payment {payment_id}")
        if payment.status == PaymentStatus.PENDING:
            account = GatewayAccount.objects.filter(gateway=payment.gateway).first()
            if account is None:
                raise NoGatewayConfigured(f"gateway {payment.gateway} is not set up")
            answer = self.gateway_for(account).query_status(payment.merchant_txn_id)
            self._apply(payment.pk, answer)
        return self.find(payment_id)

    @transaction.atomic
    def _apply(self, payment_pk: int, answer: GatewayStatus) -> None:
        payment = (
            Payment.objects.select_for_update()
            .select_related("booking")
            .get(pk=payment_pk)
        )
        if payment.status != PaymentStatus.PENDING:
            return  # settled meanwhile
        verdict = judge(Money(payment.amount_paisa), answer)
        if verdict.status is None:
            return
        payment.gateway_txn_id = answer.gateway_txn_id or payment.gateway_txn_id
        payment.method = answer.method
        if not verdict.confirm_booking:
            self._finish(payment, verdict)
            return
        outcome = self.bookings.confirm_paid(
            payment.booking.public_id, by=PAYMENTS_ACTOR
        )
        match outcome:
            case PaidOutcome.CONFIRMED | PaidOutcome.CONFIRMED_LATE:
                self._finish(
                    payment, verdict, late=outcome is PaidOutcome.CONFIRMED_LATE
                )
            case PaidOutcome.ALREADY_CONFIRMED if self._paid_before(payment):
                self._finish(
                    payment,
                    Verdict(
                        PaymentStatus.REFUND_DUE,
                        refund_reason=RefundReason.ALREADY_PAID,
                    ),
                )
            case PaidOutcome.ALREADY_CONFIRMED:
                self._finish(payment, verdict)
            case PaidOutcome.NOT_CONFIRMABLE:
                self._finish(
                    payment,
                    Verdict(
                        PaymentStatus.REFUND_DUE, refund_reason=RefundReason.CAR_TAKEN
                    ),
                )

    def _paid_before(self, payment: Payment) -> bool:
        return (
            Payment.objects.filter(
                booking_id=payment.booking_id, status=PaymentStatus.SUCCEEDED
            )
            .exclude(pk=payment.pk)
            .exists()
        )

    def _finish(
        self, payment: Payment, verdict: Verdict, *, late: bool = False
    ) -> None:
        assert verdict.status is not None
        old = PaymentStatus(payment.status)
        check_transition(old, verdict.status)
        payment.status = verdict.status
        payment.refund_reason = verdict.refund_reason or ""
        payment.settled_at = self.clock.now()
        payment.save(
            update_fields=[
                "status",
                "refund_reason",
                "settled_at",
                "gateway_txn_id",
                "method",
            ]
        )
        record_audit(
            actor=PAYMENTS_ACTOR,
            action="payments.settle",
            target_type="payments.payment",
            target_id=str(payment.public_id),
            before={"status": old},
            after={
                "status": verdict.status,
                "method": payment.method,
                "gateway_txn_id": payment.gateway_txn_id,
                "refund_reason": payment.refund_reason,
                "late": late,
            },
            clock=self.clock,
        )
        if verdict.status is PaymentStatus.SUCCEEDED:
            publish(
                PaymentSucceededV1(
                    uuid4(),
                    self.clock.now(),
                    current_tenant(),
                    payment.public_id,
                    payment.booking.public_id,
                    payment.booking.ref,
                    payment.gateway,
                    payment.method,
                    payment.amount_paisa,
                    late,
                )
            )
        elif verdict.status is PaymentStatus.REFUND_DUE:
            logger.warning(
                "payment %s for booking %s needs a refund: %s",
                payment.public_id,
                payment.booking.ref,
                payment.refund_reason,
            )
            publish(
                PaymentRefundDueV1(
                    uuid4(),
                    self.clock.now(),
                    current_tenant(),
                    payment.public_id,
                    payment.booking.public_id,
                    payment.booking.ref,
                    payment.gateway,
                    payment.amount_paisa,
                    payment.refund_reason,
                )
            )

    @transaction.atomic
    def _settle_locally(self, payment_pk: int, status: PaymentStatus) -> None:
        """Close a payment without a gateway answer: a checkout the gateway
        refused, or one abandoned for ``ABANDON_AFTER``."""
        payment = (
            Payment.objects.select_for_update()
            .select_related("booking")
            .get(pk=payment_pk)
        )
        if payment.status == PaymentStatus.PENDING:
            self._finish(payment, Verdict(status))

    # --- reconciliation ---------------------------------------------------------------

    def reconcile(self, limit: int = 200) -> dict[str, int]:
        """Settle pending payments whose customer never came back. Run every
        10 minutes (until Celery). A gateway outage leaves them pending."""
        now = self.clock.now()
        due = Payment.objects.filter(
            status=PaymentStatus.PENDING, created_at__lte=now - RECONCILE_AFTER
        ).order_by("created_at")[:limit]
        counts = {"checked": 0, "settled": 0, "abandoned": 0, "errors": 0}
        for payment in due:
            counts["checked"] += 1
            try:
                row = self.settle(payment.public_id)
            except GatewayError as error:
                counts["errors"] += 1
                logger.warning("reconcile %s: %s", payment.public_id, error)
                if (
                    payment.created_at <= now - ABANDON_AFTER
                    and not payment.redirect_url
                ):
                    self._settle_locally(payment.pk, PaymentStatus.FAILED)
                    counts["abandoned"] += 1
                continue
            if row.status is not PaymentStatus.PENDING:
                counts["settled"] += 1
            elif payment.created_at <= now - ABANDON_AFTER:
                self._settle_locally(payment.pk, PaymentStatus.FAILED)
                counts["abandoned"] += 1
        return counts

    # --- reading ----------------------------------------------------------------------

    def find(self, payment_id: UUID) -> PaymentRow:
        """One payment, for its result page. The unguessable id is the key;
        the page shows no personal data."""
        payment = (
            Payment.objects.select_related("booking")
            .filter(public_id=payment_id)
            .first()
        )
        if payment is None:
            raise NotFound(f"Payment {payment_id}")
        return _row(payment, payment.booking.ref)

    def for_booking(self, actor: Actor, booking_id: UUID) -> list[PaymentRow]:
        authorize(actor, BOOKINGS_VIEW)
        payments = Payment.objects.select_related("booking").filter(
            booking__public_id=booking_id
        )
        return [_row(p, p.booking.ref) for p in payments.order_by("-created_at", "-id")]

    def refunds_due(self, actor: Actor) -> list[PaymentRow]:
        authorize(actor, BOOKINGS_VIEW)
        payments = Payment.objects.select_related("booking").filter(
            status=PaymentStatus.REFUND_DUE
        )
        return [_row(p, p.booking.ref) for p in payments.order_by("settled_at", "id")]


def _row(payment: Payment, booking_ref: str) -> PaymentRow:
    return PaymentRow(
        public_id=payment.public_id,
        booking_id=payment.booking.public_id,
        booking_ref=booking_ref,
        gateway=payment.gateway,
        amount=Money(payment.amount_paisa),
        status=PaymentStatus(payment.status),
        method=payment.method,
        redirect_url=payment.redirect_url,
        refund_reason=payment.refund_reason,
        created_at=payment.created_at,
        settled_at=payment.settled_at,
    )
