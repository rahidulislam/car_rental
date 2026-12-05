from django import template
from django.utils.functional import Promise
from django.utils.translation import gettext_lazy as _

from renten.rental.bookings.domain import BookingStatus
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
