"""Project-wide middleware."""

from __future__ import annotations

from django.http import HttpRequest, HttpResponseBase
from django.middleware.locale import LocaleMiddleware
from django.utils.cache import patch_vary_headers
from django.utils.translation import get_language


class SiteLocaleMiddleware(LocaleMiddleware):
    """Django's ``LocaleMiddleware`` without its redirect of unprefixed 404s
    to ``/<lang>/...``: the Wagtail catch-all under ``i18n_patterns`` makes
    every prefixed path look valid, so a missing ``/payments/x/`` would
    redirect instead of 404. ``/`` itself redirects in the storefront."""

    def process_response(
        self, request: HttpRequest, response: HttpResponseBase
    ) -> HttpResponseBase:
        patch_vary_headers(response, ("Accept-Language",))
        response.headers.setdefault("Content-Language", get_language())
        return response
