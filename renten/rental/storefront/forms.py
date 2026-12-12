"""Input parsing for the customer site. Rules live in services; forms only
turn text into typed values. Views run under the company time zone, so
datetime fields read as Dhaka time."""

from __future__ import annotations

from typing import Any

from django import forms
from django.utils.translation import gettext_lazy as _

from renten.rental.pricing.domain.terms import ServiceKind
from renten.shared.periods import DateRange

LOCAL_INPUT = "%Y-%m-%dT%H:%M"


class LocalDateTimeInput(forms.DateTimeInput):
    input_type = "datetime-local"

    def __init__(self) -> None:
        super().__init__(format=LOCAL_INPUT, attrs={"class": "field-input w-full"})


class TripSearchForm(forms.Form):
    """The trip a visitor wants: read from the query string (GET)."""

    service = forms.ChoiceField(
        label=_("Service"),
        choices=[
            (ServiceKind.CHAUFFEUR.value, _("With driver")),
            (ServiceKind.SELF_DRIVE.value, _("Self drive")),
        ],
        initial=ServiceKind.CHAUFFEUR.value,
        widget=forms.RadioSelect(attrs={"class": "sr-only"}),
    )
    pickup = forms.DateTimeField(
        label=_("Pickup"), input_formats=[LOCAL_INPUT], widget=LocalDateTimeInput()
    )
    return_at = forms.DateTimeField(
        label=_("Return"), input_formats=[LOCAL_INPUT], widget=LocalDateTimeInput()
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


class GuestForm(forms.Form):
    """Who is booking (guest checkout): sent by POST with the trip in the
    query string. Rules on phone numbers live in the customers service."""

    name = forms.CharField(
        label=_("Full name"),
        max_length=150,
        widget=forms.TextInput(
            attrs={"class": "field-input w-full", "autocomplete": "name"}
        ),
    )
    phone = forms.CharField(
        label=_("Mobile number"),
        max_length=20,
        widget=forms.TextInput(
            attrs={
                "class": "field-input w-full",
                "autocomplete": "tel",
                "inputmode": "tel",
                "placeholder": "01XXXXXXXXX",
            }
        ),
    )
    email = forms.EmailField(
        label=_("Email"),
        help_text=_("For your booking details."),
        widget=forms.EmailInput(
            attrs={"class": "field-input w-full", "autocomplete": "email"}
        ),
    )


class MyBookingsForm(forms.Form):
    email = forms.EmailField(
        label=_("Email you booked with"),
        widget=forms.EmailInput(
            attrs={"class": "field-input w-full", "autocomplete": "email"}
        ),
    )
