"""Template tags that put the integration's pieces on any page of the host project.

    {% load novapost %}
    {% novapost_assets %}            the CSS and JS of the division picker (once per page)
    {% novapost_delivery_form %}     the delivery method choice and the division picker

Override ``templates/novapost/cart_fragment.html`` in the project to change the markup.
"""

from django import template
from django.templatetags.static import static
from django.utils.html import format_html

register = template.Library()


@register.simple_tag
def novapost_assets():
    return format_html(
        '<link rel="stylesheet" href="{}">\n<script src="{}" defer></script>',
        static("novapost/css/novapost.css"),
        static("novapost/js/novapost.js"),
    )


@register.inclusion_tag("novapost/cart_fragment.html", takes_context=True)
def novapost_delivery_form(context, include_assets=True):
    return {"novapost_include_assets": include_assets, "request": context.get("request")}
