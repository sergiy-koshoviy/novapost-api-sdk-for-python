# Changelog

## Version 1.0.1

- The repository moved to GitHub: https://github.com/sergiy-koshoviy/novapost-api-sdk-for-python.
  The GitLab repository (rubyisua/novapost-api-sdk-for-python) is a read-only archive and keeps the
  history of 0.x; this repository starts at 1.0. Only the links changed, the code is 1.0.0's.

## Version 1.0.0

The SDK no longer depends on any one project: the client needs only `requests`, and the Django
integration points to the host project only through settings.

### Security
- The client no longer prints. 0.4.x printed every JWT request's query parameters, which include
  the API key, and the response with the token, to stdout. A project that ran 0.4.x has the key in
  its process logs: rotate the key.
- The API key, the JWT and the refresh token are kept out of error messages and logs (`***`);
  `repr(client)` does not show the key.
- The views no longer send exception text to the browser; the details go to the `novapost` logger.
- The JWT login/refresh and connection-test endpoints moved to `novapost.urls_admin` and require a
  staff user; the login no longer returns the token.
- The request's `mode` parameter is ignored: the mode comes from `NOVAPOST_MODE` (setting or
  environment).
- A test API key that earlier versions of this file, the README and two scripts contained is removed.

### Breaking changes
- `NOVAPOST_ORDER_MODEL` is required when the Django app is installed (it was hard-wired to
  `core.Order`). A project that already applied `novapost.0001` sets it to the model it pointed to:
  `NOVAPOST_ORDER_MODEL = "core.Order"`; the table and the migration state stay the same.
- The app no longer creates a Django-Q schedule at startup. Call
  `novapost.tasks.setup_novapost_schedules()` once, or run `cache_ua_divisions` from a scheduler.
- `django-q2` is no longer a dependency; Django is an extra: `novapost[django]`, `novapost[django-q]`.
- `create_order_with_novapost_address()` is removed: it was one project's checkout. Use
  `extract_novapost_address_data()` and `order.set_novapost_address(...)`.
- `NovaPostOrderMixin.novapost_address` (a property Django's reverse relation already hid) is removed;
  `set_novapost_address()` is new.
- `NovaPostClient` refuses an empty key and a mode other than `sandbox`/`live`.
- An API error is answered with 502 and a short message; a missing or rejected key with 503.

### New
- Template tags: `{% novapost_assets %}`, `{% novapost_delivery_form %}`.
- `novapost.conf` reads every setting at run time; `NOVAPOST_UA_DIVISIONS_FILE`.
- `cache_ua_divisions` also writes the JSON file the `cached_ua_divisions` view falls back to.
- Tests with mocked HTTP (`pytest`), `novapost.__version__`.

### Fixes
- `extract_novapost_address_data()` returns None for non-numeric ids in the flat form too (it raised).
- Dead code after `return` in `refresh_jwt_token()`.

## Earlier versions

See CHANGELOG.md in the GitLab archive.
