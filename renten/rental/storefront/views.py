"""Customer site views: parse the request, call a service, render plain
data. Pages are public; booking for yourself needs customer sign-in, which
is still an open owner decision."""

from __future__ import annotations

from collections.abc import Callable
from functools import wraps
from zoneinfo import ZoneInfo

from django.conf import settings
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET

from renten.rental.storefront.company import company
from renten.rental.storefront.forms import TripSearchForm
from renten.rental.storefront.search import PickupNotInFuture, TripSearch
from renten.shared.clock import Clock, SystemClock
from renten.shared.errors import NotFound

# One company for now (Phase 1); per-tenant settings come with tenancy.
BUSINESS_TZ = ZoneInfo("Asia/Dhaka")


def clock() -> Clock:
    return SystemClock()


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
        {"trip": trip, "results": results, "company": company()},
    )


@require_GET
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
            "company": company(),
        },
    )
