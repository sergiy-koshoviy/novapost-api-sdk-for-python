"""Staff-only endpoints: ``path("novapost/admin/", include("novapost.urls_admin"))``."""

from django.urls import path

from . import views

app_name = "novapost_admin"

urlpatterns = [
    path("auth/login/", views.jwt_login, name="jwt_login"),
    path("auth/refresh/", views.jwt_refresh, name="jwt_refresh"),
    path("test/", views.test_connection, name="test"),
]
