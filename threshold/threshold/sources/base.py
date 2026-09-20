"""Source protocol and registry.

**The rule every connector in this package obeys:** a connector may filter by
date, and by nothing else. No search terms, no jurisdiction filters, no
category keywords — because the query itself is a disclosure. Asking a server
for "enforcement activity in Harris County" tells that server, its logs, its CDN
and anyone on the path that someone in Harris County is worried about
enforcement. Threshold pulls the whole day's public record and matches locally,
where the matching cannot be observed.

This costs bandwidth and buys the only privacy property that actually matters
here. If you add a connector, keep the rule.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Protocol

from ..models import Document


@dataclass
class SourceResult:
    documents: list[Document]
    fetched: int                       # records seen upstream before filtering
    note: str = ""
    warnings: list[str] = field(default_factory=list)


class Source(Protocol):
    name: str
    requires_key: bool
    leaks_query: bool                  # must be False for anything shipped here

    def fetch(self, start: date, end: date, **kwargs) -> SourceResult:
        ...


registry: dict[str, Source] = {}


def register(source: Source) -> Source:
    if getattr(source, "leaks_query", True):
        raise ValueError(
            f"Refusing to register {source.name!r}: it sends user-specific queries "
            "upstream. See the module docstring in sources/base.py."
        )
    registry[source.name] = source
    return source


def get_source(name: str) -> Source:
    try:
        return registry[name]
    except KeyError:
        raise SystemExit(
            f"Unknown source {name!r}. Available: {', '.join(sorted(registry))}") from None


def available_sources() -> list[str]:
    return sorted(registry)
