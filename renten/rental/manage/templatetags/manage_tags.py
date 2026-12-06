from typing import Protocol

from django import template
from django.utils.functional import Promise
from django.utils.translation import gettext_lazy as _

from renten.rental.bookings.domain import BookingStatus
from renten.rental.payments.domain import PaymentStatus
from renten.shared.formatting import format_taka
from renten.shared.money import Money

register = template.Library()

STATUS_LABELS: dict[BookingStatus, Promise] = {
    BookingStatus.HELD: _("On hold"),
    BookingStatus.CONFIRMED: _("Confirmed"),
    BookingStatus.EXPIRED: _("Expired"),
    BookingStatus.CANCELLED: _("Cancelled"),
    BookingStatus.PICKED_UP: _("Picked up"),
    BookingStatus.RETURNED: _("Returned"),
    BookingStatus.CLOSED: _("Closed"),
}


@register.filter
def taka(amount: Money | None) -> str:
    return "" if amount is None else format_taka(amount)


@register.filter
def status_label(status: BookingStatus) -> str:
    return str(STATUS_LABELS[status])


# Full class names, so the Tailwind build finds them in this file.
STATUS_BADGES: dict[BookingStatus, str] = {
    BookingStatus.HELD: "bg-panel-soft text-muted",
    BookingStatus.CONFIRMED: "bg-info-soft text-info",
    BookingStatus.EXPIRED: "bg-panel-soft text-muted",
    BookingStatus.CANCELLED: "bg-danger-soft text-danger",
    BookingStatus.PICKED_UP: "bg-warn-soft text-warn",
    BookingStatus.RETURNED: "bg-ok-soft text-ok",
    BookingStatus.CLOSED: "bg-ok-soft text-ok",
}


@register.filter
def status_badge(status: BookingStatus) -> str:
    return STATUS_BADGES[status]


class _Line(Protocol):
    kind: str
    label: str
    quantity: int
    charged_days: int
    unit_price: Money


@register.filter
def line_label(line: _Line) -> str:
    """ "5 days × ৳5,000", "Driver, 5 × ৳1,500", "Child seat × 2, 5 days"."""
    unit = format_taka(line.unit_price)
    if line.kind == "RENTAL":
        names = {"day": _("days"), "week": _("weeks"), "month": _("months")}
        return f"{line.quantity} {names.get(line.label, line.label)} × {unit}"
    if line.kind == "CHAUFFEUR":
        return f"{_('Driver')}, {line.quantity} × {unit}"
    if line.charged_days > 1:
        return f"{line.label} × {line.quantity}, {line.charged_days} {_('days')}"
    return f"{line.label} × {line.quantity}"


PAYMENT_LABELS: dict[PaymentStatus, Promise] = {
    PaymentStatus.PENDING: _("Waiting for payment"),
    PaymentStatus.SUCCEEDED: _("Paid"),
    PaymentStatus.FAILED: _("Failed"),
    PaymentStatus.CANCELLED: _("Cancelled by customer"),
    PaymentStatus.REFUND_DUE: _("Refund due"),
}
PAYMENT_BADGES = {
    PaymentStatus.PENDING: "bg-info-soft text-info",
    PaymentStatus.SUCCEEDED: "bg-ok-soft text-ok",
    PaymentStatus.FAILED: "bg-panel-soft text-muted",
    PaymentStatus.CANCELLED: "bg-panel-soft text-muted",
    PaymentStatus.REFUND_DUE: "bg-danger-soft text-danger",
}
REFUND_REASONS: dict[str, Promise] = {
    "CAR_TAKEN": _("paid after the hold ran out and the car was taken"),
    "ALREADY_PAID": _("the booking was already paid"),
    "AMOUNT_MISMATCH": _("the gateway reported a different amount"),
}


@register.filter
def payment_label(status: PaymentStatus) -> str:
    return str(PAYMENT_LABELS[status])


@register.filter
def payment_badge(status: PaymentStatus) -> str:
    return PAYMENT_BADGES[status]


@register.filter
def refund_reason(reason: str) -> str:
    return str(REFUND_REASONS.get(reason, reason))
