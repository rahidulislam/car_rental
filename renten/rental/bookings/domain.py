"""Booking rules. Pure Python: no Django imports (import-linter)."""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

from renten.rental.pricing.domain.quote import Quote
from renten.rental.pricing.domain.terms import CancellationRule
from renten.shared.errors import DomainError
from renten.shared.money import Money
from renten.shared.periods import DateRange

HOLD_TTL = timedelta(minutes=15)  # tenant setting later
# Unpaid holds one customer may have at once, so nobody can lock the fleet
# from the public site; tenant setting later.
MAX_ACTIVE_HOLDS = 2
CLEANING_BUFFER = timedelta(hours=2)  # after return; tenant setting later


class BookingStatus(StrEnum):
    HELD = "HELD"
    CONFIRMED = "CONFIRMED"
    EXPIRED = "EXPIRED"
    CANCELLED = "CANCELLED"
    PICKED_UP = "PICKED_UP"
    RETURNED = "RETURNED"
    CLOSED = "CLOSED"


# Statuses that occupy the vehicle; the exclusion constraint uses the same set.
ACTIVE_STATUSES = frozenset(
    {BookingStatus.HELD, BookingStatus.CONFIRMED, BookingStatus.PICKED_UP}
)


class Channel(StrEnum):
    WEB = "WEB"
    COUNTER = "COUNTER"
    API = "API"


_TRANSITIONS: dict[BookingStatus, frozenset[BookingStatus]] = {
    BookingStatus.HELD: frozenset({BookingStatus.CONFIRMED, BookingStatus.EXPIRED}),
    BookingStatus.CONFIRMED: frozenset(
        {BookingStatus.CANCELLED, BookingStatus.PICKED_UP}
    ),
    BookingStatus.PICKED_UP: frozenset({BookingStatus.RETURNED}),
    BookingStatus.RETURNED: frozenset({BookingStatus.CLOSED}),
    # A verified payment that arrives after the hold lapsed confirms the
    # booking if the vehicle is still free (owner decision, 2026-12-06).
    BookingStatus.EXPIRED: frozenset({BookingStatus.CONFIRMED}),
    BookingStatus.CANCELLED: frozenset(),
    BookingStatus.CLOSED: frozenset(),
}


class InvalidTransition(DomainError):
    pass


def check_transition(current: BookingStatus, new: BookingStatus) -> None:
    if new not in _TRANSITIONS[current]:
        raise InvalidTransition(f"{current} -> {new} is not allowed")


def buffered(period: DateRange) -> DateRange:
    """The time the vehicle is unavailable: the rental plus cleaning after."""
    return DateRange(period.start, period.end + CLEANING_BUFFER)


_REF_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # no 0/O, 1/I/L


def new_booking_ref() -> str:
    """Short, unguessable and easy to read over the phone: ``BK-7KQ2M9XA``."""
    return "BK-" + "".join(secrets.choice(_REF_ALPHABET) for _ in range(8))


# --- cancellation (FR-08) ---------------------------------------------------------


@dataclass(frozen=True, slots=True)
class CancellationRefund:
    """What cancelling at ``cancelled_at`` returns, by the booking's own
    policy snapshot. An entitlement: the payments context refunds it against
    what was actually paid."""

    cancelled_at: datetime
    notice: timedelta  # pickup minus cancelled_at; negative after pickup time
    rule: CancellationRule | None  # None: no rule applies, nothing back
    rental_refund: Money
    deposit_refund: Money

    @property
    def total(self) -> Money:
        return self.rental_refund + self.deposit_refund

    def to_record(self) -> dict[str, object]:
        """JSON-ready; stored on the booking and in the audit entry."""
        return {
            "cancelled_at": self.cancelled_at.isoformat(),
            "notice_seconds": int(self.notice.total_seconds()),
            "rule": (
                None
                if self.rule is None
                else {
                    "hours_before": self.rule.hours_before,
                    "refund_pct": self.rule.refund_pct,
                }
            ),
            "rental_refund_paisa": self.rental_refund.paisa,
            "deposit_refund_paisa": self.deposit_refund.paisa,
            "total_refund_paisa": self.total.paisa,
        }


def applicable_rule(
    rules: tuple[CancellationRule, ...], notice: timedelta
) -> CancellationRule | None:
    """The rule with the largest ``hours_before`` the notice still meets.

    "At least N hours before pickup", so exactly 48 h meets a 48 h rule. With
    no rule met (for example after the pickup time) nothing is refunded.
    """
    met = [r for r in rules if notice >= timedelta(hours=r.hours_before)]
    return max(met, key=lambda r: r.hours_before, default=None)


def cancellation_refund(quote: Quote, cancelled_at: datetime) -> CancellationRefund:
    """Refund for cancelling a booking priced by ``quote`` (FR-08).

    - The rule's percentage applies to everything except the deposit:
      rental, driver and extras (``quote.revenue``).
    - Rounding: down to the whole paisa, so a refund never exceeds the
      percentage.
    - The deposit is always refunded in full.
    """
    notice = quote.period.start - cancelled_at
    rule = applicable_rule(quote.terms.cancellation_rules, notice)
    pct = 0 if rule is None else rule.refund_pct
    rental_refund = Money(quote.revenue.paisa * pct // 100)
    return CancellationRefund(cancelled_at, notice, rule, rental_refund, quote.deposit)
