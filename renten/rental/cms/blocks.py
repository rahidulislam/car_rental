"""Home page sections an editor can add, reorder and reword (FR-13). Each
block has a fixed design (option A); editors set its words, not its look.
Blocks that show live data read it through other contexts' services."""

from __future__ import annotations

from typing import Any

from django.utils.translation import gettext_lazy as _
from wagtail import blocks

from renten.rental.fleet.services import FleetService
from renten.rental.pricing.services import PricingService
from renten.rental.storefront.company import company
from renten.rental.storefront.forms import TripSearchForm
from renten.shared.clock import SystemClock


class HeroSearchBlock(blocks.StructBlock):
    eyebrow = blocks.CharBlock(
        label=_("Line above the heading"), required=False, max_length=80
    )
    heading = blocks.CharBlock(label=_("Heading"), max_length=120)
    text = blocks.TextBlock(label=_("Text"), required=False, max_length=300)

    class Meta:
        label = _("Heading with trip search")
        icon = "search"
        template = "cms/blocks/hero_search.html"

    def get_context(
        self, value: Any, parent_context: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        context = super().get_context(value, parent_context)
        context["trip"] = TripSearchForm()
        return context


class FleetBlock(blocks.StructBlock):
    heading = blocks.CharBlock(label=_("Heading"), max_length=120)
    text = blocks.TextBlock(label=_("Text"), required=False, max_length=300)

    class Meta:
        label = _("Our cars (from the fleet)")
        icon = "list-ul"
        template = "cms/blocks/fleet.html"

    def get_context(
        self, value: Any, parent_context: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        context = super().get_context(value, parent_context)
        clock = SystemClock()
        rates = PricingService(clock).daily_rates(clock.now())
        context["cars"] = [
            {"category": category, "daily": rates.get(category.public_id)}
            for category in FleetService(clock).categories()
        ]
        return context


class StepBlock(blocks.StructBlock):
    title = blocks.CharBlock(label=_("Title"), max_length=80)
    text = blocks.TextBlock(label=_("Text"), max_length=200)


class StepsBlock(blocks.StructBlock):
    heading = blocks.CharBlock(label=_("Heading"), max_length=120)
    steps = blocks.ListBlock(StepBlock(), min_num=2, max_num=4, label=_("Steps"))

    class Meta:
        label = _("How booking works")
        icon = "list-ol"
        template = "cms/blocks/steps.html"


class PaymentsBlock(blocks.StructBlock):
    heading = blocks.CharBlock(label=_("Heading"), max_length=80)
    methods = blocks.ListBlock(
        blocks.CharBlock(max_length=40), max_num=8, label=_("Payment methods")
    )

    class Meta:
        label = _("Payment methods")
        icon = "tick-inverse"
        template = "cms/blocks/payments.html"


class CallBlock(blocks.StructBlock):
    heading = blocks.CharBlock(label=_("Heading"), max_length=120)
    text = blocks.TextBlock(label=_("Text"), required=False, max_length=200)

    class Meta:
        label = _("Call us (shows the company phone)")
        icon = "mail"
        template = "cms/blocks/call.html"

    def get_context(
        self, value: Any, parent_context: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        context = super().get_context(value, parent_context)
        context["company"] = company()
        return context


HOME_BLOCKS = [
    ("hero_search", HeroSearchBlock()),
    ("fleet", FleetBlock()),
    ("steps", StepsBlock()),
    ("payments", PaymentsBlock()),
    ("call", CallBlock()),
]
