"""``/manage/`` views: resolve the actor, call a service, render plain data."""

from __future__ import annotations

from functools import wraps
from typing import Any, Protocol
from uuid import UUID

from django.contrib.auth import views as auth_views
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_http_methods

from renten.rental.bookings.selectors import BookingQueries
from renten.rental.bookings.services import NoVehicleAvailable, PickupInThePast
from renten.rental.customers.domain import InvalidCustomerData
from renten.rental.customers.services import CustomerBlacklisted
from renten.rental.fleet.services import FleetService
from renten.rental.manage.counter import (
    CounterBookingService,
    CounterCustomer,
    PickupNotInFuture,
    extra_lines,
)
from renten.rental.manage.dashboard import BUSINESS_TZ, DashboardService
from renten.rental.manage.forms import BookingSearchForm, CounterBookingForm, TripForm
from renten.rental.manage.navigation import sections_for
from renten.rental.pricing.domain.terms import QuoteRequest
from renten.rental.staff.services import StaffActor, StaffService
from renten.shared.clock import Clock, SystemClock
from renten.shared.errors import DomainError, NotFound
from renten.shared.permissions import (
    BOOKINGS_CREATE,
    BOOKINGS_VIEW,
    PermissionDenied,
    authorize,
)

LOGIN_URL = "manage:login"  # a URL name; resolve_url() turns it into a path


class StaffView(Protocol):
    def __call__(
        self, request: HttpRequest, actor: StaffActor, /, *args: Any, **kwargs: Any
    ) -> HttpResponse: ...


def staff_only(view: StaffView) -> Any:
    """Sign-in for visitors; 403 for signed-in users who are not active staff
    members, or who lack the permission a service asks for."""

    @wraps(view)
    def wrapper(request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path(), LOGIN_URL)
        actor = StaffService(clock()).actor_for(request.user)
        if actor is None:
            raise DjangoPermissionDenied("not an active staff member")
        try:
            with timezone.override(BUSINESS_TZ):
                return view(request, actor, *args, **kwargs)
        except PermissionDenied as error:
            raise DjangoPermissionDenied(str(error)) from error
        except NotFound as error:
            raise Http404(str(error)) from error

    return wrapper


def clock() -> Clock:
    """The time source for views; tests patch this."""
    return SystemClock()


def page(
    request: HttpRequest,
    actor: StaffActor,
    template: str,
    active: str,
    context: dict[str, Any],
) -> HttpResponse:
    return render(
        request,
        template,
        {
            "actor": actor,
            "sections": sections_for(actor),
            "active_section": active,
            "business_tz": BUSINESS_TZ,
            **context,
        },
    )


@require_GET
@staff_only
def dashboard(request: HttpRequest, actor: StaffActor) -> HttpResponse:
    data = DashboardService(clock()).build(actor)
    return page(request, actor, "manage/dashboard.html", "dashboard", {"d": data})


class LoginView(auth_views.LoginView):
    template_name = "manage/login.html"
    redirect_authenticated_user = True
    next_page = "manage:dashboard"


class LogoutView(auth_views.LogoutView):
    next_page = "manage:login"


# --- counter booking (FR-06, T7) ---------------------------------------------


def _booking_error(error: DomainError) -> str:
    """Plain words for the desk; never the internal message."""
    if isinstance(error, PickupInThePast | PickupNotInFuture):
        return _("Pickup must be later than now.")
    if isinstance(error, NoVehicleAvailable):
        return _(
            "No car of this type is free for these times any more. "
            "Go back and choose another."
        )
    if isinstance(error, CustomerBlacklisted):
        return _(
            "This customer is blacklisted and cannot book. "
            "A manager can lift the blacklist."
        )
    if isinstance(error, InvalidCustomerData):
        return _("Check the mobile number. For a new customer, also enter their name.")
    return _(
        "This car type has no price for these times. Ask a manager to add a rate plan."
    )


@require_GET
@staff_only
def new_booking(request: HttpRequest, actor: StaffActor) -> HttpResponse:
    authorize(actor, BOOKINGS_CREATE)
    trip = TripForm(request.GET or None)
    options = None
    if trip.is_valid():
        try:
            options = CounterBookingService(clock()).options(
                actor, trip.period, trip.service_kind
            )
        except DomainError as error:
            trip.add_error("pickup", _booking_error(error))
    return page(
        request,
        actor,
        "manage/new_booking.html",
        "new_booking",
        {"trip": trip, "options": options, "query": request.GET.urlencode()},
    )


@require_http_methods(["GET", "POST"])
@staff_only
def new_booking_car(
    request: HttpRequest, actor: StaffActor, category_id: UUID
) -> HttpResponse:
    counter = CounterBookingService(clock())
    authorize(actor, BOOKINGS_CREATE)
    trip = TripForm(request.GET)
    if not trip.is_valid():
        return redirect(f"{reverse('manage:new_booking')}?{request.GET.urlencode()}")
    category = counter.category(category_id)
    form = CounterBookingForm(request.POST or None, extras=counter.extras())
    request_for = QuoteRequest(category_id, trip.period, trip.service_kind)
    if form.is_valid():
        request_for = QuoteRequest(
            category_id,
            trip.period,
            trip.service_kind,
            extra_lines(form.quantities()),
        )
        try:
            booking_id = counter.book(
                actor,
                request_for,
                CounterCustomer(
                    phone=form.cleaned_data["phone"], name=form.cleaned_data["name"]
                ),
            )
        except DomainError as error:
            form.add_error(None, _booking_error(error))
        else:
            return redirect("manage:booking", booking_id=booking_id)
    try:
        quote = counter.quote(actor, request_for)
    except DomainError as error:
        quote = None
        form.add_error(None, _booking_error(error))
    return page(
        request,
        actor,
        "manage/new_booking_car.html",
        "new_booking",
        {
            "trip": trip,
            "category": category,
            "form": form,
            "quote": quote,
            "query": request.GET.urlencode(),
        },
    )


# --- booking list (T7) --------------------------------------------------------


def _page_number(raw: str | None) -> int:
    try:
        return max(1, int(raw or 1))
    except ValueError:
        return 1


@require_GET
@staff_only
def bookings(request: HttpRequest, actor: StaffActor) -> HttpResponse:
    authorize(actor, BOOKINGS_VIEW)  # also when the filters do not parse
    fleet = FleetService(clock())
    form = BookingSearchForm(
        request.GET, categories=fleet.categories(), locations=fleet.locations()
    )
    criteria = form.criteria if form.is_valid() else None
    found = (
        None
        if criteria is None
        else BookingQueries(clock()).search(
            actor, criteria, _page_number(request.GET.get("page"))
        )
    )
    filters = request.GET.copy()
    filters.pop("page", None)
    return page(
        request,
        actor,
        "manage/bookings.html",
        "bookings",
        {
            "form": form,
            "found": found,
            "filtered": criteria is not None and not criteria.is_empty,
            "filters": filters.urlencode(),
            "can_create": actor.can(BOOKINGS_CREATE),
        },
    )


@require_GET
@staff_only
def booking(request: HttpRequest, actor: StaffActor, booking_id: UUID) -> HttpResponse:
    detail = BookingQueries(clock()).detail(actor, booking_id)
    return page(request, actor, "manage/booking.html", "bookings", {"b": detail})
