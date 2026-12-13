"""Rate limits on the customer site, per visitor IP (``renten.shared.ratelimit``).

Browsing is generous; the two forms that cost something are tight:
checkout holds a car for 15 minutes, and My bookings sends an email.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import wraps
from typing import Concatenate

from django.http import HttpRequest, HttpResponse
from django.shortcuts import render

from renten.rental.storefront.company import company
from renten.shared.clock import Clock, SystemClock
from renten.shared.ratelimit import Limit, check, client_ip

PAGES = Limit("pages", count=300, seconds=60)
CHECKOUT = Limit("checkout", count=30, seconds=60 * 60)
BOOKINGS_LINK = Limit("bookings-link", count=10, seconds=15 * 60)


def clock() -> Clock:
    """Tests patch this to move time across windows."""
    return SystemClock()


def over_limit(request: HttpRequest, limit: Limit) -> HttpResponse | None:
    """Count this request against ``limit``. Over it: a 429 page that says
    when to try again; otherwise ``None``. Wagtail pages use it through a
    ``before_serve_page`` hook (``cms/wagtail_hooks.py``)."""
    verdict = check(limit, client_ip(request), clock())
    if verdict.allowed:
        return None
    response = render(
        request,
        "storefront/too_many.html",
        {"minutes": max(1, -(-verdict.retry_after // 60)), "company": company()},
        status=429,
    )
    response["Retry-After"] = str(verdict.retry_after)
    return response


def limited[**P](limit: Limit, *, method: str) -> Callable[
    [Callable[Concatenate[HttpRequest, P], HttpResponse]],
    Callable[Concatenate[HttpRequest, P], HttpResponse],
]:
    """Count ``method`` requests to the view against ``limit``; over it,
    answer 429 with a page that says when to try again."""

    def decorate(
        view: Callable[Concatenate[HttpRequest, P], HttpResponse],
    ) -> Callable[Concatenate[HttpRequest, P], HttpResponse]:
        @wraps(view)
        def wrapper(
            request: HttpRequest, /, *args: P.args, **kwargs: P.kwargs
        ) -> HttpResponse:
            if request.method == method:
                refused = over_limit(request, limit)
                if refused is not None:
                    return refused
            return view(request, *args, **kwargs)

        return wrapper

    return decorate
