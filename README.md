# NovaPost API SDK for Python

An unofficial client for the [Nova Poshta (Nova Post) API](https://api.novapost.com/developers/index.html#overview),
with an optional Django integration: its own tables and migrations, an order-model mixin, views,
template tags and a command that caches the Ukrainian divisions.

```bash
pip install "novapost @ git+https://github.com/sergiy-koshoviy/novapost-api-sdk-for-python.git@v1.0.1"            # client only
pip install "novapost[django] @ git+https://github.com/sergiy-koshoviy/novapost-api-sdk-for-python.git@v1.0.1"    # + Django
```

Pin a tag or a commit, never a branch: a branch moves under you.

## The client

`import novapost` needs only `requests`.

```python
from novapost import NovaPostClient, NovaPostError

client = NovaPostClient(api_key="...", mode="live")      # "sandbox" (default) or "live"
client = NovaPostClient.from_env()                         # the key from the environment, see below

with NovaPostClient.from_env() as client:
    divisions = client.list_divisions(country_codes=["UA"], statuses=["Working"], limit=101, page=1)
```

| Environment variable | Meaning |
| --- | --- |
| `NOVAPOST_MODE` | `sandbox` (default) or `live` |
| `NOVAPOST_SANDBOX_API_KEY`, `NOVAPOST_LIVE_API_KEY` | the key of each mode |
| `NOVAPOST_API_KEY` | the key used when the mode's own key is not set |
| `NOVAPOST_SANDBOX_BASE_URL`, `NOVAPOST_LIVE_BASE_URL` | only to override the default URLs |

The client gets a JWT for you and renews it when it expires. Errors: `NovaPostError` and its
subclasses `InvalidAPIKeyError`, `APIRequestError`, `JWTError`. The client never prints, never logs the
key or a token, and keeps both out of its error messages; it logs to the `novapost` logger.

## Django

```python
INSTALLED_APPS = [..., "novapost"]
NOVAPOST_ORDER_MODEL = "shop.Order"       # your order model, like AUTH_USER_MODEL
NOVAPOST_MODE = "live"                    # optional; the environment variable otherwise
```

```bash
python manage.py migrate novapost
```

The app creates its own table (`order_novapost_address`) and points to your order model only through
`NOVAPOST_ORDER_MODEL`. It does nothing at startup: no requests, no schedules.

**Your order model**

```python
from novapost.order_helpers import NovaPostOrderMixin

class Order(NovaPostOrderMixin, models.Model):
    ...

order.set_novapost_address(name="Kyiv, Branch 1", settlement_id=10, division_id=20)
order.get_novapost_address()     # the address or None
order.has_novapost_delivery()
```

`novapost.utils.extract_novapost_address_data(request.data)` reads the address a checkout form sends.

**URLs**

```python
path("novapost/", include("novapost.urls")),              # public: divisions, legacy lookups, cached UA divisions
path("novapost/admin/", include("novapost.urls_admin")),  # staff only: JWT login/refresh, connection test
```

You may include only some of the public routes: they are named `divisions`, `areas`, `cities`,
`warehouses`, `warehouse_types`, `cached_ua_divisions`. An error response never contains the
exception text; the details go to the log.

**Template tags**

```django
{% load novapost %}
{% novapost_assets %}                                  {# the CSS and JS, once per page #}
{% novapost_delivery_form include_assets=False %}      {# the delivery choice and division picker #}
```

Override `templates/novapost/cart_fragment.html` in your project to change the markup.

**Cached UA divisions**

`python manage.py cache_ua_divisions` fetches every working division in Ukraine and stores it in the
Django cache and in a JSON file; `cached-ua-divisions/` serves it. Run it from your scheduler, or
create a daily Django-Q schedule once (`pip install "novapost[django-q]"`):

```python
from novapost.tasks import setup_novapost_schedules
setup_novapost_schedules(hour=3)
```

| Setting | Default |
| --- | --- |
| `NOVAPOST_UA_DIVISIONS_CACHE_KEY` | `"novapost:ua:divisions"` |
| `NOVAPOST_UA_DIVISIONS_CACHE_TIMEOUT` | `None` (no expiry) |
| `NOVAPOST_UA_DIVISIONS_FILE` | `MEDIA_ROOT/novapost_ua_divisions.json` |
| `NOVAPOST_PAGE_DELAY_SECONDS` (environment) | `0.5` between pages |

More in [CACHING_SETUP.md](CACHING_SETUP.md).

## Development

```bash
pip install -e ".[test]"
pytest
```

The tests mock every HTTP request and use fake keys; they never call the real API.
`examples/check_connection.py` checks a real key by hand (it reads it from the environment).

Upgrading from 0.4: see [CHANGELOG.md](CHANGELOG.md).
