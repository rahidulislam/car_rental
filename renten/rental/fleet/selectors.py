"""Fleet reads for the staff dashboard's car pages (FR-01, FR-10).

Rows are plain data, so callers never touch fleet models.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from django.core.paginator import Paginator
from django.db.models import (
    Case,
    Count,
    Exists,
    IntegerField,
    OuterRef,
    Q,
    QuerySet,
    Subquery,
    Value,
    When,
)
from django.db.models.functions import Upper

from renten.rental.fleet.domain import (
    BlockReason,
    InvalidRegistration,
    VehicleStatus,
    registration_key,
)
from renten.rental.fleet.models import Vehicle, VehicleBlock, VehicleCategory
from renten.rental.fleet.services import CategoryRow, category_row
from renten.shared.clock import Clock
from renten.shared.errors import NotFound
from renten.shared.periods import DateRange
from renten.shared.permissions import FLEET_MANAGE, Actor, authorize
from renten.shared.ranges import from_tstzrange

PAGE_SIZE = 25
# Finished blocks shown on a car's page, newest first; older ones stay in
# the database as history.
PAST_BLOCKS_SHOWN = 5


@dataclass(frozen=True, slots=True)
class VehicleRow:
    public_id: UUID
    registration_no: str
    category_id: UUID
    category_name: str
    location_id: UUID
    location_name: str
    model_year: int
    colour: str
    status: VehicleStatus
    odometer_km: int
    blocked_until: datetime | None  # end of the block running now, if any

    @property
    def blocked_now(self) -> bool:
        return self.blocked_until is not None


@dataclass(frozen=True, slots=True)
class VehicleFilter:
    """What staff narrow the car list by. Empty fields do not filter."""

    text: str = ""  # registration number, in any spacing or digit script
    status: VehicleStatus | None = None
    category_id: UUID | None = None
    location_id: UUID | None = None

    @property
    def is_empty(self) -> bool:
        return self == VehicleFilter()


@dataclass(frozen=True, slots=True)
class FleetSummary:
    in_fleet: int  # status ACTIVE
    blocked_now: int  # ACTIVE, but under a block at this moment
    out_of_service: int
    retired: int

    @property
    def total(self) -> int:
        return self.in_fleet + self.out_of_service + self.retired


@dataclass(frozen=True, slots=True)
class VehiclePage:
    rows: tuple[VehicleRow, ...]
    total: int
    number: int
    pages: int

    @property
    def has_previous(self) -> bool:
        return self.number > 1

    @property
    def has_next(self) -> bool:
        return self.number < self.pages


@dataclass(frozen=True, slots=True)
class BlockRow:
    public_id: UUID
    period: DateRange
    reason: BlockReason
    note: str
    running: bool  # covers the moment the page was built


@dataclass(frozen=True, slots=True)
class VehicleDetail:
    vehicle: VehicleRow
    blocks: tuple[BlockRow, ...]  # running and upcoming, soonest first
    past_blocks: tuple[BlockRow, ...]  # finished, newest first


@dataclass(frozen=True, slots=True)
class CarTypeRow:
    """A car type with how many of its cars are in the fleet."""

    category: CategoryRow
    in_fleet: int  # ACTIVE cars
    out_of_service: int  # IN_SERVICE cars; retired cars are not counted


# Active cars first, then out of service, then retired.
_STATUS_RANK = Case(
    *(
        When(status=status, then=Value(rank))
        for rank, status in enumerate(
            [VehicleStatus.ACTIVE, VehicleStatus.IN_SERVICE, VehicleStatus.RETIRED]
        )
    ),
    output_field=IntegerField(),
)


class FleetQueries:
    def __init__(self, clock: Clock) -> None:
        self.clock = clock

    def summary(self, actor: Actor) -> FleetSummary:
        authorize(actor, FLEET_MANAGE)
        now = self.clock.now()
        counts = Vehicle.objects.aggregate(
            in_fleet=Count("pk", filter=Q(status=VehicleStatus.ACTIVE)),
            blocked_now=Count(
                "pk",
                filter=Q(status=VehicleStatus.ACTIVE) & Q(Exists(_block_at(now))),
            ),
            out_of_service=Count("pk", filter=Q(status=VehicleStatus.IN_SERVICE)),
            retired=Count("pk", filter=Q(status=VehicleStatus.RETIRED)),
        )
        return FleetSummary(**counts)

    def vehicles(
        self, actor: Actor, criteria: VehicleFilter, page: int = 1
    ) -> VehiclePage:
        """Cars matching ``criteria``: in the fleet first, then out of
        service, then retired; by registration within each. A page number
        past the end gives the last page."""
        authorize(actor, FLEET_MANAGE)
        ordered = self._annotated(_filtered(criteria)).order_by(
            _STATUS_RANK, "registration_key"
        )
        found = Paginator(ordered, PAGE_SIZE).get_page(page)
        return VehiclePage(
            rows=tuple(_row(vehicle) for vehicle in found),
            total=found.paginator.count,
            number=found.number,
            pages=found.paginator.num_pages,
        )

    def vehicle(self, actor: Actor, vehicle_id: UUID) -> VehicleDetail:
        authorize(actor, FLEET_MANAGE)
        vehicle = self._annotated(Vehicle.objects.filter(public_id=vehicle_id)).first()
        if vehicle is None:
            raise NotFound("no such car")
        now = self.clock.now()
        blocks = VehicleBlock.objects.filter(vehicle=vehicle)
        current = blocks.filter(period__endswith__gt=now).order_by("period")
        past = blocks.filter(period__endswith__lte=now).order_by("-period")
        return VehicleDetail(
            vehicle=_row(vehicle),
            blocks=tuple(_block_row(b, now) for b in current),
            past_blocks=tuple(_block_row(b, now) for b in past[:PAST_BLOCKS_SHOWN]),
        )

    def car_types(self, actor: Actor) -> list[CarTypeRow]:
        """Every car type, smallest first, as the customer site lists them."""
        authorize(actor, FLEET_MANAGE)
        return [_car_type_row(c) for c in _counted(VehicleCategory.objects.all())]

    def car_type(self, actor: Actor, category_id: UUID) -> CarTypeRow:
        authorize(actor, FLEET_MANAGE)
        found = _counted(VehicleCategory.objects.filter(public_id=category_id)).first()
        if found is None:
            raise NotFound("no such car type")
        return _car_type_row(found)

    def _annotated(self, vehicles: QuerySet[Vehicle]) -> QuerySet[Vehicle]:
        running = _block_at(self.clock.now())
        return vehicles.select_related("category", "home_location").annotate(
            blocked_until=Subquery(
                running.annotate(until=Upper("period")).values("until")[:1]
            ),
        )


def _counted(categories: QuerySet[VehicleCategory]) -> QuerySet[VehicleCategory]:
    return categories.annotate(
        in_fleet=Count("vehicles", filter=Q(vehicles__status=VehicleStatus.ACTIVE)),
        out_of_service=Count(
            "vehicles", filter=Q(vehicles__status=VehicleStatus.IN_SERVICE)
        ),
    ).order_by("seats", "name")


def _car_type_row(category: VehicleCategory) -> CarTypeRow:
    return CarTypeRow(
        category=category_row(category),
        in_fleet=category.in_fleet,  # type: ignore[attr-defined]
        out_of_service=category.out_of_service,  # type: ignore[attr-defined]
    )


def _block_at(moment: datetime) -> QuerySet[VehicleBlock]:
    return VehicleBlock.objects.filter(vehicle=OuterRef("pk"), period__contains=moment)


def _filtered(criteria: VehicleFilter) -> QuerySet[Vehicle]:
    vehicles = Vehicle.objects.all()
    text = criteria.text.strip()
    if text:
        try:
            vehicles = vehicles.filter(
                registration_key__contains=registration_key(text)
            )
        except InvalidRegistration:
            pass  # only separators typed: nothing to match on
    if criteria.status is not None:
        vehicles = vehicles.filter(status=criteria.status)
    if criteria.category_id is not None:
        vehicles = vehicles.filter(category__public_id=criteria.category_id)
    if criteria.location_id is not None:
        vehicles = vehicles.filter(home_location__public_id=criteria.location_id)
    return vehicles


def _row(vehicle: Vehicle) -> VehicleRow:
    return VehicleRow(
        public_id=vehicle.public_id,
        registration_no=vehicle.registration_no,
        category_id=vehicle.category.public_id,
        category_name=vehicle.category.name,
        location_id=vehicle.home_location.public_id,
        location_name=vehicle.home_location.name,
        model_year=vehicle.model_year,
        colour=vehicle.colour,
        status=VehicleStatus(vehicle.status),
        odometer_km=vehicle.odometer_km,
        blocked_until=vehicle.blocked_until,  # type: ignore[attr-defined]
    )


def _block_row(block: VehicleBlock, now: datetime) -> BlockRow:
    period = from_tstzrange(block.period)
    return BlockRow(
        public_id=block.public_id,
        period=period,
        reason=BlockReason(block.reason),
        note=block.note,
        running=period.contains(now),
    )
