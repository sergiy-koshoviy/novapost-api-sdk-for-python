from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("novapost/", include("novapost.urls")),
    path("novapost/admin/", include("novapost.urls_admin")),
]
