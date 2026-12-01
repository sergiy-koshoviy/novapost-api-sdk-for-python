"""Django views of the integration.

``novapost.urls`` holds the public lookups (divisions and the legacy address endpoints) and
the cached UA divisions. ``novapost.urls_admin`` holds the JWT and connection-test endpoints;
they return or use the account's credentials, so every one of them requires a staff user.

An error never sends the exception text to the browser: it is logged, and the response
carries a short message.
"""

import json
import logging
import os
from functools import wraps
from typing import Optional

from django.contrib.admin.views.decorators import staff_member_required
from django.core.cache import cache
from django.http import HttpRequest, HttpResponse, JsonResponse

from . import conf
from .client import InvalidAPIKeyError, JWTError, NovaPostClient, NovaPostError

logger = logging.getLogger("novapost")

UNAVAILABLE = "Nova Poshta service is unavailable, please try again later."
NOT_CONFIGURED = "Nova Poshta is not configured."


def get_client(mode: Optional[str] = None) -> NovaPostClient:
    """A client for ``mode`` (default: ``NOVAPOST_MODE``), with the key from the environment."""
    return NovaPostClient.from_env(mode=mode or conf.mode())


_get_client = get_client  # the pre-1.0 name


def api_errors(view):
    """Turn the SDK's errors into JSON responses that reveal nothing internal."""

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        try:
            return view(request, *args, **kwargs)
        except InvalidAPIKeyError:
            logger.error("NovaPost: the API key is missing or rejected (%s)", view.__name__)
            return JsonResponse({"error": NOT_CONFIGURED}, status=503)
        except NovaPostError as exc:
            logger.warning("NovaPost API error in %s: %s", view.__name__, exc)
            return JsonResponse({"error": UNAVAILABLE}, status=502)

    return wrapper


def _int(value, maximum=None):
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return min(number, maximum) if maximum is not None else number


@api_errors
def divisions(request: HttpRequest) -> HttpResponse:
    """Divisions (branches, postomats) filtered by the query parameters."""
    params = {}
    country_codes = request.GET.getlist("countryCodes[]") or request.GET.getlist("country_codes")
    division_categories = request.GET.getlist("divisionCategories[]") or request.GET.getlist("division_categories")
    statuses = request.GET.getlist("statuses[]") or request.GET.getlist("statuses")
    if country_codes:
        params["country_codes"] = country_codes
    if division_categories:
        params["division_categories"] = division_categories
    if statuses:
        params["statuses"] = statuses
    if request.GET.get("name"):
        params["name"] = request.GET["name"]
    limit = _int(request.GET.get("limit"), maximum=101)  # the API's maximum
    if limit:
        params["limit"] = limit
    page = _int(request.GET.get("page"))
    if page:
        params["page"] = page
    if request.GET.get("prohibitedIssuance"):
        params["prohibitedIssuance"] = request.GET["prohibitedIssuance"]
    return JsonResponse(get_client().list_divisions(**params), safe=False)


# Legacy address endpoints: they all read the divisions endpoint.


@api_errors
def areas(request: HttpRequest) -> HttpResponse:
    return JsonResponse(get_client().list_areas(), safe=False)


@api_errors
def cities(request: HttpRequest) -> HttpResponse:
    area = request.GET.get("area_ref") or request.GET.get("area_id")
    if not area:
        return JsonResponse({"error": "area_ref or area_id parameter is required"}, status=400)
    return JsonResponse(get_client().list_cities(area_ref=area), safe=False)


@api_errors
def warehouses(request: HttpRequest) -> HttpResponse:
    city = request.GET.get("city_ref") or request.GET.get("city_id")
    if not city:
        return JsonResponse({"error": "city_ref or city_id parameter is required"}, status=400)
    return JsonResponse(get_client().list_warehouses(city_ref=city), safe=False)


@api_errors
def warehouse_types(request: HttpRequest) -> HttpResponse:
    warehouse = request.GET.get("warehouse_ref") or request.GET.get("warehouse_id")
    if not warehouse:
        return JsonResponse({"error": "warehouse_ref or warehouse_id parameter is required"}, status=400)
    return JsonResponse(get_client().list_warehouse_types(warehouse_ref=warehouse), safe=False)


def cached_ua_divisions(request: HttpRequest) -> HttpResponse:
    """The cached UA divisions, for searching in the browser: from the Django cache, else from
    the JSON file the ``cache_ua_divisions`` command writes."""
    key = conf.ua_divisions_cache_key()
    try:
        data = cache.get(key)
    except Exception:  # a cache backend that is down must not break the page
        logger.exception("NovaPost: reading the UA divisions cache %r failed", key)
        data = None
    if data:
        return JsonResponse(data, safe=False)

    path = conf.ua_divisions_file()
    missing = JsonResponse({"error": "The divisions cache is empty. Run: python manage.py cache_ua_divisions"}, status=404)
    if not os.path.exists(path) or os.path.getsize(path) < 10:
        logger.warning("NovaPost: no cached UA divisions in %r or %s", key, path)
        return missing
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        logger.exception("NovaPost: the UA divisions file %s is unreadable", path)
        return missing
    if not data:
        return missing
    try:
        cache.set(key, data, timeout=conf.ua_divisions_cache_timeout())
    except Exception:
        logger.exception("NovaPost: writing the UA divisions cache %r failed", key)
    return JsonResponse(data, safe=False)


# Staff-only endpoints (novapost.urls_admin): they show or use the account's credentials.


@staff_member_required
def jwt_login(request: HttpRequest) -> HttpResponse:
    client = get_client()
    try:
        client.create_jwt_token()
    except NovaPostError as exc:
        logger.warning("NovaPost: JWT login failed: %s", exc)
        return JsonResponse({"success": False, "error": str(exc)}, status=502)
    return JsonResponse({"success": bool(client._jwt_token), "expires_at": client._token_expires_at})


@staff_member_required
def jwt_refresh(request: HttpRequest) -> HttpResponse:
    client = get_client()
    try:
        client.refresh_jwt_token()
    except NovaPostError as exc:
        logger.warning("NovaPost: JWT refresh failed: %s", exc)
        return JsonResponse({"success": False, "error": str(exc)}, status=502)
    return JsonResponse({"success": bool(client._jwt_token), "expires_at": client._token_expires_at})


@staff_member_required
def test_connection(request: HttpRequest) -> HttpResponse:
    mode = conf.mode()
    try:
        client = get_client(mode)
        client.list_divisions(limit=1)
    except (NovaPostError, JWTError) as exc:
        return JsonResponse({"success": False, "mode": mode, "error_type": type(exc).__name__, "message": str(exc)}, status=502)
    return JsonResponse({"success": True, "mode": mode, "base_url": client.base_url})
