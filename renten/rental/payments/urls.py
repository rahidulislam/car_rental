from django.urls import path

from renten.rental.payments import views

app_name = "payments"

urlpatterns = [
    path("<uuid:payment_id>/", views.result, name="result"),
    path(
        "<uuid:payment_id>/return/<slug:via>/",
        views.back_from_gateway,
        name="return",
    ),
]
