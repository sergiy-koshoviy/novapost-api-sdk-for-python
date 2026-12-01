"""Scheduled refresh of the cached UA divisions, for projects that run Django-Q.

Nothing here runs by itself. A project that wants the daily refresh either calls
``setup_novapost_schedules()`` once (for example from a data migration or a deploy step), or
runs ``python manage.py cache_ua_divisions`` from its own scheduler (cron, Celery beat, ...).
Django-Q (``pip install "novapost[django-q]"``) is needed only for the first way.
"""

import logging
from datetime import datetime, timedelta

logger = logging.getLogger("novapost")

SCHEDULE_NAME = "Cache UA Divisions Daily"


def cache_ua_divisions_task():
    """What the schedule runs: the ``cache_ua_divisions`` command."""
    from django.core.management import call_command

    call_command("cache_ua_divisions")


def setup_novapost_schedules(hour: int = 3):
    """Create the daily Django-Q schedule once; return it (the existing one when present).

    Raises ImportError when Django-Q is not installed.
    """
    from django_q.models import Schedule
    from django_q.tasks import schedule

    existing = Schedule.objects.filter(name=SCHEDULE_NAME).first()
    if existing is not None:
        return existing

    now = datetime.now()
    next_run = now.replace(hour=hour, minute=0, second=0, microsecond=0)
    if next_run <= now:
        next_run += timedelta(days=1)

    created = schedule(
        "novapost.tasks.cache_ua_divisions_task",
        name=SCHEDULE_NAME,
        schedule_type="D",
        repeats=-1,
        next_run=next_run,
    )
    logger.info("NovaPost: scheduled the daily UA divisions cache, first run at %s", next_run)
    return created
