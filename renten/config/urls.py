"""Root URL configuration."""

from django.conf import settings
from django.conf.urls.i18n import i18n_patterns
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import URLPattern, URLResolver, include, path
from wagtail import urls as wagtail_urls
from wagtail.admin import urls as wagtailadmin_urls
from wagtail.documents import urls as wagtaildocs_urls

from renten.rental.storefront import views as storefront_views

urlpatterns: list[URLPattern | URLResolver] = [
    path("admin/", admin.site.urls),
    path("manage/", include("renten.rental.manage.urls")),
    path("payments/", include("renten.rental.payments.urls")),
    path("cms/", include(wagtailadmin_urls)),
    path("documents/", include(wagtaildocs_urls)),
    path("", storefront_views.root, name="root"),
]

# The customer site, in each language: /bn/, /en/cars/. Booking pages are
# storefront views; every other path is a Wagtail page (home, later blog).
urlpatterns += i18n_patterns(
    path("", include("renten.rental.storefront.urls")),
    path("", include(wagtail_urls)),
)

urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
