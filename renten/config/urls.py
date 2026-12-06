"""Root URL configuration."""

from django.conf import settings
from django.conf.urls.i18n import i18n_patterns
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import URLPattern, URLResolver, include, path

from renten.rental.storefront import views as storefront_views

urlpatterns: list[URLPattern | URLResolver] = [
    path("admin/", admin.site.urls),
    path("manage/", include("renten.rental.manage.urls")),
    path("payments/", include("renten.rental.payments.urls")),
    path("", storefront_views.root, name="root"),
]

# The customer site, in each language: /bn/cars/, /en/cars/.
urlpatterns += i18n_patterns(path("", include("renten.rental.storefront.urls")))

urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
