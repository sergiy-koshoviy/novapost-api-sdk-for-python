"""
NovaPost API SDK for Python.

``import novapost`` needs only ``requests``: it gives the HTTP client and its errors.
The Django integration (models, views, template tags, the cache command) lives in the same
package and is used by adding ``"novapost"`` to ``INSTALLED_APPS``; it needs the ``django``
extra (``pip install "novapost[django]"``).
"""

from .client import (
    APIRequestError,
    InvalidAPIKeyError,
    JWTError,
    NovaPostClient,
    NovaPostError,
)
from .version import __version__

__all__ = [
    "NovaPostClient",
    "NovaPostError",
    "InvalidAPIKeyError",
    "APIRequestError",
    "JWTError",
    "__version__",
]
