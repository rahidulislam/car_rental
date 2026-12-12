from django.urls import path

from renten.rental.storefront import views

app_name = "storefront"

urlpatterns = [
    path("cars/", views.cars, name="cars"),
    path("cars/<slug:slug>/", views.car, name="car"),
    path("cars/<slug:slug>/book/", views.book, name="book"),
    path("booking/<str:token>/", views.booking, name="booking"),
]
