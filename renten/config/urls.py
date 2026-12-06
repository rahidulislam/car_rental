"""Root URL configuration."""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import URLPattern, URLResolver, include, path

urlpatterns: list[URLPattern | URLResolver] = [
    path("admin/", admin.site.urls),
    path("manage/", include("renten.rental.manage.urls")),
    path("payments/", include("renten.rental.payments.urls")),
    path("", include("home.urls")),
    path("accounts/", include("accounts.urls")),
    path("reservation/", include("booking.urls")),
    path("car/", include("car.urls")),
]

urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
