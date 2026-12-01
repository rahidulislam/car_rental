from django.apps import AppConfig


class OutboxConfig(AppConfig):
    name = "renten.shared.outbox"
    label = "outbox"
    verbose_name = "Outbox"
    default_auto_field = "django.db.models.BigAutoField"
