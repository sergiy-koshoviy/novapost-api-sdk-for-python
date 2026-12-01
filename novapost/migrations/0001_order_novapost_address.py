import django.db.models.deletion
from django.db import migrations, models

from novapost import conf


class Migration(migrations.Migration):
    # The order model comes from NOVAPOST_ORDER_MODEL, like AUTH_USER_MODEL. A project that
    # applied this migration before 1.0 (when it pointed to core.Order) sets
    # NOVAPOST_ORDER_MODEL = "core.Order": the state and the table stay the same.

    initial = True

    dependencies = [
        migrations.swappable_dependency(conf.order_model_label()),
    ]

    operations = [
        migrations.CreateModel(
            name="OrderNovaPostAddress",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.TextField(help_text="Full address name (settlement + name)")),
                ("settlement_id", models.IntegerField(help_text="NovaPost settlement ID")),
                ("division_id", models.IntegerField(help_text="NovaPost division ID")),
                (
                    "order",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="novapost_address",
                        to=conf.order_model_label(),
                    ),
                ),
            ],
            options={
                "db_table": "order_novapost_address",
                "verbose_name": "NovaPost Address",
                "verbose_name_plural": "NovaPost Addresses",
            },
        ),
    ]
