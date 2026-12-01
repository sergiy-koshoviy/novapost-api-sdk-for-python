"""Tables of the Django integration. Each points to the host project only through
``NOVAPOST_ORDER_MODEL``, so the same migrations work in any project."""

from django.db import models

from . import conf


class OrderNovaPostAddress(models.Model):
    """The Nova Poshta division an order is delivered to."""

    order = models.ForeignKey(
        conf.order_model_label(),
        on_delete=models.CASCADE,
        related_name="novapost_address",
    )
    name = models.TextField(help_text="Full address name (settlement + name)")
    settlement_id = models.IntegerField(help_text="NovaPost settlement ID")
    division_id = models.IntegerField(help_text="NovaPost division ID")

    class Meta:
        db_table = "order_novapost_address"
        verbose_name = "NovaPost Address"
        verbose_name_plural = "NovaPost Addresses"

    def __str__(self) -> str:
        return f"NovaPost address for Order #{self.order_id}: {self.name}"


def get_order_model():
    """The model ``NOVAPOST_ORDER_MODEL`` names."""
    from django.apps import apps

    return apps.get_model(conf.order_model_label())
