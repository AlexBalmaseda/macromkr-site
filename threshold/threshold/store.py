"""Local SQLite storage for *public* records and the findings drawn from them.

Deliberately separate from the vault. This database holds only material that is
already public — government documents and the rule matches against them. The
household profile, the tripwires and the exit plan live encrypted in the vault
and never touch this file, so an unlocked database reveals nothing about who you
are or what you are afraid of.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Iterable

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    uid         TEXT PRIMARY KEY,
    source      TEXT NOT NULL,
    doc_id      TEXT NOT NULL,
    published   TEXT NOT NULL,
    title       TEXT NOT NULL,
    summary     TEXT,
    kind        TEXT,
    issuer      TEXT,
    url         TEXT,
    jurisdiction TEXT,
    raw         TEXT
);
CREATE INDEX IF NOT EXISTS idx_documents_published ON documents (published);

CREATE TABLE IF NOT EXISTS findings (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_uid     TEXT NOT NULL REFERENCES documents(uid),
    indicator   TEXT NOT NULL,
    severity    INTEGER NOT NULL,
    rule_id     TEXT NOT NULL,
    categories  TEXT NOT NULL,     -- JSON list of affected category tokens
    rationale   TEXT NOT NULL,
    state       TEXT NOT NULL DEFAULT 'candidate',  -- candidate|confirmed|dismissed
    reviewed_at TEXT,
    UNIQUE (doc_uid, rule_id)
);
CREATE INDEX IF NOT EXISTS idx_findings_state ON findings (state);
CREATE INDEX IF NOT EXISTS idx_findings_indicator ON findings (indicator);

CREATE TABLE IF NOT EXISTS ingest_log (
    source   TEXT NOT NULL,
    ran_at   TEXT NOT NULL,
    window   TEXT NOT NULL,
    fetched  INTEGER NOT NULL,
    stored   INTEGER NOT NULL,
    note     TEXT
);
"""

CANDIDATE, CONFIRMED, DISMISSED = "candidate", "confirmed", "dismissed"


class Store:
    def __init__(self, path: str | Path = "threshold.db"):
        self.path = str(path)
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    # -- documents ---------------------------------------------------------

    def add_documents(self, docs: Iterable[Any]) -> int:
        rows = [
            (d.uid, d.source, d.doc_id, d.published.isoformat(), d.title, d.summary,
             d.kind, d.issuer, d.url, d.jurisdiction, json.dumps(d.raw or {}))
            for d in docs
        ]
        if not rows:
            return 0
        before = self.conn.total_changes
        self.conn.executemany(
            "INSERT OR IGNORE INTO documents VALUES (?,?,?,?,?,?,?,?,?,?,?)", rows)
        self.conn.commit()
        return self.conn.total_changes - before

    def documents(self, since: date | None = None) -> list[sqlite3.Row]:
        if since:
            cur = self.conn.execute(
                "SELECT * FROM documents WHERE published>=? ORDER BY published DESC",
                (since.isoformat(),))
        else:
            cur = self.conn.execute("SELECT * FROM documents ORDER BY published DESC")
        return cur.fetchall()

    def document(self, uid: str) -> sqlite3.Row | None:
        return self.conn.execute(
            "SELECT * FROM documents WHERE uid=?", (uid,)).fetchone()

    def total_documents(self) -> int:
        return self.conn.execute("SELECT COUNT(*) n FROM documents").fetchone()["n"]

    # -- findings ----------------------------------------------------------

    def add_findings(self, findings: Iterable[Any]) -> int:
        rows = [
            (f.doc_uid, f.indicator, int(f.severity), f.rule_id,
             json.dumps(sorted(f.categories)), f.rationale, CANDIDATE)
            for f in findings
        ]
        if not rows:
            return 0
        before = self.conn.total_changes
        self.conn.executemany(
            "INSERT OR IGNORE INTO findings "
            "(doc_uid,indicator,severity,rule_id,categories,rationale,state) "
            "VALUES (?,?,?,?,?,?,?)", rows)
        self.conn.commit()
        return self.conn.total_changes - before

    def findings(self, state: str | None = None, since: date | None = None,
                 indicator: str | None = None) -> list[dict]:
        sql = ("SELECT f.*, d.title, d.published, d.url, d.issuer, d.source "
               "FROM findings f JOIN documents d ON d.uid=f.doc_uid WHERE 1=1")
        params: list[Any] = []
        if state:
            sql += " AND f.state=?"
            params.append(state)
        if since:
            sql += " AND d.published>=?"
            params.append(since.isoformat())
        if indicator:
            sql += " AND f.indicator=?"
            params.append(indicator)
        sql += " ORDER BY f.severity DESC, d.published DESC"
        out = []
        for r in self.conn.execute(sql, params).fetchall():
            d = dict(r)
            d["categories"] = json.loads(d["categories"])
            d["published"] = date.fromisoformat(d["published"])
            out.append(d)
        return out

    def set_finding_state(self, finding_id: int, state: str) -> bool:
        if state not in (CANDIDATE, CONFIRMED, DISMISSED):
            raise ValueError(f"Unknown state {state!r}")
        cur = self.conn.execute(
            "UPDATE findings SET state=?, reviewed_at=? WHERE id=?",
            (state, datetime.now(timezone.utc).isoformat(timespec="seconds"), finding_id))
        self.conn.commit()
        return cur.rowcount > 0

    def counts_by_state(self) -> dict[str, int]:
        cur = self.conn.execute("SELECT state, COUNT(*) n FROM findings GROUP BY state")
        return {r["state"]: r["n"] for r in cur.fetchall()}

    # -- bookkeeping -------------------------------------------------------

    def log_ingest(self, source: str, window: str, fetched: int, stored: int,
                   note: str = "") -> None:
        self.conn.execute(
            "INSERT INTO ingest_log VALUES (?,?,?,?,?,?)",
            (source, datetime.now(timezone.utc).isoformat(timespec="seconds"),
             window, fetched, stored, note))
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> "Store":
        return self

    def __exit__(self, *exc) -> None:
        self.close()
