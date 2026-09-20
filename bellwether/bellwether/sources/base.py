"""Source protocol and registry."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Callable, Protocol

from ..models import Event


@dataclass
class SourceResult:
    events: list[Event]
    fetched: int                       # rows seen upstream, before filtering
    note: str = ""                     # anything the operator should know
    warnings: list[str] = field(default_factory=list)


class Source(Protocol):
    name: str
    requires_key: bool
    reports_fatalities: bool

    def fetch(self, start: date, end: date, **kwargs) -> SourceResult:
        ...


registry: dict[str, Source] = {}


def register(source: Source) -> Source:
    registry[source.name] = source
    return source


def get_source(name: str) -> Source:
    try:
        return registry[name]
    except KeyError:
        raise SystemExit(
            f"Unknown source {name!r}. Available: {', '.join(sorted(registry))}"
        ) from None


def available_sources() -> list[str]:
    return sorted(registry)
