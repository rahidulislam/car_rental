"""Fleet use cases (FR-01, FR-10).

Every write: authorize first, one transaction, audit entry in the same
transaction. Reads that customers need (availability) take no actor.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any, BinaryIO, Protocol
from uuid import UUID, uuid4

from django.core.exceptions import (
    ImproperlyConfigured,
    ObjectDoesNotExist,
    ValidationError,
)
from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.db import IntegrityError, models, transaction
from django.db.models import Exists, OuterRef
from django.utils.text import slugify

from renten.rental.fleet.domain import (
    BlockReason,
    Fuel,
    InvalidVehicleData,
    Transmission,
    VehicleKind,
    VehicleStatus,
    check_car_type,
    check_model_year,
    check_odometer,
    check_status_change,
    check_timezone,
    registration_key,
)
from renten.rental.fleet.models import Location, Vehicle, VehicleBlock, VehicleCategory
from renten.shared.audit.services import record_audit
from renten.shared.clock import Clock
from renten.shared.errors import DomainError, NotFound
from renten.shared.periods import DateRange
from renten.shared.permissions import BOOKINGS_VIEW, FLEET_MANAGE, Actor, authorize
from renten.shared.ranges import from_tstzrange, to_tstzrange
from renten.shared.uploads import sanitise_photo


@dataclass(frozen=True, slots=True)
class CategoryRow:
    public_id: UUID
    name: str
    slug: str
    kind: VehicleKind
    seats: int
    transmission: Transmission
    fuel: Fuel
    bags: int
    description: str
    photo_url: str = ""  # the uploaded photo; "" when there is none


@dataclass(frozen=True, slots=True)
class LocationRow:
    public_id: UUID
    name: str
    address: str = ""


@dataclass(frozen=True, slots=True)
class FleetCounts:
    active: int  # rentable (status ACTIVE)
    blocked: int  # active, but under a maintenance or manual block now


class DuplicateSlug(DomainError):
    pass


class DuplicateRegistration(DomainError):
    pass


class VehicleHasBookings(DomainError):
    """The change would strand or overlap active bookings."""


class BookingCheck(Protocol):
    """How fleet asks the booking engine about a vehicle's bookings.

    Fleet is upstream and never imports bookings, so the booking context
    registers an implementation at startup (dependency inversion). With
    none registered, fleet refuses changes rather than skipping the check.
    """

    def overlaps(self, vehicle_pk: int, period: DateRange) -> bool:
        """An active booking (with its cleaning buffer) overlaps ``period``."""
        ...

    def has_upcoming(self, vehicle_pk: int, after: datetime) -> bool:
        """An active booking ends after ``after``."""
        ...


_booking_check: BookingCheck | None = None


def register_booking_check(check: BookingCheck) -> None:
    global _booking_check
    _booking_check = check


def _bookings() -> BookingCheck:
    if _booking_check is None:
        raise ImproperlyConfigured("no booking check registered with fleet")
    return _booking_check


class VehicleAlreadyBlocked(DomainError):
    pass


class BlockAlreadyOver(DomainError):
    pass


def _get[M: models.Model](queryset: models.QuerySet[M], public_id: UUID) -> M:
    try:
        return queryset.get(public_id=public_id)
    except ObjectDoesNotExist:
        raise NotFound(f"{queryset.model.__name__} {public_id}") from None


def _validate(instance: models.Model) -> None:
    try:
        instance.full_clean(validate_unique=False, validate_constraints=False)
    except ValidationError as exc:
        raise InvalidVehicleData(exc.message_dict) from None


def _insert(instance: models.Model, conflict: DomainError) -> None:
    """Save in a savepoint, turning a unique/exclusion violation into
    ``conflict`` while leaving the caller's transaction usable."""
    try:
        with transaction.atomic():
            instance.save(force_insert=True)
    except IntegrityError:
        raise conflict from None


class FleetService:
    def __init__(self, clock: Clock) -> None:
        self.clock = clock

    def _audit(
        self,
        actor: Actor,
        action: str,
        target: models.Model,
        *,
        before: dict[str, Any] | None = None,
        after: dict[str, Any] | None = None,
    ) -> None:
        record_audit(
            actor=actor.ref,
            action=action,
            target_type=target._meta.label_lower,
            target_id=str(target.public_id),  # type: ignore[attr-defined]
            before=before,
            after=after,
            clock=self.clock,
        )

    # --- locations and categories (FR-01) -----------------------------------

    @transaction.atomic
    def create_location(
        self,
        actor: Actor,
        *,
        name: str,
        slug: str,
        address: str,
        timezone: str = "Asia/Dhaka",
        latitude: Decimal | None = None,
        longitude: Decimal | None = None,
        opening_hours: dict[str, Any] | None = None,
    ) -> Location:
        authorize(actor, FLEET_MANAGE)
        check_timezone(timezone)
        location = Location(
            name=name,
            slug=slug,
            address=address,
            timezone=timezone,
            latitude=latitude,
            longitude=longitude,
            opening_hours=opening_hours or {},
        )
        _validate(location)
        _insert(location, DuplicateSlug(f"location slug {slug!r} is taken"))
        self._audit(actor, "fleet.location_created", location, after={"name": name})
        return location

    @transaction.atomic
    def create_category(
        self,
        actor: Actor,
        *,
        name: str,
        kind: VehicleKind,
        seats: int,
        transmission: Transmission,
        fuel: Fuel,
        bags: int = 0,
        description: str = "",
        slug: str = "",
    ) -> VehicleCategory:
        """Add a car type. ``slug`` is its web address on the customer site
        (``/en/cars/<slug>/``); left empty, it is made from the name. It
        never changes afterwards, so shared links keep working."""
        authorize(actor, FLEET_MANAGE)
        name = name.strip()
        check_car_type(name, seats, bags)
        slug = slug or _free_slug(name)
        category = VehicleCategory(
            name=name,
            slug=slug,
            kind=kind,
            seats=seats,
            transmission=transmission,
            fuel=fuel,
            bags=bags,
            description=description.strip(),
        )
        _validate(category)
        _insert(category, DuplicateSlug(f"category slug {slug!r} is taken"))
        self._audit(actor, "fleet.category_created", category, after={"name": name})
        return category

    @transaction.atomic
    def update_category(
        self,
        actor: Actor,
        category_id: UUID,
        *,
        name: str,
        kind: VehicleKind,
        seats: int,
        transmission: Transmission,
        fuel: Fuel,
        bags: int,
        description: str = "",
    ) -> VehicleCategory:
        """Correct a car type's details. Its slug and its cars stay."""
        authorize(actor, FLEET_MANAGE)
        category = _get(VehicleCategory.objects.select_for_update(), category_id)
        name = name.strip()
        check_car_type(name, seats, bags)
        before = _category_snapshot(category)
        category.name = name
        category.kind = kind
        category.seats = seats
        category.transmission = transmission
        category.fuel = fuel
        category.bags = bags
        category.description = description.strip()
        _validate(category)
        after = _category_snapshot(category)
        if after == before:
            return category
        category.save()
        changed = [field for field in after if after[field] != before[field]]
        self._audit(
            actor,
            "fleet.category_updated",
            category,
            before={field: before[field] for field in changed},
            after={field: after[field] for field in changed},
        )
        return category

    @transaction.atomic
    def set_category_photo(
        self, actor: Actor, category_id: UUID, upload: BinaryIO
    ) -> VehicleCategory:
        """Replace a car type's photo with ``upload`` (JPEG, PNG or WebP).

        The file is re-encoded as a metadata-free WebP under a new name, so
        browsers and CDNs never show the old photo from cache. Raises
        ``RejectedUpload`` for anything that is not a readable photo."""
        authorize(actor, FLEET_MANAGE)
        category = _get(VehicleCategory.objects.select_for_update(), category_id)
        clean = sanitise_photo(upload)
        old = category.photo.name or ""
        name = f"{category.public_id}-{uuid4().hex[:8]}.{clean.extension}"
        category.photo.save(name, ContentFile(clean.content), save=False)
        category.save(update_fields=["photo"])
        _delete_after_commit(category.photo.storage, old)
        self._audit(
            actor,
            "fleet.category_photo_changed",
            category,
            before={"photo": old},
            after={"photo": category.photo.name or ""},
        )
        return category

    @transaction.atomic
    def remove_category_photo(self, actor: Actor, category_id: UUID) -> None:
        """Take the uploaded photo off; the customer site falls back to its
        built-in placeholder."""
        authorize(actor, FLEET_MANAGE)
        category = _get(VehicleCategory.objects.select_for_update(), category_id)
        old = category.photo.name
        if not old:
            return
        storage = category.photo.storage
        category.photo = None
        category.save(update_fields=["photo"])
        _delete_after_commit(storage, old)
        self._audit(
            actor,
            "fleet.category_photo_removed",
            category,
            before={"photo": old},
            after={"photo": ""},
        )

    # --- vehicles (FR-01) ---------------------------------------------------

    @transaction.atomic
    def add_vehicle(
        self,
        actor: Actor,
        *,
        category_id: UUID,
        home_location_id: UUID,
        registration_no: str,
        model_year: int,
        colour: str = "",
        odometer_km: int = 0,
    ) -> Vehicle:
        authorize(actor, FLEET_MANAGE)
        key = registration_key(registration_no)
        check_model_year(model_year, self.clock.now().year)
        check_odometer(0, odometer_km)
        vehicle = Vehicle(
            category=_get(VehicleCategory.objects.all(), category_id),
            home_location=_get(Location.objects.all(), home_location_id),
            registration_no=registration_no.strip(),
            registration_key=key,
            model_year=model_year,
            colour=colour,
            odometer_km=odometer_km,
        )
        _validate(vehicle)
        _insert(
            vehicle,
            DuplicateRegistration(f"{registration_no!r} is already in the fleet"),
        )
        self._audit(
            actor,
            "fleet.vehicle_added",
            vehicle,
            after={"registration_no": vehicle.registration_no, "status": "ACTIVE"},
        )
        return vehicle

    @transaction.atomic
    def update_vehicle(
        self,
        actor: Actor,
        vehicle_id: UUID,
        *,
        category_id: UUID,
        home_location_id: UUID,
        registration_no: str,
        model_year: int,
        colour: str = "",
    ) -> Vehicle:
        """Correct a car's details. The odometer and status have their own
        use cases. A car with upcoming bookings keeps its car type, since
        those bookings were sold and priced as that type."""
        authorize(actor, FLEET_MANAGE)
        vehicle = _get(
            Vehicle.objects.select_for_update().select_related(
                "category", "home_location"
            ),
            vehicle_id,
        )
        before = _vehicle_snapshot(vehicle)
        key = registration_key(registration_no)
        check_model_year(model_year, self.clock.now().year)
        category = _get(VehicleCategory.objects.all(), category_id)
        if category.pk != vehicle.category_id and _bookings().has_upcoming(
            vehicle.pk, self.clock.now()
        ):
            raise VehicleHasBookings(
                "move or cancel the car's bookings before changing its type"
            )
        vehicle.category = category
        vehicle.home_location = _get(Location.objects.all(), home_location_id)
        vehicle.registration_no = registration_no.strip()
        vehicle.registration_key = key
        vehicle.model_year = model_year
        vehicle.colour = colour.strip()
        _validate(vehicle)
        after = _vehicle_snapshot(vehicle)
        if after == before:
            return vehicle
        try:
            with transaction.atomic():
                vehicle.save()
        except IntegrityError:
            raise DuplicateRegistration(
                f"{registration_no!r} is already in the fleet"
            ) from None
        changed = [field for field in after if after[field] != before[field]]
        self._audit(
            actor,
            "fleet.vehicle_updated",
            vehicle,
            before={field: before[field] for field in changed},
            after={field: after[field] for field in changed},
        )
        return vehicle

    @transaction.atomic
    def change_vehicle_status(
        self, actor: Actor, vehicle_id: UUID, new_status: VehicleStatus
    ) -> Vehicle:
        authorize(actor, FLEET_MANAGE)
        vehicle = _get(Vehicle.objects.select_for_update(), vehicle_id)
        old_status = VehicleStatus(vehicle.status)
        check_status_change(old_status, new_status)
        if new_status is not VehicleStatus.ACTIVE and _bookings().has_upcoming(
            vehicle.pk, self.clock.now()
        ):
            raise VehicleHasBookings("move or cancel the vehicle's bookings first")
        vehicle.status = new_status
        vehicle.save(update_fields=["status"])
        self._audit(
            actor,
            "fleet.vehicle_status_changed",
            vehicle,
            before={"status": old_status},
            after={"status": new_status},
        )
        return vehicle

    @transaction.atomic
    def record_odometer(self, actor: Actor, vehicle_id: UUID, km: int) -> Vehicle:
        authorize(actor, FLEET_MANAGE)
        vehicle = _get(Vehicle.objects.select_for_update(), vehicle_id)
        old_km = vehicle.odometer_km
        check_odometer(old_km, km)
        vehicle.odometer_km = km
        vehicle.save(update_fields=["odometer_km"])
        self._audit(
            actor,
            "fleet.odometer_recorded",
            vehicle,
            before={"odometer_km": old_km},
            after={"odometer_km": km},
        )
        return vehicle

    # --- blocks (FR-10) -----------------------------------------------------

    @transaction.atomic
    def block_vehicle(
        self,
        actor: Actor,
        vehicle_id: UUID,
        *,
        period: DateRange,
        reason: BlockReason,
        note: str = "",
    ) -> VehicleBlock:
        authorize(actor, FLEET_MANAGE)
        # Lock the vehicle so the booking engine can serialise with blocks.
        vehicle = _get(Vehicle.objects.select_for_update(), vehicle_id)
        if period.end <= self.clock.now():
            raise BlockAlreadyOver("a block must end in the future")
        if _bookings().overlaps(vehicle.pk, period):
            raise VehicleHasBookings("the vehicle is booked during this period")
        block = VehicleBlock(
            vehicle=vehicle, period=to_tstzrange(period), reason=reason, note=note
        )
        _insert(
            block,
            VehicleAlreadyBlocked(f"{vehicle} is already blocked during {period}"),
        )
        self._audit(
            actor,
            "fleet.vehicle_blocked",
            block,
            after=_block_snapshot(block, period),
        )
        return block

    @transaction.atomic
    def cancel_block(self, actor: Actor, block_id: UUID) -> None:
        authorize(actor, FLEET_MANAGE)
        block = _get(VehicleBlock.objects.select_for_update(), block_id)
        period = from_tstzrange(block.period)
        if period.end <= self.clock.now():
            raise BlockAlreadyOver("a finished block stays as history")
        self._audit(
            actor,
            "fleet.block_cancelled",
            block,
            before=_block_snapshot(block, period),
        )
        block.delete()

    # --- reads for other contexts --------------------------------------------

    def categories(self) -> list[CategoryRow]:
        """Every vehicle category, smallest first. Public: the booking site
        shows them too."""
        return [
            category_row(c) for c in VehicleCategory.objects.order_by("seats", "name")
        ]

    def category(self, slug: str) -> CategoryRow:
        """One category by its slug, for the booking site's car page. Public."""
        try:
            return category_row(VehicleCategory.objects.get(slug=slug))
        except VehicleCategory.DoesNotExist:
            raise NotFound(f"no category {slug!r}") from None

    def locations(self) -> list[LocationRow]:
        """Every pickup location by name. Public, like ``categories``."""
        return [
            LocationRow(public_id=loc.public_id, name=loc.name, address=loc.address)
            for loc in Location.objects.order_by("name")
        ]

    def fleet_counts(self, actor: Actor, at: datetime) -> FleetCounts:
        """Rentable cars, and how many of them are blocked at ``at`` (for the
        staff dashboard)."""
        authorize(actor, BOOKINGS_VIEW)
        active = Vehicle.objects.filter(status=VehicleStatus.ACTIVE)
        blocked = active.filter(
            Exists(
                VehicleBlock.objects.filter(vehicle=OuterRef("pk"), period__contains=at)
            )
        )
        return FleetCounts(active=active.count(), blocked=blocked.count())

    def unblocked_vehicle_ids(self, category_id: UUID, period: DateRange) -> list[UUID]:
        """Active vehicles of a category with no block overlapping ``period``,
        in a stable order. The booking engine adds its own booking check."""
        overlapping_block = VehicleBlock.objects.filter(
            vehicle=OuterRef("pk"), period__overlap=to_tstzrange(period)
        )
        return list(
            Vehicle.objects.filter(
                category__public_id=category_id, status=VehicleStatus.ACTIVE
            )
            .filter(~Exists(overlapping_block))
            .order_by("id")
            .values_list("public_id", flat=True)
        )


def lock_unblocked_vehicle(
    vehicle_id: UUID, period: DateRange, category_pk: int
) -> int | None:
    """Lock the vehicle row (as ``block_vehicle`` and ``update_vehicle`` do)
    and return its key if it is still active, still of the booked category
    and unblocked during ``period``; otherwise ``None``. Call inside the
    transaction that books it."""
    vehicle = (
        Vehicle.objects.select_for_update()
        .filter(
            public_id=vehicle_id,
            status=VehicleStatus.ACTIVE,
            category_id=category_pk,
        )
        .first()
    )
    if vehicle is None:
        return None
    blocked = VehicleBlock.objects.filter(
        vehicle=vehicle, period__overlap=to_tstzrange(period)
    ).exists()
    return None if blocked else vehicle.pk


def _free_slug(name: str) -> str:
    """A slug from ``name`` not used by another car type. A name with no
    Latin letters (all Bengali) gets "car-type"."""
    base = slugify(name)[:90] or "car-type"
    taken = set(
        VehicleCategory.objects.filter(slug__startswith=base).values_list(
            "slug", flat=True
        )
    )
    slug, n = base, 2
    while slug in taken:
        slug, n = f"{base}-{n}", n + 1
    return slug


def _delete_after_commit(storage: Storage, name: str) -> None:
    """Delete a replaced file once the new one is committed; a rollback
    keeps the old file, which the row still points to."""
    if name:
        transaction.on_commit(lambda: storage.delete(name))


def _category_snapshot(category: VehicleCategory) -> dict[str, Any]:
    return {
        "name": category.name,
        "kind": category.kind,
        "seats": category.seats,
        "transmission": category.transmission,
        "fuel": category.fuel,
        "bags": category.bags,
        "description": category.description,
    }


def category_row(c: VehicleCategory) -> CategoryRow:
    return CategoryRow(
        public_id=c.public_id,
        name=c.name,
        slug=c.slug,
        kind=VehicleKind(c.kind),
        seats=c.seats,
        transmission=Transmission(c.transmission),
        fuel=Fuel(c.fuel),
        bags=c.bags,
        description=c.description,
        photo_url=c.photo.url if c.photo else "",
    )


def _vehicle_snapshot(vehicle: Vehicle) -> dict[str, Any]:
    return {
        "category": str(vehicle.category.public_id),
        "home_location": str(vehicle.home_location.public_id),
        "registration_no": vehicle.registration_no,
        "model_year": vehicle.model_year,
        "colour": vehicle.colour,
    }


def _block_snapshot(block: VehicleBlock, period: DateRange) -> dict[str, Any]:
    return {
        "vehicle": str(block.vehicle.public_id),
        "start": period.start,
        "end": period.end,
        "reason": block.reason,
        "note": block.note,
    }


def category_pk(category_id: UUID) -> int:
    """The internal key other contexts store in a ``fleet.VehicleCategory``
    foreign key. Raises ``NotFound`` for an unknown public ID."""
    return _get(VehicleCategory.objects.all(), category_id).pk
