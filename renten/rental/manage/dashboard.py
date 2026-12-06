"""The dashboard home page's data (T11): today's pickups and returns, how
busy the fleet is, this month's booked value and a to-do list.

Composes other contexts' read services; holds no rules of its own beyond
which tiles an actor sees.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from enum import StrEnum
from zoneinfo import ZoneInfo

from renten.rental.accounts.services import StaffActor
from renten.rental.bookings.selectors import BookingQueries, BookingRow
from renten.rental.customers.services import CustomerService
from renten.rental.fleet.services import FleetService
from renten.shared.clock import Clock
from renten.shared.money import Money
from renten.shared.periods import DateRange
from renten.shared.permissions import CUSTOMERS_REVIEW_KYC, REPORTS_VIEW

# The company's local time decides "today" and "this month". Per-tenant time
# zones arrive with tenants (Phase 2).
BUSINESS_TZ = ZoneInfo("Asia/Dhaka")


class TodoKind(StrEnum):
    OVERDUE_RETURN = "overdue_return"
    LATE_PICKUP = "late_pickup"
    KYC_REVIEW = "kyc_review"
    OPEN_HOLD = "open_hold"


@dataclass(frozen=True, slots=True)
class TodoItem:
    kind: TodoKind
    count: int
    urgent: bool
    bookings: tuple[BookingRow, ...] = ()


@dataclass(frozen=True, slots=True)
class FleetUse:
    active: int
    booked: int
    blocked: int

    @property
    def percent(self) -> int | None:
        """Booked share of rentable cars, rounded down; ``None`` with no cars."""
        if self.active == 0:
            return None
        return min(100, self.booked * 100 // self.active)


@dataclass(frozen=True, slots=True)
class Dashboard:
    today: date
    now: datetime
    pickups: tuple[BookingRow, ...]
    returns: tuple[BookingRow, ...]
    fleet: FleetUse
    booked_this_month: Money | None  # None: the actor may not see reports
    todo: tuple[TodoItem, ...]

    @property
    def pickups_left(self) -> int:
        return sum(1 for row in self.pickups if row.status == "CONFIRMED")

    @property
    def returns_left(self) -> int:
        return sum(1 for row in self.returns if row.status == "PICKED_UP")


def day_window(day: date) -> DateRange:
    start = datetime.combine(day, time(), BUSINESS_TZ)
    return DateRange(
        start, datetime.combine(day + timedelta(days=1), time(), BUSINESS_TZ)
    )


def month_window(day: date) -> DateRange:
    first = day.replace(day=1)
    following = (first + timedelta(days=32)).replace(day=1)
    return DateRange(
        datetime.combine(first, time(), BUSINESS_TZ),
        datetime.combine(following, time(), BUSINESS_TZ),
    )


class DashboardService:
    def __init__(
        self,
        clock: Clock,
        bookings: BookingQueries | None = None,
        fleet: FleetService | None = None,
        customers: CustomerService | None = None,
    ) -> None:
        self.clock = clock
        self.bookings = bookings or BookingQueries(clock)
        self.fleet = fleet or FleetService(clock)
        self.customers = customers or CustomerService(clock)

    def build(self, actor: StaffActor) -> Dashboard:
        now = self.clock.now()
        today = now.astimezone(BUSINESS_TZ).date()
        window = day_window(today)
        counts = self.fleet.fleet_counts(actor, now)
        return Dashboard(
            today=today,
            now=now,
            pickups=tuple(self.bookings.pickups(actor, window)),
            returns=tuple(self.bookings.returns(actor, window)),
            fleet=FleetUse(
                active=counts.active,
                booked=self.bookings.vehicles_booked_at(actor, now),
                blocked=counts.blocked,
            ),
            booked_this_month=(
                self.bookings.booked_value(actor, month_window(today))
                if actor.can(REPORTS_VIEW)
                else None
            ),
            todo=self._todo(actor),
        )

    def _todo(self, actor: StaffActor) -> tuple[TodoItem, ...]:
        overdue = self.bookings.overdue_returns(actor)
        late = self.bookings.late_pickups(actor)
        items = [
            TodoItem(TodoKind.OVERDUE_RETURN, len(overdue), True, tuple(overdue)),
            TodoItem(TodoKind.LATE_PICKUP, len(late), True, tuple(late)),
        ]
        if actor.can(CUSTOMERS_REVIEW_KYC):
            pending = self.customers.pending_document_count(actor)
            items.append(TodoItem(TodoKind.KYC_REVIEW, pending, False))
        holds = self.bookings.open_hold_count(actor)
        items.append(TodoItem(TodoKind.OPEN_HOLD, holds, False))
        return tuple(item for item in items if item.count)
