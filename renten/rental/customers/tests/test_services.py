import json
from collections.abc import Callable
from datetime import UTC, date, datetime
from io import BytesIO
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from django.conf import settings
from django.core.files.storage import storages
from django.db import IntegrityError, transaction
from PIL import Image

from renten.rental.customers.domain import (
    CustomerNotReady,
    DocumentKind,
    DocumentStatus,
    InvalidCustomerData,
    InvalidReview,
    KycStatus,
)
from renten.rental.customers.models import Customer, Document
from renten.rental.customers.services import (
    AlreadyBlacklisted,
    CustomerService,
    DuplicatePhone,
    customer_pk,
)
from renten.rental.customers.tests.conftest import NAME, photo_with_gps
from renten.shared.audit.models import AuditLog
from renten.shared.clock import FixedClock
from renten.shared.errors import NotFound
from renten.shared.permissions import (
    CONTENT_MANAGE,
    ONLINE_GUEST_PERMISSIONS,
    PermissionDenied,
)
from renten.shared.storage import PrivateFileSystemStorage
from renten.shared.testing import StaticActor, actor_with
from renten.shared.uploads import RejectedUpload

pytestmark = pytest.mark.django_db

NID, PASSPORT, LICENCE = DocumentKind
VERIFIED, REJECTED = DocumentStatus.VERIFIED, DocumentStatus.REJECTED


def files_in(storage: PrivateFileSystemStorage) -> list[Path]:
    root = Path(storage.location)
    return [p for p in root.rglob("*") if p.is_file()] if root.exists() else []


def audit_text() -> str:
    return json.dumps(
        list(AuditLog.objects.values("action", "target_id", "before", "after")),
        default=str,
    )


# --- customers ------------------------------------------------------------------


def test_registering_stores_the_phone_key_and_audits_without_personal_data(
    customer: Customer,
) -> None:
    saved = Customer.objects.get(pk=customer.pk)

    assert saved.phone == "+8801711223344"
    assert AuditLog.objects.get().action == "customers.customer_registered"
    text = audit_text()
    for personal in (NAME, "1711223344", "Rahima"):
        assert personal not in text


@pytest.mark.parametrize(
    "spelling", ["+880 1711 223344", "০১৭১১২২৩৩৪৪", "8801711223344"]
)
def test_the_same_phone_spelled_differently_is_a_duplicate(
    customers: CustomerService, staff: StaticActor, customer: Customer, spelling: str
) -> None:
    with pytest.raises(DuplicatePhone) as duplicate:
        customers.register_customer(staff, name="Someone", phone=spelling)

    assert "1711" not in str(duplicate.value)


def test_invalid_data_names_the_field_not_the_value(
    customers: CustomerService, staff: StaticActor
) -> None:
    with pytest.raises(InvalidCustomerData) as invalid:
        customers.register_customer(
            staff, name="X", phone="01811223344", email="not-an-email@"
        )

    assert "email" in str(invalid.value)
    assert "not-an-email" not in str(invalid.value)
    assert not Customer.objects.exists()


def test_find_by_phone_accepts_any_spelling(
    customers: CustomerService, staff: StaticActor, customer: Customer
) -> None:
    assert customers.find_by_phone(staff, "+8801711223344") == customer
    with pytest.raises(NotFound):
        customers.find_by_phone(staff, "01999999999")


def test_customer_pk_for_the_booking_engine(customer: Customer) -> None:
    assert customer_pk(customer.public_id) == customer.pk
    with pytest.raises(NotFound):
        customer_pk(uuid4())


# --- documents ------------------------------------------------------------------


def test_a_document_is_stored_privately_without_exif(
    customers: CustomerService,
    staff: StaticActor,
    customer: Customer,
    storage: PrivateFileSystemStorage,
) -> None:
    document = customers.add_document(
        staff, customer.public_id, kind=NID, upload=photo_with_gps()
    )

    (stored,) = files_in(storage)
    assert document.storage_key.startswith(f"{customer.public_id}/")
    assert stored == Path(storage.path(document.storage_key))
    assert dict(Image.open(stored).getexif()) == {}
    assert (document.status, document.content_type) == ("PENDING", "image/jpeg")
    assert document.size_bytes == stored.stat().st_size
    assert stored.stat().st_mode & 0o777 == 0o600
    assert stored.parent.stat().st_mode & 0o777 == 0o700
    with pytest.raises(NotImplementedError):
        storage.url(document.storage_key)


def test_a_rejected_upload_leaves_no_file_row_or_audit(
    customers: CustomerService,
    staff: StaticActor,
    customer: Customer,
    storage: PrivateFileSystemStorage,
) -> None:
    audits = AuditLog.objects.count()

    with pytest.raises(RejectedUpload):
        customers.add_document(
            staff, customer.public_id, kind=NID, upload=BytesIO(b"not an image")
        )

    assert (files_in(storage), Document.objects.count()) == ([], 0)
    assert AuditLog.objects.count() == audits


def test_the_file_is_removed_if_the_row_cannot_be_written(
    customers: CustomerService,
    staff: StaticActor,
    customer: Customer,
    storage: PrivateFileSystemStorage,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail(**kwargs: Any) -> None:
        raise IntegrityError("simulated")

    monkeypatch.setattr(Document.objects, "create", fail)

    with pytest.raises(IntegrityError):
        customers.add_document(
            staff, customer.public_id, kind=NID, upload=photo_with_gps()
        )

    assert files_in(storage) == []


def test_default_storage_in_tests_is_a_temporary_folder_not_the_private_root(
    clock: FixedClock, staff: StaticActor, customer: Customer
) -> None:
    service = CustomerService(clock)  # uses storages["kyc"]

    document = service.add_document(
        staff, customer.public_id, kind=NID, upload=photo_with_gps()
    )

    kyc = storages["kyc"]
    assert isinstance(kyc, PrivateFileSystemStorage)
    real_root = Path(settings.BASE_DIR) / "private" / "kyc"
    assert not Path(kyc.location).resolve().is_relative_to(real_root.resolve())
    assert kyc.exists(document.storage_key)
    kyc.delete(document.storage_key)


# --- review ---------------------------------------------------------------------


def add(
    customers: CustomerService, staff: StaticActor, customer: Customer, kind: Any
) -> Document:
    return customers.add_document(
        staff, customer.public_id, kind=kind, upload=photo_with_gps()
    )


def test_reviewing_records_who_and_updates_the_summary(
    customers: CustomerService, staff: StaticActor, customer: Customer
) -> None:
    nid = add(customers, staff, customer, NID)
    licence = add(customers, staff, customer, LICENCE)

    customers.review_document(staff, nid.public_id, decision=VERIFIED)
    customers.review_document(
        staff, licence.public_id, decision=VERIFIED, expires_on=date(2028, 1, 1)
    )

    nid.refresh_from_db()
    assert (nid.status, nid.reviewed_by_id, nid.reviewed_at) == (
        "VERIFIED",
        staff.ref.id,
        customers.clock.now(),
    )
    assert customers.kyc_summary(staff, customer.public_id) == {
        "identity": KycStatus.VERIFIED,
        "licence": KycStatus.VERIFIED,
    }
    customers.check_ready_for_pickup(
        customer.public_id, pickup_on=date(2026, 12, 5), needs_licence=True
    )


def test_a_document_cannot_be_reviewed_twice(
    customers: CustomerService, staff: StaticActor, customer: Customer
) -> None:
    nid = add(customers, staff, customer, NID)
    customers.review_document(staff, nid.public_id, decision=REJECTED, note="blurry")

    with pytest.raises(InvalidReview):
        customers.review_document(staff, nid.public_id, decision=VERIFIED)


def test_expiry_is_judged_on_the_business_date_in_dhaka(
    customers: CustomerService,
    staff: StaticActor,
    customer: Customer,
    clock: FixedClock,
) -> None:
    licence = add(customers, staff, customer, LICENCE)
    clock.set(datetime(2026, 12, 1, 20, 0, tzinfo=UTC))  # 02:00 on 2 Dec in Dhaka

    assert customers.today() == date(2026, 12, 2)
    with pytest.raises(InvalidReview):
        customers.review_document(
            staff, licence.public_id, decision=VERIFIED, expires_on=date(2026, 12, 2)
        )


def test_pickup_readiness_reports_every_reason(
    customers: CustomerService, staff: StaticActor, customer: Customer
) -> None:
    customers.blacklist(staff, customer.public_id, reason="Damaged two cars")

    with pytest.raises(CustomerNotReady) as not_ready:
        customers.check_ready_for_pickup(
            customer.public_id, pickup_on=date(2026, 12, 5), needs_licence=True
        )

    assert not_ready.value.reasons == (
        "blacklisted",
        "identity missing",
        "licence missing",
    )


# --- blacklist ------------------------------------------------------------------


def test_blacklisting_keeps_the_reason_out_of_the_audit(
    customers: CustomerService, staff: StaticActor, customer: Customer
) -> None:
    customers.blacklist(staff, customer.public_id, reason="Damaged two cars")

    with pytest.raises(AlreadyBlacklisted):
        customers.blacklist(staff, customer.public_id, reason="again")
    assert "Damaged" not in audit_text()

    customers.lift_blacklist(staff, customer.public_id)
    customer.refresh_from_db()
    assert (customer.blacklisted_at, customer.blacklist_reason) == (None, "")


def test_blacklist_needs_a_reason_in_the_database(customer: Customer) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        Customer.objects.filter(pk=customer.pk).update(
            blacklisted_at=datetime(2026, 12, 1, tzinfo=UTC)
        )


def test_a_decided_document_needs_a_review_time(
    customers: CustomerService, staff: StaticActor, customer: Customer
) -> None:
    nid = add(customers, staff, customer, NID)

    with pytest.raises(IntegrityError), transaction.atomic():
        Document.objects.filter(pk=nid.pk).update(status="VERIFIED")


# --- authorization ---------------------------------------------------------------


def _calls(
    customer: Customer, document: Document
) -> dict[str, Callable[[CustomerService, StaticActor], object]]:
    cid = customer.public_id
    return {
        "register_customer": lambda s, a: s.register_customer(
            a, name="N", phone="01811000000"
        ),
        "find_by_phone": lambda s, a: s.find_by_phone(a, "01711223344"),
        "kyc_summary": lambda s, a: s.kyc_summary(a, cid),
        "blacklist": lambda s, a: s.blacklist(a, cid, reason="r"),
        "lift_blacklist": lambda s, a: s.lift_blacklist(a, cid),
        "add_document": lambda s, a: s.add_document(
            a, cid, kind=NID, upload=photo_with_gps()
        ),
        "review_document": lambda s, a: s.review_document(
            a, document.public_id, decision=VERIFIED
        ),
    }


@pytest.mark.parametrize(
    "call",
    [
        "register_customer",
        "find_by_phone",
        "kyc_summary",
        "blacklist",
        "lift_blacklist",
        "add_document",
        "review_document",
    ],
)
def test_every_call_needs_a_permission_and_leaves_no_trace(
    customers: CustomerService,
    staff: StaticActor,
    customer: Customer,
    storage: PrivateFileSystemStorage,
    call: str,
) -> None:
    document = add(customers, staff, customer, NID)
    editor = actor_with(CONTENT_MANAGE)
    before = (
        Customer.objects.count(),
        Document.objects.count(),
        AuditLog.objects.count(),
        len(files_in(storage)),
    )

    with pytest.raises(PermissionDenied):
        _calls(customer, document)[call](customers, editor)

    document.refresh_from_db()
    customer.refresh_from_db()
    assert document.status == "PENDING"
    assert customer.blacklisted_at is None
    assert before == (
        Customer.objects.count(),
        Document.objects.count(),
        AuditLog.objects.count(),
        len(files_in(storage)),
    )


GUEST = StaticActor(ONLINE_GUEST_PERMISSIONS)


def test_a_guest_booking_adds_a_new_customer(customers: CustomerService) -> None:
    customer_id = customers.customer_for_online_booking(
        GUEST, name=" Nusrat ", phone="01811000999", email="n@example.com"
    )
    customer = Customer.objects.get(public_id=customer_id)
    assert (customer.name, customer.phone) == ("Nusrat", "+8801811000999")
    assert AuditLog.objects.filter(
        action="customers.customer_registered_online"
    ).exists()


def test_a_guest_booking_never_changes_an_existing_customer(
    customers: CustomerService, customer: Customer
) -> None:
    found = customers.customer_for_online_booking(
        GUEST, name="Someone else", phone=customer.phone, email="x@example.com"
    )
    assert found == customer.public_id
    customer.refresh_from_db()
    assert (customer.name, customer.email) == (NAME, "")


def test_a_guest_booking_checks_the_phone(customers: CustomerService) -> None:
    with pytest.raises(InvalidCustomerData):
        customers.customer_for_online_booking(
            GUEST, name="N", phone="12345", email="n@example.com"
        )


def test_a_guest_may_not_register_customers_like_staff(
    customers: CustomerService,
) -> None:
    with pytest.raises(PermissionDenied):
        customers.register_customer(GUEST, name="N", phone="01811000999")
