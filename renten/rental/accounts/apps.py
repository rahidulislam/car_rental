from django.apps import AppConfig


class AccountsConfig(AppConfig):
    """Who can sign in (the phone-based ``User``) and who works for the
    company in which role (``Membership``): the design's "accounts" context
    (ADR-014)."""

    name = "renten.rental.accounts"
    label = "accounts"
    verbose_name = "Accounts"
    default_auto_field = "django.db.models.BigAutoField"
