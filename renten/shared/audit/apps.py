from django.apps import AppConfig


class AuditConfig(AppConfig):
    name = "renten.shared.audit"
    label = "audit"
    verbose_name = "Audit log"
    default_auto_field = "django.db.models.BigAutoField"
