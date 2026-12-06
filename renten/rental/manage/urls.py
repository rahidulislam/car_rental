from django.urls import path

from renten.rental.manage import views

app_name = "manage"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("bookings/", views.bookings, name="bookings"),
    path("bookings/new/", views.new_booking, name="new_booking"),
    path(
        "bookings/new/<uuid:category_id>/",
        views.new_booking_car,
        name="new_booking_car",
    ),
    path("bookings/<uuid:booking_id>/", views.booking, name="booking"),
    path(
        "bookings/<uuid:booking_id>/payment-link/",
        views.payment_link,
        name="payment_link",
    ),
    path("login/", views.LoginView.as_view(), name="login"),
    path("logout/", views.LogoutView.as_view(), name="logout"),
]
