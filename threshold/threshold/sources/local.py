"""Your own observations — the source no API provides.

The `local_enforcement` rung is the one that turns a national trend into a
decision, and it is precisely the one that national data cannot give you. What
happened at the courthouse in your county, what your child's school told
parents, what the clinic stopped asking for, what your neighbour saw: none of
this is in a federal database, and searching for it would announce exactly where
you live.

So you record it yourself. This connector reads a plain file you maintain — JSON
Lines or CSV — and turns it into documents the same rules run over. It never
touches the network.

    {"date": "2026-09-14", "title": "Checkpoint on the county road",
     "summary": "Two vehicles stopped, documents checked.",
     "kind": "operation", "jurisdiction": "USA/TX", "source_note": "seen directly"}

Keep it factual. What you saw, not what you concluded — the rules do the
concluding, and you can always argue with them afterwards.
"""

from __future__ import annotations

import csv
import json
from datetime import date
from pathlib import Path
from typing import Any, Iterable

from ..models import KINDS, KIND_OPERATION, Document, stable_id
from .base import SourceResult, register

NAME = "local"


def _row_to_document(row: dict[str, Any], line: int) -> tuple[Document | None, str]:
    raw_date = str(row.get("date") or row.get("published") or "").strip()
    title = str(row.get("title") or "").strip()
    if not raw_date or not title:
        return None, f"line {line}: needs at least a `date` and a `title`"
    try:
        published = date.fromisoformat(raw_date[:10])
    except ValueError:
        return None, f"line {line}: {raw_date!r} is not a YYYY-MM-DD date"
    kind = str(row.get("kind") or KIND_OPERATION).strip().lower()
    if kind not in KINDS:
        return None, f"line {line}: kind {kind!r} must be one of {', '.join(KINDS)}"
    return Document(
        source=NAME,
        doc_id=str(row.get("id") or stable_id(published, title)),
        published=published, title=title,
        summary=str(row.get("summary") or "").strip(),
        kind=kind, issuer=str(row.get("issuer") or "").strip(),
        url=str(row.get("url") or "").strip(),
        jurisdiction=str(row.get("jurisdiction") or "").strip(),
        raw={"note": str(row.get("source_note") or "")},
    ), ""


def parse_lines(lines: Iterable[str]) -> tuple[list[Document], int, list[str]]:
    docs: list[Document] = []
    warnings: list[str] = []
    seen = 0
    for n, line in enumerate(lines, start=1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        seen += 1
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            warnings.append(f"line {n}: not valid JSON ({exc.msg})")
            continue
        doc, problem = _row_to_document(row, n)
        if doc is None:
            warnings.append(problem)
        else:
            docs.append(doc)
    return docs, seen, warnings


def parse_csv(text: str) -> tuple[list[Document], int, list[str]]:
    docs: list[Document] = []
    warnings: list[str] = []
    reader = csv.DictReader(text.splitlines())
    seen = 0
    for n, row in enumerate(reader, start=2):   # row 1 is the header
        seen += 1
        doc, problem = _row_to_document(row, n)
        if doc is None:
            warnings.append(problem)
        else:
            docs.append(doc)
    return docs, seen, warnings


class LocalSource:
    name = NAME
    requires_key = False
    leaks_query = False          # reads a local file; makes no request at all

    def fetch(self, start: date, end: date, path: str | Path = "observations.jsonl",
              **kwargs) -> SourceResult:
        p = Path(path)
        if not p.exists():
            return SourceResult(
                [], 0,
                note=f"No observations file at {p}. Create one — a line per thing "
                     "you saw — and pass --path. See the docstring for the format.",
                warnings=[f"{p} not found"],
            )
        text = p.read_text(encoding="utf-8")
        if p.suffix.lower() == ".csv":
            docs, seen, warnings = parse_csv(text)
        else:
            docs, seen, warnings = parse_lines(text.splitlines())
        in_range = [d for d in docs if start <= d.published <= end]
        return SourceResult(
            documents=in_range, fetched=seen,
            note=f"{p} ({len(in_range)} of {len(docs)} entries within {start}..{end})",
            warnings=warnings,
        )


register(LocalSource())
