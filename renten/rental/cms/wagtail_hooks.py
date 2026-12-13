"""Wagtail hooks: editor pages count against the same per-IP page limit as
the booking pages (storefront.limits.PAGES)."""

from __future__ import annotations

from typing import Any

from django.http import HttpRequest, HttpResponse
from wagtail import hooks
from wagtail.models import Page

from renten.rental.storefront.limits import PAGES, over_limit


def limit_page_views(
    page: Page, request: HttpRequest, serve_args: Any, serve_kwargs: Any
) -> HttpResponse | None:
    if request.method != "GET":
        return None
    return over_limit(request, PAGES)


hooks.register("before_serve_page", limit_page_views)
