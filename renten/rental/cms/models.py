from __future__ import annotations

from typing import Any

from django.db import models
from django.http import HttpRequest
from django.utils.translation import gettext_lazy as _
from wagtail.admin.panels import FieldPanel
from wagtail.fields import StreamField
from wagtail.models import Page

from renten.rental.cms.blocks import CONTENT_BLOCKS, HOME_BLOCKS
from renten.rental.storefront.company import company


class HomePage(Page):
    """The site's home page, one per language. Its sections are blocks."""

    body = StreamField(HOME_BLOCKS, blank=True)

    content_panels = [*Page.content_panels, FieldPanel("body")]
    parent_page_types = ["wagtailcore.Page"]
    subpage_types = ["cms.ContentPage"]
    template = "cms/home_page.html"

    def get_context(
        self, request: HttpRequest, *args: Any, **kwargs: Any
    ) -> dict[str, Any]:
        context: dict[str, Any] = super().get_context(request, *args, **kwargs)
        context["company"] = company()
        return context


class FooterGroup(models.TextChoices):
    COMPANY = "company", _("Company")
    POLICIES = "policies", _("Policies")
    NONE = "", _("Not in the footer")


class ContentPage(Page):
    """An information page under the home page: about, contact, FAQ, the
    policies. "Show in menus" puts it in the header; the footer group puts
    it in a footer column."""

    intro = models.TextField(_("Intro"), blank=True, max_length=400)
    body = StreamField(CONTENT_BLOCKS, blank=True)
    footer_group = models.CharField(
        _("Footer column"),
        max_length=20,
        choices=FooterGroup.choices,
        default=FooterGroup.NONE,
        blank=True,
    )

    content_panels = [*Page.content_panels, FieldPanel("intro"), FieldPanel("body")]
    promote_panels = [*Page.promote_panels, FieldPanel("footer_group")]
    parent_page_types = ["cms.HomePage"]
    subpage_types: list[str] = []
    template = "cms/content_page.html"

    def get_context(
        self, request: HttpRequest, *args: Any, **kwargs: Any
    ) -> dict[str, Any]:
        context: dict[str, Any] = super().get_context(request, *args, **kwargs)
        context["company"] = company()
        return context
