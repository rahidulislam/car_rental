from django.urls import path

from renten.rental.manage import car_type_views, car_views, views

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
    path("cars/", car_views.cars, name="cars"),
    path("cars/new/", car_views.new_car, name="new_car"),
    path("cars/types/", car_type_views.car_types, name="car_types"),
    path("cars/types/new/", car_type_views.new_car_type, name="new_car_type"),
    path("cars/types/<uuid:category_id>/", car_type_views.car_type, name="car_type"),
    path(
        "cars/types/<uuid:category_id>/photo/",
        car_type_views.car_type_photo,
        name="car_type_photo",
    ),
    path(
        "cars/types/<uuid:category_id>/photo/remove/",
        car_type_views.remove_car_type_photo,
        name="remove_car_type_photo",
    ),
    path("cars/<uuid:vehicle_id>/", car_views.car, name="car"),
    path("cars/<uuid:vehicle_id>/edit/", car_views.edit_car, name="edit_car"),
    path("cars/<uuid:vehicle_id>/status/", car_views.car_status, name="car_status"),
    path(
        "cars/<uuid:vehicle_id>/odometer/",
        car_views.car_odometer,
        name="car_odometer",
    ),
    path("cars/<uuid:vehicle_id>/blocks/", car_views.car_block, name="car_block"),
    path(
        "cars/<uuid:vehicle_id>/blocks/<uuid:block_id>/cancel/",
        car_views.cancel_car_block,
        name="cancel_car_block",
    ),
    path("login/", views.LoginView.as_view(), name="login"),
    path("logout/", views.LogoutView.as_view(), name="logout"),
]
