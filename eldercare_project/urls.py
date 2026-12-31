"""Root URL configuration for Mediguardian."""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from accounts import views as account_views

admin.site.site_header = "Mediguardian administration"
admin.site.site_title = "Mediguardian"
admin.site.index_title = "Platform administration"

urlpatterns = [
    path("admin/", admin.site.urls),
    # Authentication (allauth: login, signup, Google OAuth, reset, verification)
    path("accounts/", include("allauth.urls")),
    # Custom error pages use these names
    path("i18n/", include("django.conf.urls.i18n")),
    path("", include("accounts.urls")),
]

handler403 = "accounts.error_views.permission_denied"
handler404 = "accounts.error_views.page_not_found"
handler500 = "accounts.error_views.server_error"

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.BASE_DIR / "static")
