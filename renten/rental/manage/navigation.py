"""The ``/manage/`` sidebar: every section of the system design's part C,
shown to the roles that may use it. Sections not built yet have no URL
name and render as "soon" (not a link)."""

from __future__ import annotations

from dataclasses import dataclass

from django.utils.functional import Promise
from django.utils.translation import gettext_lazy as _

from renten.rental.accounts.services import StaffActor
from renten.shared.permissions import (
    BILLING_MANAGE,
    BOOKINGS_CREATE,
    BOOKINGS_VIEW,
    FLEET_MANAGE,
    PRICING_MANAGE,
    REPORTS_VIEW,
    STAFF_MANAGE,
)


@dataclass(frozen=True, slots=True)
class Section:
    key: str
    label: str | Promise
    permission: str
    url_name: str | None = None  # None: not built yet


SECTIONS = (
    Section("dashboard", _("Dashboard"), BOOKINGS_VIEW, "manage:dashboard"),
    Section("bookings", _("Bookings"), BOOKINGS_VIEW, "manage:bookings"),
    Section("new_booking", _("New booking"), BOOKINGS_CREATE, "manage:new_booking"),
    Section("calendar", _("Calendar"), BOOKINGS_VIEW),
    Section("customers", _("Customers"), BOOKINGS_VIEW),
    Section("cars", _("Cars"), FLEET_MANAGE, "manage:cars"),
    Section("pricing", _("Pricing"), PRICING_MANAGE),
    Section("reports", _("Reports"), REPORTS_VIEW),
    Section("settings", _("Settings"), STAFF_MANAGE),
    Section("billing", _("Billing"), BILLING_MANAGE),
)


def sections_for(actor: StaffActor) -> list[Section]:
    return [section for section in SECTIONS if actor.can(section.permission)]
