from django.apps import AppConfig


class NotificationsConfig(AppConfig):
    name = "renten.rental.notifications"
    label = "notifications"
    verbose_name = "Notifications"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from renten.rental.notifications import handlers  # noqa: F401  (subscribes)
