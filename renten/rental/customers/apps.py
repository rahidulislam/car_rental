from django.apps import AppConfig


class CustomersConfig(AppConfig):
    name = "renten.rental.customers"
    label = "customers"
    verbose_name = "Customers"
    default_auto_field = "django.db.models.BigAutoField"
