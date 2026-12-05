from django.apps import AppConfig


class ManageConfig(AppConfig):
    """The staff dashboard at ``/manage/``: views and templates only. It reads
    and writes through other contexts' services and owns no models."""

    name = "renten.rental.manage"
    label = "manage"
    verbose_name = "Staff dashboard"
