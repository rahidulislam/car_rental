"""Create the site's home page in every site language (idempotent)."""

from __future__ import annotations

from django.conf import settings
from django.db import transaction
from wagtail.models import Locale, Page, Site

from renten.rental.cms.content import HOME_CONTENT
from renten.rental.cms.models import ContentPage, HomePage
from renten.rental.cms.pages_content import PAGES


@transaction.atomic
def set_up_site(hostname: str = "localhost", *, refresh: bool = False) -> HomePage:
    """Make a ``HomePage`` per language in ``settings.LANGUAGES``, the site
    language's one as the default Site's root. Existing pages are kept, unless
    ``refresh`` puts the starting sections back (editors' changes are lost)."""
    root = Page.get_first_root_node()
    main_language = settings.RENTEN_SITE_LANGUAGE
    languages = [main_language] + [
        code for code, _name in settings.LANGUAGES if code != main_language
    ]
    main: HomePage | None = HomePage.objects.filter(
        locale__language_code=main_language
    ).first()
    for code in languages:
        locale, _ = Locale.objects.get_or_create(language_code=code)
        content = HOME_CONTENT[code]
        existing = HomePage.objects.filter(locale=locale).first()
        if existing is not None:
            if refresh:
                existing.body = content["body"]
                existing.save_revision().publish()
            continue
        page = HomePage(
            title=content["title"],
            slug=f"home-{code}",
            locale=locale,
            body=content["body"],
        )
        if main is not None:
            page.translation_key = main.translation_key
        root.add_child(instance=page)
        page.save_revision().publish()
        if code == main_language:
            main = page
    assert main is not None
    _set_up_pages(languages, refresh)
    site = Site.objects.filter(is_default_site=True).first()
    if site is None:
        site = Site(hostname=hostname, port=80, is_default_site=True)
    site.root_page = main
    site.site_name = settings.RENTEN_COMPANY_NAME
    site.save()
    # Wagtail's placeholder "Welcome" page is not ours; drop it once unused.
    Page.objects.filter(
        depth=2, content_type__app_label="wagtailcore", content_type__model="page"
    ).delete()
    return main


def _set_up_pages(languages: list[str], refresh: bool) -> None:
    """The starting information pages under each language's home page, with
    the same slug in every language so the language switch finds them."""
    keys: dict[str, object] = {}
    for code in languages:
        home = HomePage.objects.get(locale__language_code=code)
        for spec in PAGES[code]:
            page = ContentPage.objects.child_of(home).filter(slug=spec["slug"]).first()
            if page is not None:
                keys.setdefault(spec["slug"], page.translation_key)
                if refresh:
                    page.intro = spec["intro"]
                    page.body = spec["body"]
                    page.save_revision().publish()
                continue
            page = ContentPage(
                title=spec["title"],
                slug=spec["slug"],
                locale=home.locale,
                intro=spec["intro"],
                body=spec["body"],
                show_in_menus=spec["menu"],
                footer_group=spec["footer"],
            )
            if spec["slug"] in keys:
                page.translation_key = keys[spec["slug"]]
            home.add_child(instance=page)
            page.save_revision().publish()
            keys.setdefault(spec["slug"], page.translation_key)
