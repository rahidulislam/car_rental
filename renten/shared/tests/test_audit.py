from datetime import UTC, datetime

import pytest
from django.db import IntegrityError, transaction

from renten.shared.actors import ActorKind, ActorRef
from renten.shared.audit.models import AppendOnlyError, AuditLog
from renten.shared.audit.services import record_audit
from renten.shared.clock import FixedClock

NOW = datetime(2026, 12, 1, 4, 0, tzinfo=UTC)


def entry() -> AuditLog:
    return record_audit(
        actor=ActorRef(ActorKind.USER, "42", "Karim (manager)"),
        action="booking.transition",
        target_type="booking",
        target_id="BK-7",
        before={"status": "HELD"},
        after={"status": "CONFIRMED", "at": NOW},
        clock=FixedClock(NOW),
    )


@pytest.mark.django_db
def test_record_audit_stores_who_what_and_the_change() -> None:
    saved = AuditLog.objects.get(pk=entry().pk)

    assert (saved.actor_kind, saved.actor_id, saved.actor_label) == (
        "user",
        "42",
        "Karim (manager)",
    )
    assert (saved.action, saved.target_type, saved.target_id) == (
        "booking.transition",
        "booking",
        "BK-7",
    )
    assert saved.before == {"status": "HELD"}
    assert saved.after == {"status": "CONFIRMED", "at": "2026-12-01T04:00:00Z"}
    assert saved.occurred_at == NOW
    assert saved.public_id


@pytest.mark.django_db
def test_entries_cannot_be_changed() -> None:
    saved = entry()
    saved.action = "booking.deleted"

    with pytest.raises(AppendOnlyError):
        saved.save()
    with pytest.raises(AppendOnlyError):
        AuditLog.objects.filter(pk=saved.pk).update(action="booking.deleted")

    assert AuditLog.objects.get().action == "booking.transition"


@pytest.mark.django_db
def test_entries_cannot_be_deleted() -> None:
    saved = entry()

    with pytest.raises(AppendOnlyError):
        saved.delete()
    with pytest.raises(AppendOnlyError):
        AuditLog.objects.all().delete()

    assert AuditLog.objects.count() == 1


@pytest.mark.django_db
def test_a_new_instance_cannot_overwrite_an_entry_by_reusing_its_pk() -> None:
    saved = entry()
    forged = AuditLog(
        pk=saved.pk,
        occurred_at=NOW,
        actor_kind="system",
        actor_id="forger",
        actor_label="forger",
        action="booking.deleted",
        target_type="booking",
        target_id="BK-7",
    )

    with pytest.raises(IntegrityError), transaction.atomic():
        forged.save()

    assert AuditLog.objects.get().action == "booking.transition"
