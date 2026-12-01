from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from django.db import transaction

from renten.shared.actors import ActorRef
from renten.shared.audit.models import AuditLog
from renten.shared.audit.services import record_audit
from renten.shared.clock import FixedClock
from renten.shared.money import Money
from renten.shared.outbox.events import EventType, event, event_type_of
from renten.shared.outbox.handlers import Envelope, HandlerRegistry
from renten.shared.outbox.models import OutboxEvent
from renten.shared.outbox.services import (
    OutboxError,
    publish,
    relay_pending,
    retry_delay,
)

NOW = datetime(2026, 12, 1, 4, 0, tzinfo=UTC)
NAME = "kernel_test.thing_happened"


# A test-only event; real events live in the context that owns them.
@event(NAME, version=1)
@dataclass(frozen=True)
class ThingHappenedV1:
    event_id: UUID
    occurred_at: datetime
    ref: str
    total: Money


def thing(ref: str = "BK-1") -> ThingHappenedV1:
    return ThingHappenedV1(uuid4(), NOW, ref, Money(150_000))


# --- declaring events ---------------------------------------------------------


def test_event_type_is_looked_up_from_the_instance() -> None:
    assert event_type_of(thing()) == EventType(NAME, 1)


def test_a_plain_object_is_not_an_event() -> None:
    with pytest.raises(LookupError):
        event_type_of(object())


def test_events_must_be_frozen_dataclasses_with_identity() -> None:
    with pytest.raises(TypeError, match="frozen"):

        @event("kernel_test.mutable", 1)
        @dataclass
        class Mutable:
            event_id: UUID
            occurred_at: datetime

    with pytest.raises(TypeError, match="occurred_at"):

        @event("kernel_test.no_time", 1)
        @dataclass(frozen=True)
        class NoTime:
            event_id: UUID


def test_a_name_and_version_belong_to_one_class() -> None:
    with pytest.raises(ValueError, match="already registered"):

        @event(NAME, 1)
        @dataclass(frozen=True)
        class Impostor:
            event_id: UUID
            occurred_at: datetime


@pytest.mark.parametrize(("name", "version"), [("NoDots", 1), ("a.b", 0)])
def test_event_names_and_versions_are_validated(name: str, version: int) -> None:
    with pytest.raises(ValueError):
        event(name, version)


# --- publishing ---------------------------------------------------------------


@pytest.mark.django_db
def test_publish_stores_a_json_payload_ready_for_the_relay() -> None:
    happened = thing()

    with transaction.atomic():
        row = publish(happened)

    row.refresh_from_db()
    assert row.event_id == happened.event_id
    assert (row.name, row.version) == (NAME, 1)
    assert row.status == OutboxEvent.Status.PENDING
    assert row.available_at == NOW
    assert row.payload == {
        "event_id": str(happened.event_id),
        "occurred_at": "2026-12-01T04:00:00Z",
        "ref": "BK-1",
        "total": {"paisa": 150_000},
    }


@pytest.mark.django_db(transaction=True)
def test_publish_rolls_back_with_the_business_transaction() -> None:
    with pytest.raises(RuntimeError), transaction.atomic():
        publish(thing())
        raise RuntimeError("the state change failed")

    assert not OutboxEvent.objects.exists()


@pytest.mark.django_db(transaction=True)
def test_publish_outside_a_transaction_is_refused() -> None:
    with pytest.raises(OutboxError):
        publish(thing())

    assert not OutboxEvent.objects.exists()


# --- relaying -----------------------------------------------------------------


def published(*events: ThingHappenedV1) -> None:
    with transaction.atomic():
        for happened in events:
            publish(happened)


@pytest.mark.django_db
def test_relay_delivers_each_event_once_in_order() -> None:
    registry = HandlerRegistry()
    seen: list[Envelope] = []
    registry.subscribe(NAME, 1)(seen.append)
    first, second = thing("BK-1"), thing("BK-2")
    published(first, second)
    clock = FixedClock(NOW)

    result = relay_pending(clock=clock, registry=registry)
    again = relay_pending(clock=clock, registry=registry)

    assert [e.event_id for e in seen] == [first.event_id, second.event_id]
    assert seen[0].payload["ref"] == "BK-1"
    assert (result.published, again.published) == (2, 0)
    assert set(OutboxEvent.objects.values_list("status", flat=True)) == {"PUBLISHED"}


@pytest.mark.django_db
def test_events_without_subscribers_are_marked_published() -> None:
    published(thing())

    result = relay_pending(clock=FixedClock(NOW), registry=HandlerRegistry())

    assert result.published == 1


@pytest.mark.django_db
def test_a_failing_handler_schedules_a_retry_and_undoes_its_writes() -> None:
    registry = HandlerRegistry()

    @registry.subscribe(NAME, 1)
    def half_done(envelope: Envelope) -> None:
        record_audit(
            actor=ActorRef.system("test"),
            action="half_done",
            target_type="thing",
            target_id=envelope.payload["ref"],
            clock=FixedClock(NOW),
        )
        raise ConnectionError("SMS gateway timed out")

    published(thing())
    clock = FixedClock(NOW)

    result = relay_pending(clock=clock, registry=registry)

    row = OutboxEvent.objects.get()
    assert result.retrying == 1
    assert row.status == OutboxEvent.Status.PENDING
    assert row.attempts == 1
    assert row.available_at == NOW + timedelta(seconds=30)
    assert row.last_error == "ConnectionError: SMS gateway timed out"
    assert not AuditLog.objects.exists()

    clock.advance(timedelta(seconds=29))
    assert relay_pending(clock=clock, registry=registry) == relay_pending(
        clock=clock, registry=HandlerRegistry()
    )
    assert OutboxEvent.objects.get().attempts == 1


@pytest.mark.django_db
def test_an_event_that_keeps_failing_is_parked_as_failed() -> None:
    registry = HandlerRegistry()

    @registry.subscribe(NAME, 1)
    def broken(envelope: Envelope) -> None:
        raise ValueError("bad template")

    published(thing())
    clock = FixedClock(NOW)

    for _ in range(3):
        relay_pending(clock=clock, registry=registry, max_attempts=3)
        clock.advance(timedelta(hours=1))

    row = OutboxEvent.objects.get()
    assert (row.status, row.attempts) == (OutboxEvent.Status.FAILED, 3)
    assert relay_pending(clock=clock, registry=registry).failed == 0


@pytest.mark.django_db
def test_a_retry_that_succeeds_clears_the_error() -> None:
    registry = HandlerRegistry()
    calls: list[int] = []

    @registry.subscribe(NAME, 1)
    def flaky(envelope: Envelope) -> None:
        calls.append(1)
        if len(calls) == 1:
            raise ConnectionError("try again")

    published(thing())
    clock = FixedClock(NOW)
    relay_pending(clock=clock, registry=registry)
    clock.advance(timedelta(minutes=1))

    relay_pending(clock=clock, registry=registry)

    row = OutboxEvent.objects.get()
    assert (row.status, row.attempts, row.last_error) == ("PUBLISHED", 2, "")
    assert row.published_at == clock.now()


def test_retry_delay_doubles_up_to_an_hour() -> None:
    delays = [retry_delay(attempt) for attempt in (1, 2, 3, 4, 8, 9, 10_000)]

    assert delays == [
        timedelta(seconds=30),
        timedelta(minutes=1),
        timedelta(minutes=2),
        timedelta(minutes=4),
        timedelta(hours=1),  # 64 minutes, capped
        timedelta(hours=1),
        timedelta(hours=1),
    ]


@pytest.mark.django_db
def test_batch_size_limits_one_run() -> None:
    published(thing("BK-1"), thing("BK-2"), thing("BK-3"))
    clock = FixedClock(NOW)

    first = relay_pending(clock=clock, registry=HandlerRegistry(), batch_size=2)
    rest = relay_pending(clock=clock, registry=HandlerRegistry(), batch_size=2)

    assert (first.published, rest.published) == (2, 1)
