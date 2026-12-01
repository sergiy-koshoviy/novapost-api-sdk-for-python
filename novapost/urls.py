"""Public endpoints: ``path("novapost/", include("novapost.urls"))``.

The JWT and connection-test endpoints are in ``novapost.urls_admin`` and need a staff user.
"""

from django.urls import path

from . import views

app_name = "novapost"

urlpatterns = [
    path("divisions/", views.divisions, name="divisions"),
    path("areas/", views.areas, name="areas"),
    path("cities/", views.cities, name="cities"),
    path("warehouses/", views.warehouses, name="warehouses"),
    path("warehouse-types/", views.warehouse_types, name="warehouse_types"),
    path("cached-ua-divisions/", views.cached_ua_divisions, name="cached_ua_divisions"),
]
