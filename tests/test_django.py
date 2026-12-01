"""The Django integration: its own tables and migrations, no startup side effects, no leaks."""

import json
from io import StringIO

import pytest
from django.core.cache import cache
from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.db.migrations.loader import MigrationLoader
from django.template import Context, Template
from django.test import override_settings

from novapost import conf
from novapost.models import OrderNovaPostAddress, get_order_model
from novapost.utils import create_novapost_address_for_order, extract_novapost_address_data
from tests.shop.models import Order

from .conftest import KEY, STAGE

pytestmark = pytest.mark.django_db


# --- tables and migrations ---------------------------------------------------------------------


def test_the_address_points_to_the_configured_order_model():
    assert OrderNovaPostAddress._meta.get_field("order").related_model is Order
    assert get_order_model() is Order


def test_the_migration_depends_on_the_configured_app():
    migration = MigrationLoader(None).get_migration("novapost", "0001_order_novapost_address")

    assert ("shop", "__first__") in migration.dependencies


def test_the_models_and_the_migrations_agree():
    call_command("makemigrations", "novapost", "--check", "--dry-run", stdout=StringIO())


@override_settings(NOVAPOST_ORDER_MODEL=None)
def test_without_the_order_model_setting_the_error_says_what_to_set():
    with pytest.raises(ImproperlyConfigured, match="NOVAPOST_ORDER_MODEL"):
        conf.order_model_label()


def test_starting_the_app_creates_no_schedule_and_makes_no_request(no_real_http):
    from django.apps import apps

    apps.get_app_config("novapost").ready()

    assert len(no_real_http.calls) == 0


# --- the order mixin ---------------------------------------------------------------------------


def test_the_mixin_reads_and_writes_the_one_address():
    order = Order.objects.create(number="A-1")
    assert order.get_novapost_address() is None and not order.has_novapost_delivery()

    order.set_novapost_address(name="Kyiv, Branch 1", settlement_id="10", division_id=20)
    order.set_novapost_address(name="Kyiv, Branch 2", settlement_id=10, division_id=21)

    assert OrderNovaPostAddress.objects.filter(order=order).count() == 1
    assert order.get_novapost_address().division_id == 21 and order.has_novapost_delivery()


def test_the_request_helpers_build_an_address():
    order = Order.objects.create(number="A-2")
    data = extract_novapost_address_data(
        {"order": {"order_novapost_address": {"name": "Lviv, 5", "settlement_id": "7", "division_id": "8"}}}
    )

    address = create_novapost_address_for_order(order, data)

    assert (address.settlement_id, address.division_id) == (7, 8)
    assert extract_novapost_address_data({"novapost_settlement_id": "x", "novapost_division_id": "1"}) is None


# --- views -------------------------------------------------------------------------------------


def test_divisions_are_proxied(client, jwt):
    jwt.get(f"{STAGE}/divisions", json=[{"id": 1}])

    response = client.get("/novapost/divisions/", {"countryCodes[]": "UA", "limit": "500"})

    assert response.status_code == 200 and response.json() == [{"id": 1}]
    assert "limit=101" in jwt.calls[-1].request.url


def test_an_api_failure_tells_the_browser_nothing_internal(client, jwt):
    jwt.get(f"{STAGE}/divisions", status=500, body=f"trace with {KEY}")

    response = client.get("/novapost/divisions/")

    assert response.status_code == 502
    assert KEY not in response.content.decode() and "trace" not in response.content.decode()


def test_a_missing_key_is_a_503_without_details(client, monkeypatch):
    monkeypatch.delenv("NOVAPOST_API_KEY")

    response = client.get("/novapost/divisions/")

    assert response.status_code == 503 and "NOVAPOST" not in response.content.decode()


def test_the_mode_comes_from_settings_not_from_the_request(client, jwt):
    jwt.get(f"{STAGE}/divisions", json=[])

    client.get("/novapost/divisions/", {"mode": "live"})

    assert all(call.request.url.startswith(STAGE) for call in jwt.calls)


@pytest.mark.parametrize("url", ["/novapost/admin/auth/login/", "/novapost/admin/auth/refresh/", "/novapost/admin/test/"])
def test_the_credential_endpoints_need_a_staff_user(client, url, no_real_http):
    response = client.get(url)

    assert response.status_code == 302 and "/admin/login/" in response["Location"]
    assert len(no_real_http.calls) == 0


def test_the_credential_endpoints_are_not_in_the_public_urls():
    from novapost import urls

    assert {p.name for p in urls.urlpatterns}.isdisjoint({"jwt_login", "jwt_refresh", "test"})


def test_a_staff_login_never_returns_the_token(admin_client, jwt):
    response = admin_client.get("/novapost/admin/auth/login/")

    assert response.status_code == 200 and response.json()["success"] is True
    assert "jwt-token-value" not in response.content.decode()


def test_the_cached_divisions_come_from_the_cache(client):
    cache.set(conf.ua_divisions_cache_key(), [{"id": 5}])

    assert client.get("/novapost/cached-ua-divisions/").json() == [{"id": 5}]


def test_the_cached_divisions_fall_back_to_the_file_and_warm_the_cache(client, tmp_path, settings):
    settings.NOVAPOST_UA_DIVISIONS_FILE = str(tmp_path / "divisions.json")
    (tmp_path / "divisions.json").write_text(json.dumps([{"id": 6}]), encoding="utf-8")

    assert client.get("/novapost/cached-ua-divisions/").json() == [{"id": 6}]
    assert cache.get(conf.ua_divisions_cache_key()) == [{"id": 6}]


def test_no_cached_divisions_is_a_404(client, tmp_path, settings):
    settings.NOVAPOST_UA_DIVISIONS_FILE = str(tmp_path / "none.json")

    assert client.get("/novapost/cached-ua-divisions/").status_code == 404


# --- the cache command ---------------------------------------------------------------------------


def test_the_cache_command_stores_every_page_in_the_cache_and_the_file(jwt, tmp_path, settings):
    settings.NOVAPOST_UA_DIVISIONS_FILE = str(tmp_path / "divisions.json")
    jwt.get(f"{STAGE}/divisions", json={"items": [{"id": n} for n in range(101)], "current_page": 1, "last_page": 2})
    jwt.get(f"{STAGE}/divisions", json={"items": [{"id": 101}], "current_page": 2, "last_page": 2})

    call_command("cache_ua_divisions", stdout=StringIO())

    cached = cache.get(conf.ua_divisions_cache_key())
    assert len(cached) == 102
    assert json.loads((tmp_path / "divisions.json").read_text(encoding="utf-8")) == cached


# --- template tags -------------------------------------------------------------------------------


def test_the_delivery_form_renders_with_its_assets():
    html = Template("{% load novapost %}{% novapost_delivery_form %}").render(Context({}))

    assert "novapost/js/novapost.js" in html and 'id="novapost-division-search"' in html


def test_the_delivery_form_can_leave_the_assets_to_the_page():
    html = Template("{% load novapost %}{% novapost_assets %}{% novapost_delivery_form include_assets=False %}").render(
        Context({})
    )

    assert html.count("novapost/js/novapost.js") == 1


def test_a_plain_include_still_brings_the_assets():
    html = Template('{% include "novapost/cart_fragment.html" %}').render(Context({}))

    assert "novapost/css/novapost.css" in html
