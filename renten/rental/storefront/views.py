"""Customer site views: parse the request, call a service, render plain
data. Pages are public; booking for yourself needs customer sign-in, which
is still an open owner decision."""

from __future__ import annotations

from collections.abc import Callable
from functools import wraps
from zoneinfo import ZoneInfo

from django.conf import settings
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET

from renten.rental.storefront.company import company
from renten.rental.storefront.forms import TripSearchForm
from renten.rental.storefront.search import PickupNotInFuture, TripSearch
from renten.shared.clock import Clock, SystemClock

# One company for now (Phase 1); per-tenant settings come with tenancy.
BUSINESS_TZ = ZoneInfo("Asia/Dhaka")

type View = Callable[[HttpRequest], HttpResponse]


def clock() -> Clock:
    return SystemClock()


def in_business_time(view: View) -> View:
    @wraps(view)
    def wrapper(request: HttpRequest) -> HttpResponse:
        with timezone.override(BUSINESS_TZ):
            return view(request)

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
