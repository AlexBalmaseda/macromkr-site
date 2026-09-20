"""GDELT connector — the primary free, global, no-key event feed.

GDELT machine-codes worldwide news into CAMEO events with actors, a Goldstein
conflictuality score and geolocation. That is exactly the shape this model
needs, and it is why GDELT is the default source.

Know what you are buying, though:

* GDELT codes *news reports*, not verified incidents. One event reported by 200
  outlets is 200 rows. `NumArticles` is carried through as `mentions` and used
  only as the coverage denominator — never as an importance weight.
* Coverage is heavily English-language and skews to countries the international
  press cares about. A censored country goes quiet exactly when it matters most,
  which is why every signal is a share of that country's own volume.
* GDELT does **not** report fatalities. Pair it with ACLED if deaths matter.

Two access paths, both plain HTTP with no key:
  - `daily`  — one file per day, GDELT 1.0 (`YYYYMMDD.export.CSV.zip`). Use for
               history and for anything older than yesterday.
  - `latest` — the rolling GDELT 2.0 15-minute file. Use for a live top-up.
"""

from __future__ import annotations

import csv
import io
from datetime import date, timedelta
from urllib.parse import unquote, urlparse

from .. import taxonomy as tx
from ..geo import to_iso3
from ..models import Event
from .base import SourceResult, register
from .http import FetchError, get, get_zipped_csv

NAME = "gdelt"

V1_DAILY_URL = "http://data.gdeltproject.org/events/{yyyymmdd}.export.CSV.zip"
V2_LASTUPDATE_URL = "http://data.gdeltproject.org/gdeltv2/lastupdate.txt"

# Column layouts differ between GDELT 1.0 (58 cols) and 2.0 (61 cols); the 2.0
# schema inserts an ADM2 column into each of the three geography blocks.
COLUMNS_V1 = {
    "id": 0, "date": 1, "a1_code": 5, "a1_country": 7, "a1_type": 12,
    "a2_code": 15, "a2_country": 17, "a2_type": 22,
    "event_code": 26, "root_code": 28, "quad": 29, "goldstein": 30,
    "mentions": 31, "articles": 33, "tone": 34,
    "geo_country": 51, "geo_adm1": 52, "lat": 53, "lon": 54,
    "url": 57, "n_cols": 58,
}
COLUMNS_V2 = {
    "id": 0, "date": 1, "a1_code": 5, "a1_country": 7, "a1_type": 12,
    "a2_code": 15, "a2_country": 17, "a2_type": 22,
    "event_code": 26, "root_code": 28, "quad": 29, "goldstein": 30,
    "mentions": 31, "articles": 33, "tone": 34,
    "geo_country": 53, "geo_adm1": 54, "lat": 56, "lon": 57,
    "url": 60, "n_cols": 61,
}


def _layout(n_fields: int) -> dict:
    if n_fields >= COLUMNS_V2["n_cols"]:
        return COLUMNS_V2
    if n_fields >= COLUMNS_V1["n_cols"]:
        return COLUMNS_V1
    raise ValueError(
        f"Unrecognised GDELT row width ({n_fields} columns); expected "
        f"{COLUMNS_V1['n_cols']} (v1) or {COLUMNS_V2['n_cols']} (v2). "
        "GDELT has changed its schema before — check the current codebook."
    )


def headline_from_url(url: str) -> str:
    """Best-effort readable title from a news URL slug.

    GDELT's event export carries no headline, only the source URL. The slug is
    a usable stand-in for evidence trails and keyword matching, and it is
    clearly derived rather than reported — never treat it as a verified title.
    """
    if not url:
        return ""
    path = urlparse(url).path
    slug = unquote(path.rstrip("/").rsplit("/", 1)[-1])
    for suffix in (".html", ".htm", ".php", ".amp"):
        if slug.endswith(suffix):
            slug = slug[: -len(suffix)]
    slug = slug.replace("_", "-").replace("+", "-")
    words = [w for w in slug.split("-") if w and not w.isdigit()]
    if len(words) < 3:
        return ""
    return " ".join(words).strip().capitalize()


def _f(value: str, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def parse_rows(text: str, start: date | None = None, end: date | None = None,
               min_articles: int = 1) -> tuple[list[Event], int, list[str]]:
    """Parse a GDELT export CSV (tab-separated, headerless) into events."""
    events: list[Event] = []
    warnings: list[str] = []
    seen_rows = 0
    reader = csv.reader(io.StringIO(text), delimiter="\t", quoting=csv.QUOTE_NONE)
    layout: dict | None = None
    for row in reader:
        if not row or len(row) < COLUMNS_V1["n_cols"]:
            continue
        seen_rows += 1
        if layout is None:
            layout = _layout(len(row))
        try:
            day = date(int(row[layout["date"]][:4]), int(row[layout["date"]][4:6]),
                       int(row[layout["date"]][6:8]))
        except (ValueError, IndexError):
            continue
        if (start and day < start) or (end and day > end):
            continue
        articles = int(_f(row[layout["articles"]], 1))
        if articles < min_articles:
            continue

        geo_country = row[layout["geo_country"]].strip()
        if not geo_country:
            continue  # ungeocoded events cannot be attributed to a country
        country = to_iso3(geo_country)

        url = row[layout["url"]].strip()
        headline = headline_from_url(url)
        category = tx.cameo_category(row[layout["event_code"]], headline)
        actor = tx.cameo_actor(row[layout["a1_code"]], row[layout["a1_type"]],
                               to_iso3(row[layout["a1_country"]]) if row[layout["a1_country"]].strip() else "",
                               country)
        target = tx.cameo_actor(row[layout["a2_code"]], row[layout["a2_type"]],
                                to_iso3(row[layout["a2_country"]]) if row[layout["a2_country"]].strip() else "",
                                country)
        adm1 = row[layout["geo_adm1"]].strip() or None

        events.append(Event(
            event_id=row[layout["id"]].strip(),
            day=day, country=country, source=NAME, category=category,
            actor=actor, target=target,
            intensity=_f(row[layout["goldstein"]]),
            mentions=articles,
            fatalities=0,            # GDELT does not report deaths
            admin1=adm1,
            lat=_f(row[layout["lat"]], None) if row[layout["lat"]].strip() else None,
            lon=_f(row[layout["lon"]], None) if row[layout["lon"]].strip() else None,
            headline=headline, url=url,
        ))
    if layout is None and seen_rows == 0:
        warnings.append("GDELT file parsed to zero usable rows.")
    return events, seen_rows, warnings


def latest_export_url() -> str:
    """Resolve the current GDELT 2.0 15-minute export file."""
    text = get(V2_LASTUPDATE_URL).decode("utf-8", "replace")
    for line in text.splitlines():
        parts = line.split()
        if parts and parts[-1].endswith("export.CSV.zip"):
            return parts[-1]
    raise FetchError("lastupdate.txt did not list an export file")


class GdeltSource:
    name = "gdelt"
    requires_key = False
    reports_fatalities = False

    def fetch(self, start: date, end: date, mode: str = "daily",
              min_articles: int = 2, **kwargs) -> SourceResult:
        events: list[Event] = []
        fetched = 0
        warnings: list[str] = []

        if mode == "latest":
            url = latest_export_url()
            evs, n, warns = parse_rows(get_zipped_csv(url), None, None, min_articles)
            return SourceResult(evs, n, note=f"GDELT 2.0 rolling file {url}", warnings=warns)

        day = start
        while day <= end:
            url = V1_DAILY_URL.format(yyyymmdd=day.strftime("%Y%m%d"))
            try:
                text = get_zipped_csv(url)
            except FetchError as exc:
                # A missing day is normal for very recent dates; keep going.
                warnings.append(f"{day.isoformat()}: {exc}")
                day += timedelta(days=1)
                continue
            evs, n, warns = parse_rows(text, day, day, min_articles)
            events.extend(evs)
            fetched += n
            warnings.extend(warns)
            day += timedelta(days=1)

        return SourceResult(
            events=events, fetched=fetched,
            note=f"GDELT 1.0 daily exports, {start}..{end}, min_articles={min_articles}",
            warnings=warnings,
        )


register(GdeltSource())
