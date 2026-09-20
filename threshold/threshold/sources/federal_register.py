"""Federal Register — where categorization, due process and exit rules appear in writing.

This is the highest-value source for this tool by a wide margin. Executive
orders, proclamations, agency rules and proposed rules are published here
*before* they are applied to anyone, which is exactly the lead time the
escalation ladder is trying to buy. It is free, needs no account, and has a
documented JSON API.

**Privacy:** this connector filters by publication date and nothing else. It
downloads the complete daily issue — typically 100-300 documents — and every
keyword match happens on your machine afterwards. The server learns that
somebody asked for a date range, which is what a library patron looks like.

**Untested against the live API.** This was written from the documented schema;
the sandbox it was built in has no network egress. Field names are handled
defensively and anything unexpected is reported rather than silently dropped,
but verify the first real run against a day you can check by eye.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from ..models import (
    KIND_ENACTED, KIND_OTHER, KIND_PROPOSAL, KIND_STATEMENT, Document,
)
from .base import SourceResult, register
from .http import FetchError, get_json

NAME = "federal_register"
API_URL = "https://www.federalregister.gov/api/v1/documents.json"
PER_PAGE = 1000          # the documented maximum
MAX_PAGES = 40           # a guard against a runaway backfill

FIELDS = ("document_number", "title", "abstract", "type", "publication_date",
          "agencies", "html_url", "action", "president")

# Federal Register `type` values, mapped onto the escalation ladder's notion of
# how far along something is.
TYPE_TO_KIND = {
    "Rule": KIND_ENACTED,
    "Presidential Document": KIND_ENACTED,
    "Proposed Rule": KIND_PROPOSAL,
    "Notice": KIND_OTHER,
    "Uncategorized": KIND_OTHER,
}


def _issuer(entry: dict[str, Any]) -> str:
    agencies = entry.get("agencies") or []
    names = []
    for a in agencies:
        if isinstance(a, dict):
            name = a.get("name") or a.get("raw_name") or ""
        else:
            name = str(a)
        if name:
            names.append(name)
    return "; ".join(names[:3])


def to_document(entry: dict[str, Any]) -> Document | None:
    try:
        published = date.fromisoformat(entry["publication_date"])
    except (KeyError, TypeError, ValueError):
        return None
    doc_id = str(entry.get("document_number") or "").strip()
    title = (entry.get("title") or "").strip()
    if not doc_id or not title:
        return None
    # `action` often carries the operative verb ("Final rule; revocation of ...")
    # that the abstract omits, so both feed the classifier.
    summary = " ".join(
        part for part in ((entry.get("abstract") or "").strip(),
                          (entry.get("action") or "").strip()) if part)
    return Document(
        source=NAME, doc_id=doc_id, published=published, title=title,
        summary=summary,
        kind=TYPE_TO_KIND.get(entry.get("type", ""), KIND_OTHER),
        issuer=_issuer(entry), url=entry.get("html_url", ""),
        jurisdiction="USA",
        raw={"type": entry.get("type", "")},
    )


def parse_payload(payload: dict[str, Any]) -> tuple[list[Document], int, list[str]]:
    results = payload.get("results") or []
    docs: list[Document] = []
    warnings: list[str] = []
    for entry in results:
        doc = to_document(entry)
        if doc is None:
            warnings.append(
                f"skipped a record with no usable date/number/title: "
                f"{str(entry)[:120]}")
            continue
        docs.append(doc)
    return docs, len(results), warnings


class FederalRegisterSource:
    name = NAME
    requires_key = False
    leaks_query = False          # date range only — see sources/base.py

    def fetch(self, start: date, end: date, max_pages: int = MAX_PAGES,
              **kwargs) -> SourceResult:
        documents: list[Document] = []
        warnings: list[str] = []
        fetched = 0
        page = 1

        while page <= max_pages:
            params = [
                ("per_page", str(PER_PAGE)),
                ("page", str(page)),
                ("order", "oldest"),
                ("conditions[publication_date][gte]", start.isoformat()),
                ("conditions[publication_date][lte]", end.isoformat()),
            ]
            params += [("fields[]", f) for f in FIELDS]
            try:
                payload = get_json(API_URL, params)
            except FetchError as exc:
                warnings.append(f"page {page}: {exc}")
                break

            docs, n, warns = parse_payload(payload)
            documents.extend(docs)
            warnings.extend(warns)
            fetched += n

            total_pages = int(payload.get("total_pages") or 1)
            if n == 0 or page >= total_pages:
                break
            page += 1
        else:
            warnings.append(
                f"stopped at the {max_pages}-page guard; narrow the date range "
                "to be sure you have everything")

        return SourceResult(
            documents=documents, fetched=fetched,
            note=f"Federal Register {start}..{end}, complete daily issues "
                 f"(no search terms sent).",
            warnings=warnings,
        )


register(FederalRegisterSource())
