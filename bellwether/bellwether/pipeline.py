"""Orchestration: ingest -> score -> export."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Iterable, Sequence

from .config import Config
from .geo import unmapped_codes
from .models import RiskAssessment
from .risk import score_country
from .sources import get_source
from .store import Store


def ingest(store: Store, source_name: str, start: date, end: date, **kwargs) -> dict:
    """Pull one source's events for a date range into the store."""
    source = get_source(source_name)
    result = source.fetch(start, end, **kwargs)
    inserted = store.add_events(result.events)
    store.log_ingest(
        source=source_name,
        ran_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        window=f"{start.isoformat()}..{end.isoformat()}",
        fetched=result.fetched, inserted=inserted, note=result.note,
    )
    return {
        "source": source_name,
        "fetched": result.fetched,
        "normalised": len(result.events),
        "inserted": inserted,
        "duplicates_skipped": len(result.events) - inserted,
        "note": result.note,
        "warnings": result.warnings[:10],
        "n_warnings": len(result.warnings),
        "unmapped_country_codes": unmapped_codes(),
    }


def score_all(
    store: Store,
    cfg: Config,
    as_of: date | None = None,
    countries: Sequence[str] | None = None,
    min_events: int = 50,
    persist: bool = True,
) -> list[RiskAssessment]:
    """Score every country with enough data, highest risk first."""
    if as_of is None:
        _, latest = store.date_range()
        as_of = latest or date.today()
    targets = list(countries) if countries else store.countries(min_events=min_events)
    out: list[RiskAssessment] = []
    for country in targets:
        assessment = score_country(store, country, as_of, cfg)
        if persist:
            store.save_assessment(assessment)
        out.append(assessment)
    out.sort(key=lambda a: a.probability, reverse=True)
    return out


def score_history(
    store: Store,
    cfg: Config,
    country: str,
    as_of: date,
    weeks: int = 12,
) -> list[dict]:
    """Weekly risk trajectory — the trend matters more than today's number."""
    points = []
    for i in range(weeks - 1, -1, -1):
        d = as_of - timedelta(weeks=i)
        a = score_country(store, country, d, cfg)
        points.append({
            "date": d.isoformat(),
            "probability": round(a.probability, 4),
            "band": a.band,
        })
    return points
