"""Home page sections an editor can add, reorder and reword (FR-13). Each
block has a fixed design (option A); editors set its words, not its look.
Blocks that show live data read it through other contexts' services."""

from __future__ import annotations

from typing import Any

from django.utils.translation import gettext_lazy as _
from wagtail import blocks
from wagtail.images.blocks import ImageChooserBlock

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


SCENES = [
    ("city", _("Sedan on a city avenue")),
    ("hills", _("Minivan in the tea hills")),
    ("airport", _("SUV at the airport")),
    ("wedding", _("Decorated wedding car")),
]

LINKS = [
    ("fleet", _("Our cars")),
    ("services", _("Services")),
    ("faq", _("Questions")),
]


class SlideBlock(blocks.StructBlock):
    image = ImageChooserBlock(
        label=_("Photo"),
        required=False,
        help_text=_("Wide photo, at least 1600 × 900. Leave empty to use the scene."),
    )
    scene = blocks.ChoiceBlock(
        choices=SCENES, label=_("Starting photo (used when no photo is chosen)")
    )
    eyebrow = blocks.CharBlock(
        label=_("Line above the heading"), required=False, max_length=80
    )
    heading = blocks.CharBlock(label=_("Heading"), max_length=120)
    text = blocks.TextBlock(label=_("Text"), required=False, max_length=240)
    button = blocks.CharBlock(
        label=_("Button text (opens the trip search)"), max_length=40
    )
    link = blocks.ChoiceBlock(
        choices=LINKS, label=_("Second link goes to"), required=False
    )
    link_text = blocks.CharBlock(
        label=_("Second link text"), required=False, max_length=40
    )


class HeroSlidesBlock(blocks.StructBlock):
    slides = blocks.ListBlock(SlideBlock(), min_num=1, max_num=6, label=_("Slides"))
    search_heading = blocks.CharBlock(
        label=_("Heading over the trip search"), max_length=80
    )

    class Meta:
        label = _("Slideshow with trip search")
        icon = "image"
        template = "cms/blocks/hero_slides.html"

    def get_context(
        self, value: Any, parent_context: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        context = super().get_context(value, parent_context)
        fleet = FleetService(SystemClock())
        context["trip"] = TripSearchForm()
        context["car_types"] = len(fleet.categories())
        context["pickup_points"] = len(fleet.locations())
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
        categories = FleetService(clock).categories()
        context["cars"] = [
            {"category": category, "daily": rates.get(category.public_id)}
            for category in categories
        ]
        context["kinds"] = list(dict.fromkeys(c.kind for c in categories))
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


ICONS = [
    ("driver", _("Driver")),
    ("car", _("Car")),
    ("plane", _("Plane")),
    ("heart", _("Wedding")),
    ("briefcase", _("Business")),
    ("calendar", _("Calendar")),
    ("road", _("Road trip")),
    ("shield", _("Safety")),
    ("tag", _("Price")),
    ("clock", _("Time")),
    ("phone", _("Support")),
    ("check", _("Check")),
]


class CardBlock(blocks.StructBlock):
    icon = blocks.ChoiceBlock(choices=ICONS, label=_("Icon"))
    title = blocks.CharBlock(label=_("Title"), max_length=80)
    text = blocks.TextBlock(label=_("Text"), max_length=240)


class ServiceCardBlock(CardBlock):
    image = ImageChooserBlock(
        label=_("Photo"),
        required=False,
        help_text=_("Leave empty to use the starting photo for the icon."),
    )


class ServicesBlock(blocks.StructBlock):
    heading = blocks.CharBlock(label=_("Heading"), max_length=120)
    text = blocks.TextBlock(label=_("Text"), required=False, max_length=300)
    services = blocks.ListBlock(
        ServiceCardBlock(), min_num=2, max_num=8, label=_("Services")
    )

    class Meta:
        label = _("Services")
        icon = "pick"
        template = "cms/blocks/services.html"


class FeaturesBlock(blocks.StructBlock):
    heading = blocks.CharBlock(label=_("Heading"), max_length=120)
    text = blocks.TextBlock(label=_("Text"), required=False, max_length=300)
    features = blocks.ListBlock(CardBlock(), min_num=2, max_num=8, label=_("Reasons"))

    class Meta:
        label = _("Why book with us")
        icon = "pick"
        template = "cms/blocks/features.html"


class LocationsBlock(blocks.StructBlock):
    heading = blocks.CharBlock(label=_("Heading"), max_length=120)
    text = blocks.TextBlock(label=_("Text"), required=False, max_length=300)

    class Meta:
        label = _("Pickup points (from the fleet)")
        icon = "site"
        template = "cms/blocks/locations.html"

    def get_context(
        self, value: Any, parent_context: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        context = super().get_context(value, parent_context)
        context["locations"] = FleetService(SystemClock()).locations()
        return context


class QuestionBlock(blocks.StructBlock):
    question = blocks.CharBlock(label=_("Question"), max_length=160)
    answer = blocks.TextBlock(label=_("Answer"), max_length=600)


class FaqBlock(blocks.StructBlock):
    heading = blocks.CharBlock(label=_("Heading"), max_length=120)
    questions = blocks.ListBlock(
        QuestionBlock(), min_num=1, max_num=12, label=_("Questions")
    )

    class Meta:
        label = _("Questions and answers")
        icon = "help"
        template = "cms/blocks/faq.html"


class CtaBlock(blocks.StructBlock):
    heading = blocks.CharBlock(label=_("Heading"), max_length=120)
    text = blocks.TextBlock(label=_("Text"), required=False, max_length=240)
    button = blocks.CharBlock(label=_("Button text"), max_length=40)

    class Meta:
        label = _("Closing call to action (opens the search)")
        icon = "arrow-right"
        template = "cms/blocks/cta.html"


HOME_BLOCKS = [
    ("hero_slides", HeroSlidesBlock()),
    ("hero_search", HeroSearchBlock()),
    ("fleet", FleetBlock()),
    ("steps", StepsBlock()),
    ("payments", PaymentsBlock()),
    ("call", CallBlock()),
    ("services", ServicesBlock()),
    ("features", FeaturesBlock()),
    ("locations", LocationsBlock()),
    ("faq", FaqBlock()),
    ("cta", CtaBlock()),
]


class HeadingBlock(blocks.CharBlock):
    class Meta:
        label = _("Section heading")
        icon = "title"
        template = "cms/blocks/heading.html"


class TextBlock(blocks.RichTextBlock):
    def __init__(self, **kwargs: Any) -> None:
        super().__init__(
            features=["h3", "bold", "italic", "link", "ol", "ul"], **kwargs
        )

    class Meta:
        label = _("Text")
        icon = "doc-full"
        template = "cms/blocks/text.html"


class ContactBlock(blocks.StructBlock):
    heading = blocks.CharBlock(label=_("Heading"), max_length=120)
    text = blocks.TextBlock(label=_("Text"), required=False, max_length=300)

    class Meta:
        label = _("Contact details (company phone, address, pickup points)")
        icon = "mail"
        template = "cms/blocks/contact.html"

    def get_context(
        self, value: Any, parent_context: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        context = super().get_context(value, parent_context)
        context["company"] = company()
        context["locations"] = FleetService(SystemClock()).locations()
        return context


CONTENT_BLOCKS = [
    ("heading", HeadingBlock()),
    ("text", TextBlock()),
    ("faq", FaqBlock()),
    ("contact", ContactBlock()),
    ("cta", CtaBlock()),
]
