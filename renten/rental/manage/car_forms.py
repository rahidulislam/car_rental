"""Input parsing for the ``/manage/cars/`` pages (FR-01, FR-10). Rules live
in the fleet services; forms only turn text into typed values."""

from __future__ import annotations

from typing import Any, cast
from uuid import UUID

from django import forms
from django.utils.translation import gettext_lazy as _

from renten.rental.fleet.domain import (
    EARLIEST_MODEL_YEAR,
    MAX_BAGS,
    MAX_SEATS,
    BlockReason,
    Fuel,
    Transmission,
    VehicleKind,
    VehicleStatus,
)
from renten.rental.fleet.selectors import VehicleFilter, VehicleRow
from renten.rental.fleet.services import CategoryRow, LocationRow
from renten.rental.manage.forms import LOCAL_INPUT, LocalDateTimeInput, StyledForm
from renten.rental.manage.templatetags.manage_tags import (
    BLOCK_REASON_LABELS,
    FUEL_LABELS,
    KIND_LABELS,
    TRANSMISSION_LABELS,
    VEHICLE_STATUS_LABELS,
)
from renten.shared.periods import DateRange


def _uuid_or_none(value: str) -> UUID | None:
    return UUID(value) if value else None


def _set_choices(
    form: forms.Form, name: str, choices: list[tuple[str, Any]], blank: Any = None
) -> None:
    field = cast(forms.ChoiceField, form.fields[name])
    field.choices = [("", blank), *choices] if blank is not None else choices


class CarSearchForm(StyledForm):
    q = forms.CharField(
        label=_("Registration"),
        max_length=40,
        required=False,
        widget=forms.TextInput(
            attrs={"type": "search", "placeholder": _("e.g. Dhaka Metro-Ga 12-3456")}
        ),
    )
    status = forms.ChoiceField(label=_("Status"), required=False)
    car_type = forms.ChoiceField(label=_("Car type"), required=False)
    location = forms.ChoiceField(label=_("Home location"), required=False)

    def __init__(
        self,
        *args: Any,
        categories: list[CategoryRow],
        locations: list[LocationRow],
        **kwargs: Any,
    ) -> None:
        super().__init__(*args, **kwargs)
        _set_choices(
            self,
            "status",
            [(s.value, label) for s, label in VEHICLE_STATUS_LABELS.items()],
            _("Any"),
        )
        _set_choices(
            self, "car_type", [(str(c.public_id), c.name) for c in categories], _("Any")
        )
        _set_choices(
            self,
            "location",
            [(str(loc.public_id), loc.name) for loc in locations],
            _("Any"),
        )
        self.show_location = len(locations) > 1

    @property
    def criteria(self) -> VehicleFilter:
        data = self.cleaned_data
        return VehicleFilter(
            text=data["q"].strip(),
            status=VehicleStatus(data["status"]) if data["status"] else None,
            category_id=_uuid_or_none(data["car_type"]),
            location_id=_uuid_or_none(data["location"]),
        )


class CarForm(StyledForm):
    """Add a car, or correct its details."""

    registration_no = forms.CharField(
        label=_("Registration number"),
        max_length=40,
        help_text=_("As on the number plate, e.g. Dhaka Metro-Ga 12-3456."),
    )
    car_type = forms.ChoiceField(label=_("Car type"))
    location = forms.ChoiceField(label=_("Home location"))
    model_year = forms.IntegerField(
        label=_("Model year"), min_value=EARLIEST_MODEL_YEAR
    )
    colour = forms.CharField(label=_("Colour"), max_length=30, required=False)
    odometer_km = forms.IntegerField(
        label=_("Odometer (km)"), min_value=0, initial=0, required=False
    )

    def __init__(
        self,
        *args: Any,
        categories: list[CategoryRow],
        locations: list[LocationRow],
        editing: VehicleRow | None = None,
        **kwargs: Any,
    ) -> None:
        if editing is not None:
            kwargs.setdefault(
                "initial",
                {
                    "registration_no": editing.registration_no,
                    "car_type": str(editing.category_id),
                    "location": str(editing.location_id),
                    "model_year": editing.model_year,
                    "colour": editing.colour,
                },
            )
        super().__init__(*args, **kwargs)
        _set_choices(
            self,
            "car_type",
            [(str(c.public_id), c.name) for c in categories],
            _("Choose a car type"),
        )
        _set_choices(
            self,
            "location",
            [(str(loc.public_id), loc.name) for loc in locations],
            None if len(locations) == 1 else _("Choose a location"),
        )
        if editing is not None:
            # The odometer only moves forward, from its own form.
            del self.fields["odometer_km"]

    @property
    def category_id(self) -> UUID:
        return UUID(self.cleaned_data["car_type"])

    @property
    def location_id(self) -> UUID:
        return UUID(self.cleaned_data["location"])


class StatusForm(StyledForm):
    status = forms.ChoiceField(label=_("New status"))
    confirm = forms.BooleanField(
        label=_("I understand that a retired car cannot come back."),
        required=False,
    )

    def __init__(self, *args: Any, allowed: list[VehicleStatus], **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        _set_choices(
            self, "status", [(s.value, VEHICLE_STATUS_LABELS[s]) for s in allowed]
        )
        self.fields["confirm"].widget.attrs["class"] = "size-5 accent-accent"

    def clean(self) -> dict[str, Any]:
        data = super().clean() or {}
        if data.get("status") == VehicleStatus.RETIRED and not data.get("confirm"):
            self.add_error("confirm", _("Tick this box to retire the car."))
        return data

    @property
    def new_status(self) -> VehicleStatus:
        return VehicleStatus(self.cleaned_data["status"])


class OdometerForm(StyledForm):
    km = forms.IntegerField(label=_("Odometer now (km)"), min_value=0)


class BlockForm(StyledForm):
    start = forms.DateTimeField(
        label=_("From"), input_formats=[LOCAL_INPUT], widget=LocalDateTimeInput()
    )
    end = forms.DateTimeField(
        label=_("Until"), input_formats=[LOCAL_INPUT], widget=LocalDateTimeInput()
    )
    reason = forms.ChoiceField(
        label=_("Reason"),
        choices=[(r.value, label) for r, label in BLOCK_REASON_LABELS.items()],
    )
    note = forms.CharField(
        label=_("Note"),
        max_length=500,
        required=False,
        widget=forms.TextInput(attrs={"placeholder": _("e.g. Brake pads, Rangs")}),
    )

    def clean(self) -> dict[str, Any]:
        data = super().clean() or {}
        start, end = data.get("start"), data.get("end")
        if start and end and end <= start:
            self.add_error("end", _("The end must be after the start."))
        return data

    @property
    def period(self) -> DateRange:
        return DateRange(self.cleaned_data["start"], self.cleaned_data["end"])

    @property
    def block_reason(self) -> BlockReason:
        return BlockReason(self.cleaned_data["reason"])


class CarTypeForm(StyledForm):
    """Add a car type, or correct its details (FR-01)."""

    name = forms.CharField(
        label=_("Name"),
        max_length=100,
        help_text=_("What customers book, e.g. Toyota Noah or similar."),
    )
    kind = forms.ChoiceField(
        label=_("Kind"), choices=[(k.value, v) for k, v in KIND_LABELS.items()]
    )
    seats = forms.IntegerField(label=_("Seats"), min_value=1, max_value=MAX_SEATS)
    bags = forms.IntegerField(
        label=_("Bags"), min_value=0, max_value=MAX_BAGS, initial=0
    )
    transmission = forms.ChoiceField(
        label=_("Gearbox"),
        choices=[(t.value, v) for t, v in TRANSMISSION_LABELS.items()],
    )
    fuel = forms.ChoiceField(
        label=_("Fuel"), choices=[(f.value, v) for f, v in FUEL_LABELS.items()]
    )
    description = forms.CharField(
        label=_("Description"),
        required=False,
        max_length=2000,
        widget=forms.Textarea(attrs={"rows": 4}),
        help_text=_("Shown on the car page. Leave empty if you have nothing to add."),
    )

    def __init__(
        self, *args: Any, editing: CategoryRow | None = None, **kwargs: Any
    ) -> None:
        if editing is not None:
            kwargs.setdefault(
                "initial",
                {
                    "name": editing.name,
                    "kind": editing.kind.value,
                    "seats": editing.seats,
                    "bags": editing.bags,
                    "transmission": editing.transmission.value,
                    "fuel": editing.fuel.value,
                    "description": editing.description,
                },
            )
        super().__init__(*args, **kwargs)

    @property
    def details(self) -> dict[str, Any]:
        """Keyword arguments for ``create_category`` and ``update_category``."""
        data = self.cleaned_data
        return {
            "name": data["name"],
            "kind": VehicleKind(data["kind"]),
            "seats": data["seats"],
            "bags": data["bags"] or 0,
            "transmission": Transmission(data["transmission"]),
            "fuel": Fuel(data["fuel"]),
            "description": data["description"],
        }


# What the photo picker offers; the service checks the bytes themselves.
PHOTO_TYPES = "image/jpeg,image/png,image/webp"


class PhotoForm(StyledForm):
    photo = forms.FileField(
        label=_("New photo"),
        help_text=_(
            "JPEG, PNG or WebP, up to 10 MB. A landscape photo (4:3) of the "
            "whole car on a plain background looks best."
        ),
        widget=forms.FileInput(
            attrs={
                "accept": PHOTO_TYPES,
                "class": "field-input w-full py-2 file:mr-3 file:min-h-9 "
                "file:rounded-lg file:border-0 file:bg-panel-soft file:px-3 "
                "file:font-semibold file:text-ink",
            }
        ),
    )
