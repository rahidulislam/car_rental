from django.apps import AppConfig


class StaffConfig(AppConfig):
    """Who works for the company and in which role (the design's "accounts"
    context; the label ``accounts`` is taken by the legacy app)."""

    name = "renten.rental.staff"
    label = "staff"
    verbose_name = "Staff"
    default_auto_field = "django.db.models.BigAutoField"
