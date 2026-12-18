"""``/manage/cars/types/``: car types (what customers book) with their
photos (FR-01)."""

from __future__ import annotations

from uuid import UUID

from django.contrib import messages
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect
from django.utils.translation import gettext as _
from django.views.decorators.http import (
    require_GET,
    require_http_methods,
    require_POST,
)

from renten.rental.accounts.services import StaffActor
from renten.rental.fleet.domain import MAX_BAGS, MAX_SEATS, InvalidVehicleData
from renten.rental.fleet.selectors import CarTypeRow, FleetQueries
from renten.rental.fleet.services import FleetService
from renten.rental.manage import views
from renten.rental.manage.car_forms import CarTypeForm, PhotoForm
from renten.rental.manage.views import page, staff_only
from renten.shared.permissions import FLEET_MANAGE, authorize
from renten.shared.uploads import RejectedUpload


@require_GET
@staff_only
def car_types(request: HttpRequest, actor: StaffActor) -> HttpResponse:
    rows = FleetQueries(views.clock()).car_types(actor)
    return page(
        request,
        actor,
        "manage/car_types.html",
        "cars",
        {"rows": rows, "missing_photos": sum(not r.category.photo_url for r in rows)},
    )


def _details_error(form: CarTypeForm) -> None:
    form.add_error(
        None,
        _("Check the details: seats must be 1 to %(seats)s and bags 0 to %(bags)s.")
        % {"seats": MAX_SEATS, "bags": MAX_BAGS},
    )


@require_http_methods(["GET", "POST"])
@staff_only
def new_car_type(request: HttpRequest, actor: StaffActor) -> HttpResponse:
    authorize(actor, FLEET_MANAGE)
    form = CarTypeForm(request.POST or None)
    if form.is_valid():
        try:
            category = FleetService(views.clock()).create_category(
                actor, **form.details
            )
        except InvalidVehicleData:
            _details_error(form)
        else:
            messages.success(
                request,
                _("%(name)s added. Now add its photo.") % {"name": category.name},
            )
            return redirect("manage:car_type", category_id=category.public_id)
    return page(
        request,
        actor,
        "manage/car_type_form.html",
        "cars",
        {"form": form, "row": None},
    )


def _car_type_page(
    request: HttpRequest,
    actor: StaffActor,
    category_id: UUID,
    *,
    form: CarTypeForm | None = None,
    photo_form: PhotoForm | None = None,
) -> HttpResponse:
    row: CarTypeRow = FleetQueries(views.clock()).car_type(actor, category_id)
    return page(
        request,
        actor,
        "manage/car_type_form.html",
        "cars",
        {
            "row": row,
            "form": form or CarTypeForm(editing=row.category),
            "photo_form": photo_form or PhotoForm(),
        },
    )


@require_http_methods(["GET", "POST"])
@staff_only
def car_type(
    request: HttpRequest, actor: StaffActor, category_id: UUID
) -> HttpResponse:
    if request.method != "POST":
        return _car_type_page(request, actor, category_id)
    # Read first: an unknown car type is a 404 even when the form is bad.
    current = FleetQueries(views.clock()).car_type(actor, category_id)
    form = CarTypeForm(request.POST, editing=current.category)
    if form.is_valid():
        try:
            FleetService(views.clock()).update_category(
                actor, category_id, **form.details
            )
        except InvalidVehicleData:
            _details_error(form)
        else:
            messages.success(request, _("Car type saved."))
            return redirect("manage:car_type", category_id=category_id)
    return _car_type_page(request, actor, category_id, form=form)


@require_POST
@staff_only
def car_type_photo(
    request: HttpRequest, actor: StaffActor, category_id: UUID
) -> HttpResponse:
    FleetQueries(views.clock()).car_type(actor, category_id)  # 404 first
    form = PhotoForm(request.POST, request.FILES)
    if form.is_valid():
        try:
            FleetService(views.clock()).set_category_photo(
                actor, category_id, form.cleaned_data["photo"]
            )
        except RejectedUpload:
            form.add_error(
                "photo",
                _(
                    "This file could not be used. Choose a JPEG, PNG or WebP "
                    "photo of up to 10 MB."
                ),
            )
        else:
            messages.success(request, _("Photo saved. The customer site shows it now."))
            return redirect("manage:car_type", category_id=category_id)
    return _car_type_page(request, actor, category_id, photo_form=form)


@require_POST
@staff_only
def remove_car_type_photo(
    request: HttpRequest, actor: StaffActor, category_id: UUID
) -> HttpResponse:
    FleetService(views.clock()).remove_category_photo(actor, category_id)
    messages.success(
        request, _("Photo removed. The customer site shows a placeholder instead.")
    )
    return redirect("manage:car_type", category_id=category_id)
