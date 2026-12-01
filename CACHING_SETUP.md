# NovaPost UA Divisions Caching

`python manage.py cache_ua_divisions` fetches every working division in Ukraine from the NovaPost API
(101 per page, `countryCodes[]=UA&statuses[]=Working`) and stores the list:

- in the Django cache, key `NOVAPOST_UA_DIVISIONS_CACHE_KEY` (default `novapost:ua:divisions`),
  timeout `NOVAPOST_UA_DIVISIONS_CACHE_TIMEOUT` (default: none);
- in the JSON file `NOVAPOST_UA_DIVISIONS_FILE` (default `MEDIA_ROOT/novapost_ua_divisions.json`).

The `cached-ua-divisions/` view serves the cache, falls back to the file (and warms the cache from it),
and answers 404 when neither holds data. If the API returns nothing, the command keeps the existing
cache and fails.

## Keeping it fresh

The app runs nothing by itself. Pick one:

**Your scheduler** (cron, systemd timer, Celery beat):

```cron
0 3 * * * cd /path/to/project && python manage.py cache_ua_divisions >> /var/log/novapost_cache.log 2>&1
```

**Django-Q** (`pip install "novapost[django-q]"`, `django_q` in `INSTALLED_APPS`, a `Q_CLUSTER`
setting, `migrate`, and a running `python manage.py qcluster`). Create the daily schedule once, for
example in a data migration or a deploy step:

```python
from novapost.tasks import setup_novapost_schedules

setup_novapost_schedules(hour=3)   # returns the existing schedule if there is one
```

Run the command once by hand after installing, so the first visitors do not wait for the schedule.

## Tuning

- `NOVAPOST_PAGE_DELAY_SECONDS` (environment, default `0.5`): pause between pages, against the API's
  rate limit.
- The list is several MB; a Redis cache backend serves it well.

## Troubleshooting

- 404 from `cached-ua-divisions/`: run `python manage.py cache_ua_divisions` and read its output.
- Stale data: check that your scheduler (or `qcluster`) runs; with Django-Q,
  `Schedule.objects.filter(name="Cache UA Divisions Daily")`.
