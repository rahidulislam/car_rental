"""``/manage/cars/``: the car list, adding and correcting cars, status,
odometer and blocks (FR-01, FR-10)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from django.contrib import messages
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.http import urlencode
from django.utils.translation import gettext as _
from django.views.decorators.http import (
    require_GET,
    require_http_methods,
    require_POST,
)

from renten.rental.accounts.services import StaffActor
from renten.rental.fleet.domain import (
    EARLIEST_MODEL_YEAR,
    InvalidRegistration,
    InvalidVehicleData,
    allowed_status_changes,
)
from renten.rental.fleet.selectors import FleetQueries, VehicleDetail
from renten.rental.fleet.services import (
    BlockAlreadyOver,
    DuplicateRegistration,
    FleetService,
    VehicleAlreadyBlocked,
    VehicleHasBookings,
)
from renten.rental.manage import views
from renten.rental.manage.car_forms import (
    BlockForm,
    CarForm,
    CarSearchForm,
    OdometerForm,
    StatusForm,
)
from renten.rental.manage.views import page, page_number, staff_only
from renten.shared.permissions import BOOKINGS_VIEW, FLEET_MANAGE, authorize


def _choices(fleet: FleetService) -> dict[str, Any]:
    return {"categories": fleet.categories(), "locations": fleet.locations()}


@require_GET
@staff_only
def cars(request: HttpRequest, actor: StaffActor) -> HttpResponse:
    authorize(actor, FLEET_MANAGE)  # also when the filters do not parse
    fleet = FleetService(views.clock())
    queries = FleetQueries(views.clock())
    choices = _choices(fleet)
    form = CarSearchForm(request.GET, **choices)
    criteria = form.criteria if form.is_valid() else None
    found = (
        None
        if criteria is None
        else queries.vehicles(actor, criteria, page_number(request.GET.get("page")))
    )
    filters = request.GET.copy()
    filters.pop("page", None)
    return page(
        request,
        actor,
        "manage/cars.html",
        "cars",
        {
            "form": form,
            "found": found,
            "summary": queries.summary(actor),
            "filtered": criteria is not None and not criteria.is_empty,
            "filters": filters.urlencode(),
            "can_add": bool(choices["categories"] and choices["locations"]),
        },
    )


def _car_form_error(form: CarForm, error: Exception) -> None:
    if isinstance(error, DuplicateRegistration):
        form.add_error(
            "registration_no", _("Another car already has this registration number.")
        )
    elif isinstance(error, InvalidRegistration):
        form.add_error("registration_no", _("Enter the registration number."))
    elif isinstance(error, VehicleHasBookings):
        form.add_error(
            "car_type",
            _(
                "This car has upcoming bookings, so its car type cannot change "
                "now. Move or cancel those bookings first."
            ),
        )
    else:  # InvalidVehicleData: the model year is out of range
        form.add_error(
            "model_year",
            _("Enter a year from %(first)s to %(last)s.")
            % {"first": EARLIEST_MODEL_YEAR, "last": views.clock().now().year + 1},
        )


@require_http_methods(["GET", "POST"])
@staff_only
def new_car(request: HttpRequest, actor: StaffActor) -> HttpResponse:
    authorize(actor, FLEET_MANAGE)
    fleet = FleetService(views.clock())
    form = CarForm(request.POST or None, **_choices(fleet))
    if form.is_valid():
        data = form.cleaned_data
        try:
            vehicle = fleet.add_vehicle(
                actor,
                category_id=form.category_id,
                home_location_id=form.location_id,
                registration_no=data["registration_no"],
                model_year=data["model_year"],
                colour=data["colour"].strip(),
                odometer_km=data["odometer_km"] or 0,
            )
        except (
            DuplicateRegistration,
            InvalidRegistration,
            InvalidVehicleData,
        ) as error:
            _car_form_error(form, error)
        else:
            messages.success(
                request,
                _("%(car)s is in the fleet and can be booked.")
                % {"car": vehicle.registration_no},
            )
            return redirect("manage:car", vehicle_id=vehicle.public_id)
    return page(
        request, actor, "manage/car_form.html", "cars", {"form": form, "car": None}
    )


@require_http_methods(["GET", "POST"])
@staff_only
def edit_car(request: HttpRequest, actor: StaffActor, vehicle_id: UUID) -> HttpResponse:
    fleet = FleetService(views.clock())
    car = FleetQueries(views.clock()).vehicle(actor, vehicle_id).vehicle
    form = CarForm(request.POST or None, editing=car, **_choices(fleet))
    if form.is_valid():
        data = form.cleaned_data
        try:
            fleet.update_vehicle(
                actor,
                vehicle_id,
                category_id=form.category_id,
                home_location_id=form.location_id,
                registration_no=data["registration_no"],
                model_year=data["model_year"],
                colour=data["colour"],
            )
        except (
            DuplicateRegistration,
            InvalidRegistration,
            InvalidVehicleData,
            VehicleHasBookings,
        ) as error:
            _car_form_error(form, error)
        else:
            messages.success(request, _("Car details saved."))
            return redirect("manage:car", vehicle_id=vehicle_id)
    return page(
        request, actor, "manage/car_form.html", "cars", {"form": form, "car": car}
    )


def _car_page(
    request: HttpRequest,
    actor: StaffActor,
    vehicle_id: UUID,
    *,
    status_form: StatusForm | None = None,
    odometer_form: OdometerForm | None = None,
    block_form: BlockForm | None = None,
) -> HttpResponse:
    detail = FleetQueries(views.clock()).vehicle(actor, vehicle_id)
    allowed = allowed_status_changes(detail.vehicle.status)
    return page(
        request,
        actor,
        "manage/car.html",
        "cars",
        {
            "c": detail,
            "status_form": status_form
            or (StatusForm(allowed=allowed) if allowed else None),
            "odometer_form": odometer_form
            or OdometerForm(initial={"km": detail.vehicle.odometer_km}),
            "block_form": block_form or BlockForm(),
            "bookings_url": _bookings_url(actor, detail),
        },
    )


def _bookings_url(actor: StaffActor, detail: VehicleDetail) -> str | None:
    if not actor.can(BOOKINGS_VIEW):
        return None
    query = urlencode({"q": detail.vehicle.registration_no})
    return f"{reverse('manage:bookings')}?{query}"


@require_GET
@staff_only
def car(request: HttpRequest, actor: StaffActor, vehicle_id: UUID) -> HttpResponse:
    return _car_page(request, actor, vehicle_id)


@require_POST
@staff_only
def car_status(
    request: HttpRequest, actor: StaffActor, vehicle_id: UUID
) -> HttpResponse:
    detail = FleetQueries(views.clock()).vehicle(actor, vehicle_id)
    form = StatusForm(
        request.POST, allowed=allowed_status_changes(detail.vehicle.status)
    )
    if form.is_valid():
        try:
            FleetService(views.clock()).change_vehicle_status(
                actor, vehicle_id, form.new_status
            )
        except VehicleHasBookings:
            form.add_error(
                "status",
                _("This car has upcoming bookings. Move or cancel them first."),
            )
        else:
            messages.success(request, _("Status changed."))
            return redirect("manage:car", vehicle_id=vehicle_id)
    return _car_page(request, actor, vehicle_id, status_form=form)


@require_POST
@staff_only
def car_odometer(
    request: HttpRequest, actor: StaffActor, vehicle_id: UUID
) -> HttpResponse:
    form = OdometerForm(request.POST)
    if form.is_valid():
        try:
            FleetService(views.clock()).record_odometer(
                actor, vehicle_id, form.cleaned_data["km"]
            )
        except InvalidVehicleData:
            form.add_error(
                "km",
                _("The odometer cannot go back from its last reading."),
            )
        else:
            messages.success(request, _("Odometer reading saved."))
            return redirect("manage:car", vehicle_id=vehicle_id)
    return _car_page(request, actor, vehicle_id, odometer_form=form)


@require_POST
@staff_only
def car_block(
    request: HttpRequest, actor: StaffActor, vehicle_id: UUID
) -> HttpResponse:
    form = BlockForm(request.POST)
    if form.is_valid():
        try:
            FleetService(views.clock()).block_vehicle(
                actor,
                vehicle_id,
                period=form.period,
                reason=form.block_reason,
                note=form.cleaned_data["note"].strip(),
            )
        except BlockAlreadyOver:
            form.add_error("end", _("A block must end later than now."))
        except VehicleHasBookings:
            form.add_error(
                None,
                _(
                    "The car is booked during these times. Move the booking to "
                    "another car first, or pick other times."
                ),
            )
        except VehicleAlreadyBlocked:
            form.add_error(
                None, _("The car is already blocked during part of these times.")
            )
        else:
            messages.success(
                request, _("Blocked. The car cannot be booked during these times.")
            )
            return redirect("manage:car", vehicle_id=vehicle_id)
    return _car_page(request, actor, vehicle_id, block_form=form)


@require_POST
@staff_only
def cancel_car_block(
    request: HttpRequest, actor: StaffActor, vehicle_id: UUID, block_id: UUID
) -> HttpResponse:
    detail = FleetQueries(views.clock()).vehicle(actor, vehicle_id)
    if all(block.public_id != block_id for block in detail.blocks):
        raise Http404("no such block on this car")
    try:
        FleetService(views.clock()).cancel_block(actor, block_id)
    except BlockAlreadyOver:
        messages.error(request, _("This block has already ended, so it stays."))
    else:
        messages.success(request, _("Block removed. The car can be booked again."))
    return redirect("manage:car", vehicle_id=vehicle_id)
