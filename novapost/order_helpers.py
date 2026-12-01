"""Mixin that adds Nova Poshta delivery to the host project's order model.

    from novapost.order_helpers import NovaPostOrderMixin

    class Order(NovaPostOrderMixin, models.Model):
        ...

and in settings ``NOVAPOST_ORDER_MODEL = "shop.Order"``. ``order.novapost_address`` is
Django's reverse relation of ``OrderNovaPostAddress.order`` (a manager); the methods below
read and write the one address of an order.
"""


class NovaPostOrderMixin:
    def get_novapost_address(self):
        """The order's Nova Poshta address, or None."""
        from .models import OrderNovaPostAddress

        if self.pk is None:
            return None
        return OrderNovaPostAddress.objects.filter(order=self).first()

    def has_novapost_delivery(self) -> bool:
        return self.get_novapost_address() is not None

    def set_novapost_address(self, *, name: str, settlement_id: int, division_id: int):
        """Create or replace the order's Nova Poshta address; return it."""
        from .models import OrderNovaPostAddress

        address, _ = OrderNovaPostAddress.objects.update_or_create(
            order=self,
            defaults={"name": name, "settlement_id": int(settlement_id), "division_id": int(division_id)},
        )
        return address
