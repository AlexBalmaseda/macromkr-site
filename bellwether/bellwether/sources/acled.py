"""ACLED connector — the fatality-bearing ground truth layer.

ACLED is hand-coded by analysts from local sources, carries reported death
counts, and is the closest thing this field has to a gold standard. It is also
the only source here that requires registration, and its access model has
changed more than once.

**Verify before you rely on this.** ACLED moved from a simple `key`+`email`
query-string scheme to OAuth2 bearer tokens, and the base URL has moved too.
This client supports both and reads whichever credentials you supply, but the
exact endpoint and parameter names should be checked against ACLED's current
API documentation for your account — a 401 or an empty result here almost
always means the auth scheme moved, not that nothing happened.

Licensing matters as much as auth: ACLED is free for academic and humanitarian
use under attribution, and commercial use needs a separate agreement. Read
their terms before shipping anything built on it.
"""

from __future__ import annotations

import os
from datetime import date
from typing import Any

from .. import taxonomy as tx
from ..geo import to_iso3
from ..models import Event
from .base import SourceResult, register
from .http import FetchError, get_json

NAME = "acled"
DEFAULT_BASE_URL = os.environ.get("ACLED_BASE_URL", "https://api.acleddata.com/acled/read")

# ACLED's actor classification, condensed to canonical roles.
INTER_TO_ACTOR = {
    "1": tx.STATE_SECURITY,   # state forces
    "2": tx.REBEL,            # rebel groups
    "3": tx.MILITIA,          # political militias
    "4": tx.MILITIA,          # identity militias
    "5": tx.OPPOSITION,       # rioters
    "6": tx.OPPOSITION,       # protesters
    "7": tx.CIVILIAN,         # civilians
    "8": tx.EXTERNAL_STATE,   # external / other forces
}


def _actor(inter_code: Any) -> str:
    return INTER_TO_ACTOR.get(str(inter_code or "").strip(), tx.UNKNOWN)


def parse_payload(payload: dict[str, Any]) -> tuple[list[Event], int, list[str]]:
    rows = payload.get("data", []) or []
    events: list[Event] = []
    warnings: list[str] = []
    for r in rows:
        try:
            day = date.fromisoformat(str(r["event_date"])[:10])
        except (KeyError, ValueError):
            warnings.append(f"row {r.get('event_id_cnty')} had no usable event_date")
            continue
        category = tx.acled_category(r.get("event_type", ""), r.get("sub_event_type", ""))
        iso3 = r.get("iso3") or r.get("country") or ""
        events.append(Event(
            event_id=str(r.get("event_id_cnty") or r.get("data_id") or day),
            day=day, country=to_iso3(iso3), source=NAME, category=category,
            actor=_actor(r.get("inter1")), target=_actor(r.get("inter2")),
            # ACLED has no Goldstein equivalent; derive a conflictuality value
            # from the canonical category so it sits on the same scale as GDELT.
            intensity=-10.0 if category in tx.VIOLENT else (
                -7.0 if category in (tx.STATE_REPRESSION, tx.RIOT) else -4.0),
            mentions=1,
            fatalities=int(r.get("fatalities") or 0),
            admin1=r.get("admin1") or None,
            lat=float(r["latitude"]) if r.get("latitude") else None,
            lon=float(r["longitude"]) if r.get("longitude") else None,
            headline=(r.get("notes") or "")[:280],
            url=r.get("source", "") or "",
        ))
    return events, len(rows), warnings


class AcledSource:
    name = NAME
    requires_key = True
    reports_fatalities = True

    def fetch(self, start: date, end: date, limit: int = 5000, **kwargs) -> SourceResult:
        token = os.environ.get("ACLED_TOKEN")
        key = os.environ.get("ACLED_KEY")
        email = os.environ.get("ACLED_EMAIL")
        if not token and not (key and email):
            return SourceResult(
                [], 0,
                note="ACLED skipped: set ACLED_TOKEN (OAuth2) or ACLED_KEY + "
                     "ACLED_EMAIL (legacy) in your environment.",
                warnings=["no ACLED credentials configured"],
            )

        params = {
            "event_date": f"{start.isoformat()}|{end.isoformat()}",
            "event_date_where": "BETWEEN",
            "limit": limit,
        }
        headers = {}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        else:
            params["key"] = key
            params["email"] = email

        try:
            payload = get_json(DEFAULT_BASE_URL, params, headers)
        except FetchError as exc:
            return SourceResult(
                [], 0,
                note=f"ACLED request failed: {exc}. If this is a 401/404, check "
                     "ACLED's current API docs — their auth scheme and base URL "
                     "have changed before (override with ACLED_BASE_URL).",
                warnings=[str(exc)],
            )
        events, n, warns = parse_payload(payload)
        return SourceResult(events, n, note=f"ACLED {start}..{end}", warnings=warns)


register(AcledSource())
