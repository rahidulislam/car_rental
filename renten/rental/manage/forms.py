"""Input parsing for ``/manage/`` pages. Rules live in services; forms only
turn text into typed values. Views run under the company time zone, so
datetime fields read as Dhaka time."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from django import forms
from django.utils.translation import gettext_lazy as _

from renten.rental.pricing.domain.terms import ExtraOffer, ServiceKind
from renten.shared.periods import DateRange

LOCAL_INPUT = "%Y-%m-%dT%H:%M"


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
