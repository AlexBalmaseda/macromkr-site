"""SQLite persistence. One file on disk, no server, works the same on Mac and Windows."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path
from typing import Iterable, Iterator

from .models import Event, RiskAssessment

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    uid         TEXT PRIMARY KEY,
    event_id    TEXT NOT NULL,
    day         TEXT NOT NULL,
    country     TEXT NOT NULL,
    source      TEXT NOT NULL,
    category    TEXT NOT NULL,
    actor       TEXT NOT NULL,
    target      TEXT NOT NULL,
    intensity   REAL NOT NULL,
    mentions    INTEGER NOT NULL,
    fatalities  INTEGER NOT NULL,
    admin1      TEXT,
    lat         REAL,
    lon         REAL,
    headline    TEXT,
    url         TEXT
);
CREATE INDEX IF NOT EXISTS idx_events_country_day ON events (country, day);
CREATE INDEX IF NOT EXISTS idx_events_day ON events (day);

CREATE TABLE IF NOT EXISTS assessments (
    country       TEXT NOT NULL,
    as_of         TEXT NOT NULL,
    model_version TEXT NOT NULL,
    probability   REAL NOT NULL,
    band          TEXT NOT NULL,
    payload       TEXT NOT NULL,
    PRIMARY KEY (country, as_of, model_version)
);

CREATE TABLE IF NOT EXISTS ingest_log (
    source     TEXT NOT NULL,
    ran_at     TEXT NOT NULL,
    window     TEXT NOT NULL,
    fetched    INTEGER NOT NULL,
    inserted   INTEGER NOT NULL,
    note       TEXT
);
"""


class Store:
    def __init__(self, path: str | Path = "bellwether.db"):
        self.path = str(path)
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    # -- writes ------------------------------------------------------------

    def add_events(self, events: Iterable[Event]) -> int:
        """Insert events, ignoring ones already stored. Returns rows added."""
        rows = [
            (e.uid, e.event_id, e.day.isoformat(), e.country, e.source, e.category,
             e.actor, e.target, float(e.intensity), int(e.mentions), int(e.fatalities),
             e.admin1, e.lat, e.lon, e.headline, e.url)
            for e in events
        ]
        if not rows:
            return 0
        before = self.conn.total_changes
        self.conn.executemany(
            "INSERT OR IGNORE INTO events VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows
        )
        self.conn.commit()
        return self.conn.total_changes - before

    def save_assessment(self, a: RiskAssessment) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO assessments VALUES (?,?,?,?,?,?)",
            (a.country, a.as_of.isoformat(), a.model_version, a.probability, a.band,
             json.dumps(a.to_dict())),
        )
        self.conn.commit()

    def log_ingest(self, source: str, ran_at: str, window: str,
                   fetched: int, inserted: int, note: str = "") -> None:
        self.conn.execute(
            "INSERT INTO ingest_log VALUES (?,?,?,?,?,?)",
            (source, ran_at, window, fetched, inserted, note),
        )
        self.conn.commit()

    # -- reads -------------------------------------------------------------

    def events_between(self, country: str, start: date, end: date) -> list[Event]:
        """Events in [start, end] inclusive."""
        cur = self.conn.execute(
            "SELECT * FROM events WHERE country=? AND day>=? AND day<=? ORDER BY day",
            (country, start.isoformat(), end.isoformat()),
        )
        return [_row_to_event(r) for r in cur.fetchall()]

    def countries(self, min_events: int = 1) -> list[str]:
        cur = self.conn.execute(
            "SELECT country, COUNT(*) n FROM events GROUP BY country HAVING n>=? "
            "ORDER BY n DESC", (min_events,),
        )
        return [r["country"] for r in cur.fetchall()]

    def sources_for(self, country: str, start: date, end: date) -> list[str]:
        cur = self.conn.execute(
            "SELECT DISTINCT source FROM events WHERE country=? AND day>=? AND day<=?",
            (country, start.isoformat(), end.isoformat()),
        )
        return sorted(r["source"] for r in cur.fetchall())

    def date_range(self) -> tuple[date | None, date | None]:
        cur = self.conn.execute("SELECT MIN(day) a, MAX(day) b FROM events")
        row = cur.fetchone()
        if not row or not row["a"]:
            return None, None
        return date.fromisoformat(row["a"]), date.fromisoformat(row["b"])

    def daily_counts(self, country: str, start: date, end: date) -> dict[date, int]:
        cur = self.conn.execute(
            "SELECT day, COUNT(*) n FROM events WHERE country=? AND day>=? AND day<=? "
            "GROUP BY day", (country, start.isoformat(), end.isoformat()),
        )
        return {date.fromisoformat(r["day"]): r["n"] for r in cur.fetchall()}

    def assessment_history(self, country: str) -> list[dict]:
        cur = self.conn.execute(
            "SELECT payload FROM assessments WHERE country=? ORDER BY as_of", (country,)
        )
        return [json.loads(r["payload"]) for r in cur.fetchall()]

    def total_events(self) -> int:
        return self.conn.execute("SELECT COUNT(*) n FROM events").fetchone()["n"]

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> "Store":
        return self

    def __exit__(self, *exc) -> None:
        self.close()


def _row_to_event(r: sqlite3.Row) -> Event:
    return Event(
        event_id=r["event_id"], day=date.fromisoformat(r["day"]), country=r["country"],
        source=r["source"], category=r["category"], actor=r["actor"], target=r["target"],
        intensity=r["intensity"], mentions=r["mentions"], fatalities=r["fatalities"],
        admin1=r["admin1"], lat=r["lat"], lon=r["lon"],
        headline=r["headline"] or "", url=r["url"] or "",
    )


def day_range(start: date, end: date) -> Iterator[date]:
    d = start
    while d <= end:
        yield d
        d += timedelta(days=1)
