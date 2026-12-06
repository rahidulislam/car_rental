from django.apps import AppConfig


class StorefrontConfig(AppConfig):
    """The customer booking site at ``/<lang>/``: views and templates only. It
    reads fleet, pricing and bookings through their services and owns no
    models (ADR-014)."""

    name = "renten.rental.storefront"
    label = "storefront"
    verbose_name = "Customer booking site"
