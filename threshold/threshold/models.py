"""Value objects shared across the project."""

from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Any

# Document kinds, ordered by how far along the escalation ladder they sit.
# A bill is a proposal; a final rule is operative; an enforcement report means
# it is already being done to people.
KIND_PROPOSAL = "proposal"        # bill, proposed rule, campaign platform
KIND_STATEMENT = "statement"      # speech, press release, official remarks
KIND_ENACTED = "enacted"          # final rule, executive order, proclamation, statute
KIND_OPERATION = "operation"      # enforcement action, incident, deployment
KIND_OTHER = "other"

KINDS = (KIND_PROPOSAL, KIND_STATEMENT, KIND_ENACTED, KIND_OPERATION, KIND_OTHER)


@dataclass(frozen=True)
class Document:
    """One public record. Never contains anything about the user."""

    source: str
    doc_id: str
    published: date
    title: str
    summary: str = ""
    kind: str = KIND_OTHER
    issuer: str = ""              # agency, chamber, or body
    url: str = ""
    jurisdiction: str = ""        # "USA", "USA/TX", "CAN" — coarse
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def uid(self) -> str:
        return f"{self.source}:{self.doc_id}"

    @property
    def text(self) -> str:
        return f"{self.title}\n{self.summary}"

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["published"] = self.published.isoformat()
        d["uid"] = self.uid
        return d


@dataclass(frozen=True)
class Finding:
    """A rule match against a document. A *candidate*, until a human confirms it."""

    doc_uid: str
    indicator: str
    severity: int
    rule_id: str
    categories: frozenset[str]    # category tokens this appears to affect
    rationale: str                # which phrases matched, in plain language


def stable_id(*parts: object) -> str:
    return hashlib.sha1("|".join(str(p) for p in parts).encode()).hexdigest()[:16]
