"""Upstream connectors. Each one returns canonical `Event` objects."""

from .base import Source, SourceResult, registry, get_source, available_sources  # noqa: F401
from . import demo, gdelt, acled, reliefweb  # noqa: F401  (registers them)
