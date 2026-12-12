"""Template helpers for the customer site."""

from __future__ import annotations

from django import template
from django.http import HttpRequest
from django.urls import translate_url
from django.utils.functional import Promise
from django.utils.translation import gettext_lazy as _
from django.utils.translation import ngettext

from renten.rental.bookings.domain import BookingStatus
from renten.rental.fleet.domain import Fuel, Transmission, VehicleKind
from renten.rental.pricing.domain.quote import LineKind, QuoteLine
from renten.rental.pricing.domain.terms import CancellationRule
from renten.shared.formatting import format_taka
from renten.shared.money import Money

register = template.Library()

LABELS: dict[str, Promise] = {
    VehicleKind.SEDAN: _("Sedan"),
    VehicleKind.SUV: _("SUV"),
    VehicleKind.MICROBUS: _("Microbus"),
    VehicleKind.PREMIUM: _("Premium"),
    Transmission.MANUAL: _("Manual"),
    Transmission.AUTOMATIC: _("Automatic"),
    Fuel.PETROL: _("Petrol"),
    Fuel.OCTANE: _("Octane"),
    Fuel.DIESEL: _("Diesel"),
    Fuel.CNG: _("CNG"),
    Fuel.HYBRID: _("Hybrid"),
    Fuel.ELECTRIC: _("Electric"),
}


@register.filter
def taka(amount: Money | None) -> str:
    return "" if amount is None else format_taka(amount)


@register.filter
def label(value: str) -> str:
    """A fleet enum value in the visitor's language."""
    return str(LABELS.get(value, value))


@register.simple_tag(takes_context=True)
def in_language(context: template.Context, language: str) -> str:
    """This page's URL in ``language``, query string kept."""
    request: HttpRequest = context["request"]
    url = translate_url(request.path, language)
    query = request.GET.urlencode()
    return f"{url}?{query}" if query else url


@register.filter
def line_label(line: QuoteLine) -> str:
    """A price line as the visitor reads it: "৳5,000 × 3 days"."""
    unit = format_taka(line.unit_price)
    count = line.quantity
    if line.kind is LineKind.RENTAL:
        periods = {
            "day": ngettext("%(n)s day", "%(n)s days", count),
            "week": ngettext("%(n)s week", "%(n)s weeks", count),
            "month": ngettext("%(n)s month", "%(n)s months", count),
        }
        return f"{unit} × {periods.get(line.label, line.label) % {'n': count}}"
    if line.kind is LineKind.CHAUFFEUR:
        days = ngettext("%(n)s day", "%(n)s days", count) % {"n": count}
        driver = _("Driver")
        return f"{driver}, {unit} × {days}"
    if line.kind is LineKind.DEPOSIT:
        return str(_("Refundable deposit"))
    return f"{line.label} × {count}"


@register.filter
def cancellation(rule: CancellationRule) -> str:
    """ "Cancel 48 hours or more before pickup: 100% of the rental back".
    Rules come longest notice first, so a 0% rule reads as "later than
    that"."""
    if rule.refund_pct == 0:
        return str(_("Later than that: no refund"))
    if rule.hours_before == 0:
        return str(_("Cancel before pickup: %(pct)s%% of the rental back")) % {
            "pct": rule.refund_pct
        }
    hours = ngettext(
        "Cancel %(n)s hour or more before pickup: %(pct)s%% of the rental back",
        "Cancel %(n)s hours or more before pickup: %(pct)s%% of the rental back",
        rule.hours_before,
    )
    return hours % {"n": rule.hours_before, "pct": rule.refund_pct}


# A customer's view of their booking: (label, badge classes written out in
# full so Tailwind finds them).
BOOKING_STATUSES: dict[str, tuple[Promise, str]] = {
    BookingStatus.HELD: (_("Waiting for payment"), "bg-info-soft text-info"),
    BookingStatus.CONFIRMED: (_("Confirmed"), "bg-ok-soft text-ok"),
    BookingStatus.EXPIRED: (_("Not paid in time"), "bg-panel-soft text-muted"),
    BookingStatus.CANCELLED: (_("Cancelled"), "bg-danger-soft text-danger"),
    BookingStatus.PICKED_UP: (_("On the road"), "bg-warn-soft text-warn"),
    BookingStatus.RETURNED: (_("Returned"), "bg-ok-soft text-ok"),
    BookingStatus.CLOSED: (_("Completed"), "bg-ok-soft text-ok"),
}


@register.filter
def status_label(status: str) -> str:
    return str(BOOKING_STATUSES[status][0])


@register.filter
def status_badge(status: str) -> str:
    return BOOKING_STATUSES[status][1]
