"""Template helpers for the customer site."""

from __future__ import annotations

from django import template
from django.http import HttpRequest
from django.urls import translate_url
from django.utils.functional import Promise
from django.utils.translation import gettext_lazy as _

from renten.rental.fleet.domain import Fuel, Transmission, VehicleKind
from renten.shared.formatting import format_taka
from renten.shared.money import Money

register = template.Library()

LABELS: dict[str, Promise] = {
    VehicleKind.SEDAN: _("Sedan"),
    VehicleKind.SUV: _("SUV"),
    VehicleKind.MICROBUS: _("Microbus"),
    VehicleKind.PREMIUM: _("Premium"),
    Transmission.MANUAL: _("Manual"),
    Transmission.AUTOMATIC: _("Automatic"),
    Fuel.PETROL: _("Petrol"),
    Fuel.OCTANE: _("Octane"),
    Fuel.DIESEL: _("Diesel"),
    Fuel.CNG: _("CNG"),
    Fuel.HYBRID: _("Hybrid"),
    Fuel.ELECTRIC: _("Electric"),
}


@register.filter
def taka(amount: Money | None) -> str:
    return "" if amount is None else format_taka(amount)


@register.filter
def label(value: str) -> str:
    """A fleet enum value in the visitor's language."""
    return str(LABELS.get(value, value))


@register.simple_tag(takes_context=True)
def in_language(context: template.Context, language: str) -> str:
    """This page's URL in ``language``, query string kept."""
    request: HttpRequest = context["request"]
    url = translate_url(request.path, language)
    query = request.GET.urlencode()
    return f"{url}?{query}" if query else url
