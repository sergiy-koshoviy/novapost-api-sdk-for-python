from django.db import models

from novapost.order_helpers import NovaPostOrderMixin


class Order(NovaPostOrderMixin, models.Model):
    """A host project's order, as small as it gets."""

    number = models.CharField(max_length=20)
