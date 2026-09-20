"""Connectors. Each returns public `Document` objects and never sends user data."""

from .base import Source, SourceResult, available_sources, get_source, registry  # noqa: F401
from . import demo, federal_register, local  # noqa: F401  (registers them)
