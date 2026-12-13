"""Customer site views: parse the request, call a service, render plain
data. Pages are public; booking for yourself needs customer sign-in, which
is still an open owner decision."""

from __future__ import annotations

from collections.abc import Callable
from functools import wraps
from uuid import UUID
from zoneinfo import ZoneInfo

from django.conf import settings
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.translation import gettext as _
from django.utils.translation import gettext_noop
from django.views.decorators.http import require_GET, require_http_methods

from renten.rental.bookings.links import (
    booking_id_from_token,
    booking_token,
    email_from_list_token,
)
from renten.rental.bookings.services import (
    NoVehicleAvailable,
    TooManyHolds,
    booking_notice,
    bookings_for_email,
)
from renten.rental.customers.domain import InvalidCustomerData
from renten.rental.customers.services import CustomerBlacklisted, CustomerService
from renten.rental.payments.domain import GatewayError, ReturnUrls
from renten.rental.payments.services import NoGatewayConfigured, PaymentService
from renten.rental.storefront.checkout import Guest, GuestCheckout
from renten.rental.storefront.company import company
from renten.rental.storefront.forms import GuestForm, MyBookingsForm, TripSearchForm
from renten.rental.storefront.limits import BOOKINGS_LINK, CHECKOUT, PAGES, limited
from renten.rental.storefront.search import PickupNotInFuture, TripSearch
from renten.shared.clock import Clock, SystemClock
from renten.shared.errors import DomainError, NotFound

# One company for now (Phase 1); per-tenant settings come with tenancy.
BUSINESS_TZ = ZoneInfo("Asia/Dhaka")


def clock() -> Clock:
    return SystemClock()


def payments() -> PaymentService:
    """The payment service for checkout; tests patch in a fake gateway."""
    return PaymentService(clock())


def return_urls(request: HttpRequest) -> Callable[[UUID], ReturnUrls]:
    """Where the gateway sends the guest back, on this site's host."""

    def build(payment_id: UUID) -> ReturnUrls:
        def url(via: str) -> str:
            path = reverse(
                "payments:return", kwargs={"payment_id": payment_id, "via": via}
            )
            return request.build_absolute_uri(path)

        return ReturnUrls(url("success"), url("fail"), url("cancel"))

    return build


def in_business_time[**P](
    view: Callable[P, HttpResponse],
) -> Callable[P, HttpResponse]:
    @wraps(view)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> HttpResponse:
        with timezone.override(BUSINESS_TZ):
            return view(*args, **kwargs)

    return wrapper


@require_GET
def root(request: HttpRequest) -> HttpResponse:
    """``/`` opens the home page in the company's language."""
    with translation.override(settings.RENTEN_SITE_LANGUAGE):
        return redirect(reverse("wagtail_serve", args=[""]))


@require_GET
@limited(PAGES, method="GET")
@in_business_time
def cars(request: HttpRequest) -> HttpResponse:
    """Search form, and the cars free for the trip once one is given."""
    trip = TripSearchForm(request.GET or None)
    results = None
    if trip.is_valid():
        try:
            results = TripSearch(clock()).results(trip.period, trip.service_kind)
        except PickupNotInFuture:
            trip.add_error("pickup", _("Pick a time later than now."))
    return render(
        request,
        "storefront/cars.html",
        {
            "trip": trip,
            "results": results,
            "online_booking": results is not None and payments().gateway_ready(),
            "company": company(),
        },
    )


@require_GET
@limited(PAGES, method="GET")
@in_business_time
def car(request: HttpRequest, slug: str) -> HttpResponse:
    """One car type: what it is, its rules, and the price for the trip once
    the visitor gives one (C2). Changing the service re-prices it."""
    search = TripSearch(clock())
    try:
        category = search.car(slug)
    except NotFound:
        raise Http404 from None
    trip = TripSearchForm(request.GET or None)
    offer = None
    if trip.is_valid():
        try:
            offer = search.offer(category, trip.period, trip.service_kind)
        except PickupNotInFuture:
            trip.add_error("pickup", _("Pick a time later than now."))
    return render(
        request,
        "storefront/car.html",
        {
            "category": category,
            "trip": trip,
            "offer": offer,
            "daily_rate": None if offer else search.daily_rate(category),
            "online_booking": payments().gateway_ready(),
            "company": company(),
        },
    )


CHECKOUT_ERRORS: dict[type[DomainError], str] = {
    NoVehicleAvailable: gettext_noop(
        "This car was just taken for these times. Try other dates or another car."
    ),
    TooManyHolds: gettext_noop(
        "You already have unpaid bookings waiting. Pay for one, or wait 15 minutes."
    ),
    CustomerBlacklisted: gettext_noop(
        "We cannot take this booking online. Please call us."
    ),
    NoGatewayConfigured: gettext_noop(
        "Online payment is not available. Please call us."
    ),
    GatewayError: gettext_noop(
        "The payment service did not answer. Please try again in a minute."
    ),
}


@require_http_methods(["GET", "POST"])
@limited(PAGES, method="GET")
@limited(CHECKOUT, method="POST")
@in_business_time
def book(request: HttpRequest, slug: str) -> HttpResponse:
    """Guest checkout (C3): the trip, who is booking, then the payment page.
    The trip stays in the query string; the guest's details are POSTed."""
    search = TripSearch(clock())
    try:
        category = search.car(slug)
    except NotFound:
        raise Http404 from None
    trip = TripSearchForm(request.GET)
    if not trip.is_valid():
        return redirect(_car_url(request, slug))
    try:
        offer = search.offer(category, trip.period, trip.service_kind)
    except PickupNotInFuture:
        return redirect(_car_url(request, slug))
    checkout = GuestCheckout(clock(), payments())
    guest = GuestForm(request.POST or None)
    problem = None
    if not checkout.online_payment_ready():
        problem = _(CHECKOUT_ERRORS[NoGatewayConfigured])
    elif request.method == "POST" and offer.bookable and guest.is_valid():
        try:
            return redirect(
                checkout.start(
                    Guest(
                        name=guest.cleaned_data["name"],
                        phone=guest.cleaned_data["phone"],
                        email=guest.cleaned_data["email"],
                        language=translation.get_language() or "bn",
                    ),
                    category,
                    trip.period,
                    trip.service_kind,
                    return_urls(request),
                )
            )
        except InvalidCustomerData:
            guest.add_error("phone", _("Enter a Bangladeshi mobile number."))
        except tuple(CHECKOUT_ERRORS) as error:
            problem = _(CHECKOUT_ERRORS[_error_kind(error)])
    return render(
        request,
        "storefront/book.html",
        {
            "category": category,
            "trip": trip,
            "offer": offer,
            "guest": guest,
            "problem": problem,
            "online_ready": checkout.online_payment_ready(),
            "company": company(),
        },
    )


def _error_kind(error: DomainError) -> type[DomainError]:
    return next(kind for kind in CHECKOUT_ERRORS if isinstance(error, kind))


def _car_url(request: HttpRequest, slug: str) -> str:
    url = reverse("storefront:car", args=[slug])
    query = request.GET.urlencode()
    return f"{url}?{query}" if query else url


@require_GET
@limited(PAGES, method="GET")
@in_business_time
def booking(request: HttpRequest, token: str) -> HttpResponse:
    """A customer's own booking, opened from the signed link in their
    confirmation email (no account needed)."""
    try:
        notice = booking_notice(booking_id_from_token(token))
    except NotFound:
        raise Http404 from None
    return render(
        request,
        "storefront/booking.html",
        {"notice": notice, "company": company()},
    )


@require_http_methods(["GET", "POST"])
@limited(PAGES, method="GET")
@limited(BOOKINGS_LINK, method="POST")
def my_bookings_start(request: HttpRequest) -> HttpResponse:
    """My bookings without an account: the visitor gives the email they
    booked with, and a link to their bookings goes to that address. The page
    says the same whether or not the email is known."""
    form = MyBookingsForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        CustomerService(clock()).request_bookings_link(form.cleaned_data["email"])
        return redirect(reverse("storefront:my_bookings_start") + "?sent=1")
    return render(
        request,
        "storefront/my_bookings_start.html",
        {"form": form, "sent": request.GET.get("sent") == "1", "company": company()},
    )


@require_GET
@limited(PAGES, method="GET")
@in_business_time
def my_bookings(request: HttpRequest, token: str) -> HttpResponse:
    """Every booking under the email the signed link was sent to."""
    try:
        email = email_from_list_token(token)
    except NotFound:
        return render(
            request,
            "storefront/my_bookings_start.html",
            {"form": MyBookingsForm(), "expired": True, "company": company()},
            status=410,
        )
    rows = [
        (notice, booking_token(notice.public_id))
        for notice in bookings_for_email(email)
    ]
    return render(
        request,
        "storefront/my_bookings.html",
        {"rows": rows, "company": company()},
    )
