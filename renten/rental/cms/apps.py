from django.apps import AppConfig


class CmsConfig(AppConfig):
    """Editor-managed content of the customer site (FR-13), on Wagtail: the
    home page now; blog, FAQ and location pages later. Editors work in
    ``/cms/``. Booking pages stay plain views in ``storefront``."""

    name = "renten.rental.cms"
    label = "cms"
    verbose_name = "Website content"
