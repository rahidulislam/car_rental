"""Menu links to the editors' information pages, for every customer-site
template (header and footer in ``storefront/base.html``)."""

from __future__ import annotations

from django.http import HttpRequest
from django.utils import translation
from wagtail.models import Locale

from renten.rental.cms.models import ContentPage, FooterGroup


def site_menus(request: HttpRequest) -> dict[str, list[tuple[str, str]]]:
    if request.path.startswith(("/cms/", "/manage/")):
        return {}
    language = translation.get_language() or "bn"
    locale = Locale.objects.filter(language_code=language).first()
    if locale is None:
        return {}
    pages = ContentPage.objects.live().filter(locale=locale).order_by("path")
    menus: dict[str, list[tuple[str, str]]] = {
        "menu_pages": [],
        "footer_company": [],
        "footer_policies": [],
    }
    for page in pages:
        link = (page.get_url(request) or "", page.title)
        if page.show_in_menus:
            menus["menu_pages"].append(link)
        if page.footer_group == FooterGroup.COMPANY:
            menus["footer_company"].append(link)
        elif page.footer_group == FooterGroup.POLICIES:
            menus["footer_policies"].append(link)
    return menus
