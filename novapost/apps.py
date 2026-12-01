from django.apps import AppConfig


class NovaPostConfig(AppConfig):
    """The Django integration. It changes nothing at startup: no schedules, no requests.
    A project that wants the daily division cache calls ``novapost.tasks.setup_novapost_schedules()``
    once, or runs ``manage.py cache_ua_divisions`` from its own scheduler."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "novapost"
    verbose_name = "Nova Post Integration"
