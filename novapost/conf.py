"""Settings of the Django integration, read in one place.

==================================  =========================================================
``NOVAPOST_ORDER_MODEL``            Required when the app is installed: the host project's
                                    order model, ``"app_label.ModelName"`` (like
                                    ``AUTH_USER_MODEL``). ``OrderNovaPostAddress`` points to it.
``NOVAPOST_MODE``                   ``"sandbox"`` (default) or ``"live"``; the environment
                                    variable of the same name is used when the setting is
                                    absent.
``NOVAPOST_UA_DIVISIONS_CACHE_KEY`` Django cache key of the cached UA divisions
                                    (default ``"novapost:ua:divisions"``).
``NOVAPOST_UA_DIVISIONS_CACHE_TIMEOUT``  Cache timeout in seconds (default ``None``: no expiry).
``NOVAPOST_UA_DIVISIONS_FILE``      JSON file kept beside the cache (default
                                    ``MEDIA_ROOT/novapost_ua_divisions.json``).
==================================  =========================================================

API keys are never Django settings: the client reads them from the environment
(``NovaPostClient.from_env``), so they stay out of ``settings.py`` and out of error pages.
"""

import os

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured


def order_model_label() -> str:
    """The configured order model, ``"app_label.ModelName"``."""
    label = getattr(settings, "NOVAPOST_ORDER_MODEL", None)
    if not label or label.count(".") != 1:
        raise ImproperlyConfigured(
            "novapost: set NOVAPOST_ORDER_MODEL to your order model, e.g. NOVAPOST_ORDER_MODEL = 'shop.Order'"
        )
    return label


def mode() -> str:
    return getattr(settings, "NOVAPOST_MODE", None) or os.getenv("NOVAPOST_MODE", "sandbox")


def ua_divisions_cache_key() -> str:
    return getattr(settings, "NOVAPOST_UA_DIVISIONS_CACHE_KEY", "novapost:ua:divisions")


def ua_divisions_cache_timeout():
    return getattr(settings, "NOVAPOST_UA_DIVISIONS_CACHE_TIMEOUT", None)


def ua_divisions_file() -> str:
    configured = getattr(settings, "NOVAPOST_UA_DIVISIONS_FILE", None)
    if configured:
        return str(configured)
    media_root = getattr(settings, "MEDIA_ROOT", "") or os.path.join(str(getattr(settings, "BASE_DIR", ".")), "media")
    return os.path.join(str(media_root), "novapost_ua_divisions.json")
