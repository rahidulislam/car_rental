from django.apps import AppConfig


class FleetConfig(AppConfig):
    name = "renten.rental.fleet"
    label = "fleet"
    verbose_name = "Fleet"
    default_auto_field = "django.db.models.BigAutoField"
