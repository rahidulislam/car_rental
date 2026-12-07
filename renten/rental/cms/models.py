from __future__ import annotations

from typing import Any

from django.http import HttpRequest
from wagtail.admin.panels import FieldPanel
from wagtail.fields import StreamField
from wagtail.models import Page

from renten.rental.cms.blocks import HOME_BLOCKS
from renten.rental.storefront.company import company


class HomePage(Page):
    """The site's home page, one per language. Its sections are blocks."""

    body = StreamField(HOME_BLOCKS, blank=True)

    content_panels = [*Page.content_panels, FieldPanel("body")]
    parent_page_types = ["wagtailcore.Page"]
    template = "cms/home_page.html"

    def get_context(
        self, request: HttpRequest, *args: Any, **kwargs: Any
    ) -> dict[str, Any]:
        context: dict[str, Any] = super().get_context(request, *args, **kwargs)
        context["company"] = company()
        return context
