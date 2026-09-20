"""ReliefWeb connector — UN OCHA's humanitarian reporting stream.

Free, no key, and editorially curated, which makes it a useful *corroboration*
layer rather than a volume source: GDELT tells you the press is excited,
ReliefWeb tells you humanitarian agencies have started filing. Displacement and
access reports are among the earliest hard indicators that a crisis is real.

Volume is low (tens of reports a day worldwide), so treat it as confirmation,
not as a signal base. Categories are keyword-derived from report titles and
themes; ReliefWeb has no event coding scheme to map from.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from .. import taxonomy as tx
from ..geo import to_iso3
from ..models import Event, stable_id
from .base import SourceResult, register
from .http import FetchError, get_json

NAME = "reliefweb"
API_URL = "https://api.reliefweb.int/v1/reports"
APPNAME = "bellwether-earlywarning"

# Ordered most-specific first; the first match wins.
TITLE_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    (tx.ARMED_CLASH, ("armed clash", "fighting", "hostilities", "offensive",
                      "armed conflict", "frontline", "front line")),
    (tx.REMOTE_VIOLENCE, ("airstrike", "air strike", "shelling", "artillery",
                          "missile", "drone strike", "explosive ordnance", "ied")),
    (tx.ATTACK_ON_CIVILIANS, ("attack on civilians", "massacre", "civilian casualties",
                              "abduction", "civilians killed")),
    (tx.EMERGENCY_MEASURE, ("state of emergency", "curfew", "martial law")),
    (tx.STATE_REPRESSION, ("crackdown", "excessive force", "security forces opened fire")),
    (tx.RIOT, ("riot", "violent demonstration")),
    (tx.PROTEST, ("protest", "demonstration", "strike action")),
    (tx.AID_HUMANITARIAN, ("humanitarian", "displacement", "refugee", "idp",
                           "food security", "flash update", "situation report")),
)


def classify(title: str, themes: list[str] | None = None) -> str:
    text = f"{title} {' '.join(themes or [])}".lower()
    for category, keywords in TITLE_RULES:
        if any(k in text for k in keywords):
            return category
    return tx.OTHER


def _iso_day(value: str) -> date:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).date()


def parse_payload(payload: dict[str, Any]) -> tuple[list[Event], int, list[str]]:
    events: list[Event] = []
    warnings: list[str] = []
    items = payload.get("data", [])
    for item in items:
        f = item.get("fields", {})
        countries = f.get("primary_country") or {}
        iso3 = countries.get("iso3") or ""
        if not iso3:
            continue
        try:
            day = _iso_day((f.get("date") or {}).get("created", ""))
        except (ValueError, AttributeError):
            warnings.append(f"report {item.get('id')} had an unparseable date")
            continue
        title = f.get("title", "")
        themes = [t.get("name", "") for t in (f.get("theme") or [])]
        category = classify(title, themes)
        events.append(Event(
            event_id=str(item.get("id") or stable_id(title, day)),
            day=day, country=to_iso3(iso3), source=NAME, category=category,
            actor=tx.IGO if category == tx.AID_HUMANITARIAN else tx.UNKNOWN,
            target=tx.CIVILIAN,
            # ReliefWeb reports are descriptive, not coded; a flat, mildly
            # conflictual value avoids inventing precision we do not have.
            intensity=-5.0 if category in tx.VIOLENT else 0.0,
            mentions=1, fatalities=0,
            headline=title, url=f.get("url", ""),
        ))
    return events, len(items), warnings


class ReliefWebSource:
    name = NAME
    requires_key = False
    reports_fatalities = False

    def fetch(self, start: date, end: date, limit: int = 1000, **kwargs) -> SourceResult:
        params = {
            "appname": APPNAME,
            "profile": "list",
            "limit": min(limit, 1000),
            "filter[field]": "date.created",
            "filter[value][from]": f"{start.isoformat()}T00:00:00+00:00",
            "filter[value][to]": f"{end.isoformat()}T23:59:59+00:00",
            "fields[include][]": "title",
            "sort[]": "date.created:asc",
        }
        try:
            payload = get_json(API_URL, params)
        except FetchError as exc:
            return SourceResult([], 0, note=f"ReliefWeb unavailable: {exc}",
                                warnings=[str(exc)])
        events, n, warns = parse_payload(payload)
        return SourceResult(events, n, note=f"ReliefWeb reports {start}..{end}",
                            warnings=warns)


register(ReliefWebSource())
