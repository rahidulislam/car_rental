from django.apps import AppConfig


class BookingsConfig(AppConfig):
    name = "renten.rental.bookings"
    label = "bookings"
    verbose_name = "Bookings"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        # Fleet asks bookings before blocking or retiring a vehicle.
        from renten.rental.bookings.services import FleetBookingCheck
        from renten.rental.fleet.services import register_booking_check

        register_booking_check(FleetBookingCheck())
