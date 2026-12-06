"""Input parsing for ``/manage/`` pages. Rules live in services; forms only
turn text into typed values. Views run under the company time zone, so
datetime fields read as Dhaka time."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Any, cast
from uuid import UUID

from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.utils.translation import gettext_lazy as _

from renten.rental.bookings.domain import BookingStatus
from renten.rental.bookings.selectors import BookingFilter
from renten.rental.fleet.services import CategoryRow, LocationRow
from renten.rental.manage.dashboard import BUSINESS_TZ
from renten.rental.manage.templatetags.manage_tags import STATUS_LABELS
from renten.rental.pricing.domain.terms import ExtraOffer, ServiceKind
from renten.shared.periods import DateRange

LOCAL_INPUT = "%Y-%m-%dT%H:%M"


class StaffLoginForm(AuthenticationForm):
    """Phone number or email in one box; the accounts backend resolves it.
    The default field would take the length limit of the phone column."""

    username = forms.CharField(max_length=254, strip=True)


class LocalDateTimeInput(forms.DateTimeInput):
    input_type = "datetime-local"

    def __init__(self) -> None:
        super().__init__(format=LOCAL_INPUT)


class StyledForm(forms.Form):
    """Gives every input the shared ``field-input`` look."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.style()

    def style(self) -> None:
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "field-input w-full")


class TripForm(StyledForm):
    pickup = forms.DateTimeField(
        label=_("Pickup"), input_formats=[LOCAL_INPUT], widget=LocalDateTimeInput()
    )
    return_at = forms.DateTimeField(
        label=_("Return"), input_formats=[LOCAL_INPUT], widget=LocalDateTimeInput()
    )
    service = forms.ChoiceField(
        label=_("Service"),
        choices=[
            (ServiceKind.SELF_DRIVE.value, _("Self drive")),
            (ServiceKind.CHAUFFEUR.value, _("With driver")),
        ],
        initial=ServiceKind.SELF_DRIVE.value,
    )

    def clean(self) -> dict[str, Any]:
        data = super().clean() or {}
        pickup, return_at = data.get("pickup"), data.get("return_at")
        if pickup and return_at and return_at <= pickup:
            self.add_error("return_at", _("Return must be after pickup."))
        return data

    @property
    def period(self) -> DateRange:
        return DateRange(self.cleaned_data["pickup"], self.cleaned_data["return_at"])

    @property
    def service_kind(self) -> ServiceKind:
        return ServiceKind(self.cleaned_data["service"])


def extra_field_name(extra_id: UUID) -> str:
    return f"extra_{extra_id.hex}"


CASH = "cash"
ONLINE = "online"


class CounterBookingForm(StyledForm):
    phone = forms.CharField(
        label=_("Customer's mobile number"),
        max_length=20,
        widget=forms.TextInput(attrs={"inputmode": "tel", "autocomplete": "off"}),
    )
    name = forms.CharField(
        label=_("Customer's name"),
        max_length=150,
        required=False,
        help_text=_("Needed only for a new customer."),
    )

    payment = forms.ChoiceField(
        label=_("Payment"),
        choices=[
            (CASH, _("Cash at the counter: confirm now")),
            (ONLINE, _("Online payment link: hold the car for 15 minutes")),
        ],
        initial=CASH,
        widget=forms.RadioSelect,
    )

    def __init__(
        self,
        *args: Any,
        extras: list[ExtraOffer],
        online: bool = False,
        **kwargs: Any,
    ) -> None:
        super().__init__(*args, **kwargs)
        if not online:
            # No gateway set up: cash only, and the choice is not shown.
            del self.fields["payment"]
        self.extras = extras
        for extra in extras:
            self.fields[extra_field_name(extra.extra_id)] = forms.IntegerField(
                label=extra.name, min_value=0, max_value=extra.max_qty, initial=0
            )
        self.style()

    def style(self) -> None:
        for name, field in self.fields.items():
            if name != "payment":
                field.widget.attrs.setdefault("class", "field-input w-full")

    @property
    def pay_online(self) -> bool:
        return self.cleaned_data.get("payment") == ONLINE

    def quantities(self) -> dict[UUID, int]:
        return {
            extra.extra_id: self.cleaned_data.get(extra_field_name(extra.extra_id)) or 0
            for extra in self.extras
        }

    def extra_fields(self) -> list[forms.BoundField]:
        return [self[extra_field_name(extra.extra_id)] for extra in self.extras]


class DateInput(forms.DateInput):
    input_type = "date"

    def __init__(self) -> None:
        super().__init__(format="%Y-%m-%d")


def _start_of(day: date) -> datetime:
    return datetime.combine(day, time(), BUSINESS_TZ)


def _uuid_or_none(value: str) -> UUID | None:
    return UUID(value) if value else None


class BookingSearchForm(StyledForm):
    """The booking list's filters (T7). Every field is optional; dates are
    whole days in the company's time zone."""

    q = forms.CharField(
        label=_("Search"),
        max_length=100,
        required=False,
        widget=forms.TextInput(
            attrs={
                "type": "search",
                "placeholder": _("Reference, name, phone or registration"),
            }
        ),
    )
    status = forms.ChoiceField(label=_("Status"), required=False)
    trip_from = forms.DateField(
        label=_("Trip from"), required=False, widget=DateInput()
    )
    trip_to = forms.DateField(label=_("Trip to"), required=False, widget=DateInput())
    car_type = forms.ChoiceField(label=_("Car type"), required=False)
    location = forms.ChoiceField(label=_("Location"), required=False)

    def __init__(
        self,
        *args: Any,
        categories: list[CategoryRow],
        locations: list[LocationRow],
        **kwargs: Any,
    ) -> None:
        super().__init__(*args, **kwargs)
        self._offer(
            "status", [(status.value, label) for status, label in STATUS_LABELS.items()]
        )
        self._offer("car_type", [(str(c.public_id), c.name) for c in categories])
        self._offer("location", [(str(loc.public_id), loc.name) for loc in locations])
        # One branch needs no location filter.
        self.show_location = len(locations) > 1

    def _offer(self, name: str, choices: list[tuple[str, Any]]) -> None:
        field = cast(forms.ChoiceField, self.fields[name])
        field.choices = [("", _("Any")), *choices]

    def clean(self) -> dict[str, Any]:
        data = super().clean() or {}
        start, end = data.get("trip_from"), data.get("trip_to")
        if start and end and end < start:
            self.add_error("trip_to", _("The end date must not be before the start."))
        return data

    @property
    def criteria(self) -> BookingFilter:
        data = self.cleaned_data
        trip_to: date | None = data["trip_to"]
        return BookingFilter(
            text=data["q"].strip(),
            status=BookingStatus(data["status"]) if data["status"] else None,
            trip_from=_start_of(data["trip_from"]) if data["trip_from"] else None,
            # The whole last day counts.
            trip_to=_start_of(trip_to + timedelta(days=1)) if trip_to else None,
            category_id=_uuid_or_none(data["car_type"]),
            location_id=_uuid_or_none(data["location"]),
        )
