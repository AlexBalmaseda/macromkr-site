"""Shared builders for the tests."""

from __future__ import annotations

from datetime import date, timedelta

from bellwether import taxonomy as tx
from bellwether.models import Event

AS_OF = date(2026, 9, 20)


def ev(day: date, category: str = tx.OTHER, *, country: str = "ZZT",
       actor: str = tx.UNKNOWN, target: str = tx.UNKNOWN, intensity: float = 0.0,
       fatalities: int = 0, admin1: str | None = None, n: int = 0,
       headline: str = "") -> Event:
    return Event(
        event_id=f"{country}-{day}-{category}-{n}", day=day, country=country,
        source="test", category=category, actor=actor, target=target,
        intensity=intensity, mentions=1, fatalities=fatalities, admin1=admin1,
        headline=headline,
    )


def constant_history(as_of: date, days: int, per_day: dict[str, int],
                     country: str = "ZZT") -> list[Event]:
    """`days` days ending at `as_of`, each with a fixed category mix."""
    out: list[Event] = []
    for offset in range(days):
        day = as_of - timedelta(days=offset)
        for category, count in per_day.items():
            for i in range(count):
                out.append(ev(day, category, country=country, n=i,
                              admin1=f"area{i % 3}"))
    return out


def gdelt_row(*, event_id: str = "1001", day: str = "20260901",
              event_code: str = "145", goldstein: str = "-7.5",
              articles: str = "12", geo_country: str = "UP",
              a1_type: str = "OPP", a2_type: str = "COP",
              a1_country: str = "UKR", a2_country: str = "UKR",
              url: str = "https://news.invalid/2026/09/protesters-clash-with-police-in-kyiv.html",
              version: int = 1) -> str:
    """Build one tab-separated GDELT export row of the right width."""
    n_cols = 58 if version == 1 else 61
    row = [""] * n_cols
    geo_base = 51 if version == 1 else 53
    lat_idx = 53 if version == 1 else 56
    row[0] = event_id
    row[1] = day
    row[5] = a1_country + a1_type
    row[7] = a1_country
    row[12] = a1_type
    row[15] = a2_country + a2_type
    row[17] = a2_country
    row[22] = a2_type
    row[26] = event_code
    row[28] = event_code[:2]
    row[30] = goldstein
    row[31] = articles
    row[33] = articles
    row[geo_base] = geo_country
    row[geo_base + 1] = geo_country + "12"
    row[lat_idx] = "50.45"
    row[lat_idx + 1] = "30.52"
    row[n_cols - 1] = url
    return "\t".join(row)
