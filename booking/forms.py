from django.forms import ModelForm

from booking.models import BookingCar


class BookingCarForm(ModelForm):

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["pickup_location"].widget.attrs.update(
            {"class": "form-control has-icon", "placeholder": "Pickup Location"}
        )
        self.fields["drop_off_location"].widget.attrs.update(
            {"class": "form-control has-icon", "placeholder": "Drop Off Location"}
        )
        self.fields["pickup_date"].widget.attrs.update(
            {
                "class": "form-control has-icon datepicker-here",
                "placeholder": "Pickup Date",
            }
        )
        self.fields["pickup_time"].widget.attrs.update(
            {"class": "form-control has-icon timepicker", "placeholder": "Pickup Time"}
        )
        self.fields["drop_off_date"].widget.attrs.update(
            {
                "class": "form-control has-icon datepicker-here",
                "placeholder": "Drop Off Date",
            }
        )
        self.fields["drop_off_time"].widget.attrs.update(
            {
                "class": "form-control has-icon timepicker",
                "placeholder": "Drop Off Time",
            }
        )

    class Meta:
        model = BookingCar
        exclude = ["ordered", "delevered"]
