"""Root URL configuration."""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import URLPattern, URLResolver, include, path
from django.views.generic import RedirectView

urlpatterns: list[URLPattern | URLResolver] = [
    path("admin/", admin.site.urls),
    path("manage/", include("renten.rental.manage.urls")),
    path("payments/", include("renten.rental.payments.urls")),
    # Until the public storefront lands, the site root opens the staff dashboard.
    path("", RedirectView.as_view(pattern_name="manage:dashboard"), name="root"),
]

urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
