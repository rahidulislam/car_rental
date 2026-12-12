"""Customer and KYC use cases (FR-09).

Everything here is personal data, and the audit log is append-only while
customers can later be erased. So audit entries and error messages carry
IDs and statuses only: never a name, phone number, reason text or file.
"""

from __future__ import annotations

from datetime import date
from typing import BinaryIO
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.core.files.base import ContentFile
from django.core.files.storage import Storage, storages
from django.db import IntegrityError, models, transaction

from renten.rental.customers.domain import (
    IDENTITY_KINDS,
    DocumentFacts,
    DocumentKind,
    DocumentStatus,
    InvalidCustomerData,
    KycStatus,
    check_ready_for_pickup,
    check_review,
    kyc_status,
    phone_key,
)
from renten.rental.customers.events import BookingsLinkRequestedV1
from renten.rental.customers.models import Customer, Document
from renten.shared.audit.services import record_audit
from renten.shared.clock import Clock
from renten.shared.errors import DomainError, NotFound
from renten.shared.outbox.services import publish
from renten.shared.permissions import (
    BOOKINGS_CREATE,
    BOOKINGS_HOLD_ONLINE,
    BOOKINGS_VIEW,
    CUSTOMERS_REVIEW_KYC,
    Actor,
    authorize,
)
from renten.shared.tenancy import current_tenant
from renten.shared.uploads import sanitise_document

# The company's local time decides "today" for expiry dates. Per-tenant
# time zones arrive with tenants (Phase 2).
BUSINESS_TZ = ZoneInfo("Asia/Dhaka")
LICENCE = frozenset({DocumentKind.LICENCE})


class DuplicatePhone(DomainError):
    pass


class AlreadyBlacklisted(DomainError):
    pass


class NotBlacklisted(DomainError):
    pass


class CustomerBlacklisted(DomainError):
    pass


def _get[M: models.Model](queryset: models.QuerySet[M], public_id: UUID) -> M:
    try:
        return queryset.get(public_id=public_id)
    except ObjectDoesNotExist:
        raise NotFound(f"{queryset.model.__name__} {public_id}") from None


def _facts(customer: Customer) -> list[DocumentFacts]:
    return [
        DocumentFacts(
            DocumentKind(d.kind), DocumentStatus(d.status), d.uploaded_at, d.expires_on
        )
        for d in customer.documents.all()
    ]


def customer_pk(customer_id: UUID) -> int:
    """The internal key a booking stores. Raises ``NotFound``."""
    return _get(Customer.objects.all(), customer_id).pk


def check_may_book(customer_id: UUID) -> int:
    """For the booking engine: the customer's key, unless blacklisted.
    Locks the customer row so a blacklist and a booking serialise."""
    customer = _get(Customer.objects.select_for_update(), customer_id)
    if customer.blacklisted_at is not None:
        raise CustomerBlacklisted("this customer cannot book")
    return customer.pk


class CustomerService:
    def __init__(self, clock: Clock, storage: Storage | None = None) -> None:
        self.clock = clock
        self._storage = storage

    @property
    def storage(self) -> Storage:
        return self._storage or storages["kyc"]

    def today(self) -> date:
        return self.clock.now().astimezone(BUSINESS_TZ).date()

    def _audit(
        self,
        actor: Actor,
        action: str,
        target: Customer | Document,
        before: dict[str, str] | None = None,
        after: dict[str, str] | None = None,
    ) -> None:
        record_audit(
            actor=actor.ref,
            action=action,
            target_type=target._meta.label_lower,
            target_id=str(target.public_id),
            before=before,
            after=after,
            clock=self.clock,
        )

    # --- customers -------------------------------------------------------------

    @transaction.atomic
    def register_customer(
        self,
        actor: Actor,
        *,
        name: str,
        phone: str,
        email: str = "",
        preferred_language: str = "bn",
    ) -> Customer:
        """Staff create a customer at the counter or on the phone (FR-06)."""
        authorize(actor, BOOKINGS_CREATE)
        customer = self._new_customer(name, phone, email, preferred_language)
        try:
            with transaction.atomic():
                customer.save(force_insert=True)
        except IntegrityError:
            raise DuplicatePhone("a customer with this phone already exists") from None
        self._audit(actor, "customers.customer_registered", customer)
        return customer

    @transaction.atomic
    def customer_for_online_booking(
        self,
        actor: Actor,
        *,
        name: str,
        phone: str,
        email: str,
        preferred_language: str = "bn",
    ) -> UUID:
        """The customer a guest books for (guest checkout): the one with this
        phone, or a new one. An existing customer's details are never changed
        here and nothing about them is returned, because a guest proves
        nothing about who they are."""
        authorize(actor, BOOKINGS_HOLD_ONLINE)
        existing = Customer.objects.filter(phone=phone_key(phone)).first()
        if existing is not None:
            return existing.public_id
        customer = self._new_customer(name, phone, email, preferred_language)
        try:
            with transaction.atomic():
                customer.save(force_insert=True)
        except IntegrityError:
            # Registered by a parallel request a moment ago.
            return Customer.objects.get(phone=customer.phone).public_id
        self._audit(actor, "customers.customer_registered_online", customer)
        return customer.public_id

    def _new_customer(
        self, name: str, phone: str, email: str, preferred_language: str
    ) -> Customer:
        """A validated, unsaved customer."""
        customer = Customer(
            name=name.strip(),
            phone=phone_key(phone),
            email=email.strip(),
            preferred_language=preferred_language,
            created_at=self.clock.now(),
        )
        try:
            customer.full_clean(validate_unique=False, validate_constraints=False)
        except ValidationError as exc:
            # Field names only; the values may be personal data.
            raise InvalidCustomerData(
                "invalid " + ", ".join(sorted(exc.message_dict))
            ) from None
        return customer

    @transaction.atomic
    def request_bookings_link(self, email: str) -> None:
        """My bookings without an account: if a customer has this email,
        queue an email to that address with a link to their bookings. Says
        nothing either way, so nobody learns who is a customer. Public."""
        customer = (
            Customer.objects.filter(email__iexact=email.strip())
            .order_by("created_at")
            .first()
        )
        if customer is None:
            return
        publish(
            BookingsLinkRequestedV1(
                uuid4(), self.clock.now(), current_tenant(), customer.public_id
            )
        )

    def contact_email(self, customer_id: UUID) -> tuple[str, str]:
        """For notifications: the customer's email and preferred language."""
        customer = _get(Customer.objects.all(), customer_id)
        return customer.email, customer.preferred_language

    def find_by_phone(self, actor: Actor, phone: str) -> Customer:
        authorize(actor, BOOKINGS_VIEW)
        try:
            return Customer.objects.get(phone=phone_key(phone))
        except Customer.DoesNotExist:
            raise NotFound("no customer with this phone") from None

    def kyc_summary(
        self, actor: Actor, customer_id: UUID, on: date | None = None
    ) -> dict[str, KycStatus]:
        authorize(actor, BOOKINGS_VIEW)
        customer = _get(Customer.objects.all(), customer_id)
        docs, day = _facts(customer), on or self.today()
        return {
            "identity": kyc_status(docs, IDENTITY_KINDS, day),
            "licence": kyc_status(docs, LICENCE, day),
        }

    @transaction.atomic
    def blacklist(self, actor: Actor, customer_id: UUID, *, reason: str) -> Customer:
        authorize(actor, CUSTOMERS_REVIEW_KYC)
        customer = _get(Customer.objects.select_for_update(), customer_id)
        if customer.blacklisted_at is not None:
            raise AlreadyBlacklisted("customer is already blacklisted")
        if not reason.strip():
            raise InvalidCustomerData("a blacklist needs a reason")
        customer.blacklisted_at = self.clock.now()
        customer.blacklist_reason = reason.strip()
        customer.save(update_fields=["blacklisted_at", "blacklist_reason"])
        self._audit(actor, "customers.blacklisted", customer)
        return customer

    @transaction.atomic
    def lift_blacklist(self, actor: Actor, customer_id: UUID) -> Customer:
        authorize(actor, CUSTOMERS_REVIEW_KYC)
        customer = _get(Customer.objects.select_for_update(), customer_id)
        if customer.blacklisted_at is None:
            raise NotBlacklisted("customer is not blacklisted")
        customer.blacklisted_at = None
        customer.blacklist_reason = ""
        customer.save(update_fields=["blacklisted_at", "blacklist_reason"])
        self._audit(actor, "customers.blacklist_lifted", customer)
        return customer

    # --- documents -------------------------------------------------------------

    def add_document(
        self, actor: Actor, customer_id: UUID, *, kind: DocumentKind, upload: BinaryIO
    ) -> Document:
        """Staff add a document for a customer. The file is sanitised, then
        stored; if the row cannot be written, the file is removed again."""
        authorize(actor, CUSTOMERS_REVIEW_KYC)
        customer = _get(Customer.objects.all(), customer_id)
        clean = sanitise_document(upload)
        key = f"{customer.public_id}/{uuid4()}.{clean.extension}"
        stored = self.storage.save(key, ContentFile(clean.content))
        try:
            with transaction.atomic():
                document = Document.objects.create(
                    customer=customer,
                    kind=kind,
                    storage_key=stored,
                    content_type=clean.content_type,
                    size_bytes=len(clean.content),
                    uploaded_at=self.clock.now(),
                )
                self._audit(
                    actor,
                    "customers.document_added",
                    document,
                    after={"kind": kind, "customer": str(customer.public_id)},
                )
        except BaseException:
            self.storage.delete(stored)
            raise
        return document

    @transaction.atomic
    def review_document(
        self,
        actor: Actor,
        document_id: UUID,
        *,
        decision: DocumentStatus,
        expires_on: date | None = None,
        note: str = "",
    ) -> Document:
        authorize(actor, CUSTOMERS_REVIEW_KYC)
        document = _get(Document.objects.select_for_update(), document_id)
        check_review(
            DocumentKind(document.kind),
            DocumentStatus(document.status),
            decision,
            expires_on,
            self.today(),
        )
        document.status = decision
        document.expires_on = expires_on
        document.review_note = note
        document.reviewed_at = self.clock.now()
        document.reviewed_by_id = actor.ref.id
        document.reviewed_by_label = actor.ref.label
        document.save()
        self._audit(
            actor,
            "customers.document_reviewed",
            document,
            before={"status": DocumentStatus.PENDING},
            after={"status": decision},
        )
        return document

    def pending_document_count(self, actor: Actor) -> int:
        """KYC documents waiting for a staff review."""
        authorize(actor, CUSTOMERS_REVIEW_KYC)
        return Document.objects.filter(status=DocumentStatus.PENDING).count()

    # --- for the booking engine -------------------------------------------------

    def check_ready_for_pickup(
        self, customer_id: UUID, *, pickup_on: date, needs_licence: bool
    ) -> None:
        """Raises ``CustomerNotReady`` with every reason. No actor: the
        booking service calls it after authorizing its own action."""
        customer = _get(Customer.objects.prefetch_related("documents"), customer_id)
        check_ready_for_pickup(
            _facts(customer),
            blacklisted=customer.blacklisted_at is not None,
            pickup_on=pickup_on,
            needs_licence=needs_licence,
        )
