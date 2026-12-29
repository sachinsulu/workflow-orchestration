"""Give changed application assets fresh browser cache keys."""
from functools import lru_cache
from hashlib import sha256
from pathlib import Path

from django import template
from django.contrib.staticfiles import finders
from django.templatetags.static import static

register = template.Library()


@lru_cache(maxsize=128)
def _version(path, modified_ns, size):
    # File metadata invalidates the cached digest during local development.
    return sha256(path.read_bytes()).hexdigest()[:16]


@register.simple_tag
def asset(name):
    url = static(name)
    source = finders.find(name)
    if not source:
        return url
    path = Path(source)
    metadata = path.stat()
    version = _version(path, metadata.st_mtime_ns, metadata.st_size)
    return f"{url}?v={version}"
