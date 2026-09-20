"""Rule engine: public documents in, candidate findings out.

Every output of this module is a **candidate**. Nothing here decides anything.
A match means "a rule thinks this document might be a rung on the ladder, go
read it" — and the CLI makes you confirm or dismiss it before it can arm a
tripwire. That gate is not bureaucracy: a keyword engine that could move a
family across a border on its own would be an unsafe design.

Matching keeps precision up by requiring *co-occurrence*. A rule's `all_of` is a
list of OR-groups and every group must contribute a hit, so "passport" alone
matches nothing while "passport" plus "revoke" matches. Severity comes from what
kind of document it is, capped by the rule: the same words score 1 in a bill, 2
in a final rule, 3 in an enforcement report.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Sequence

from . import indicators as ind
from .models import (
    KIND_ENACTED, KIND_OPERATION, KIND_PROPOSAL, KIND_STATEMENT, Document, Finding,
)

DEFAULT_RULES = Path(__file__).parent / "data" / "rules.json"

# How far up the severity scale a document of each kind can carry a rule.
KIND_CEILING: dict[str, int] = {
    KIND_PROPOSAL: ind.SEV_PROPOSED,
    KIND_STATEMENT: ind.SEV_PROPOSED,
    KIND_ENACTED: ind.SEV_ENACTED,
    KIND_OPERATION: ind.SEV_OPERATING,
}
DEFAULT_CEILING = ind.SEV_PROPOSED

UNIVERSAL = "*"


@dataclass(frozen=True)
class Rule:
    id: str
    indicator: str
    max_severity: int
    all_of: tuple[tuple[str, ...], ...]
    affects: tuple[str, ...]
    rationale: str
    none_of: tuple[str, ...] = ()
    jurisdiction_scope: str = "any"     # any | home | destination

    def __post_init__(self) -> None:
        ind.get(self.indicator)          # raises on an unknown indicator
        if not self.all_of:
            raise ValueError(f"Rule {self.id!r} has no match groups.")


@dataclass
class RuleSet:
    rules: list[Rule] = field(default_factory=list)
    category_phrases: dict[str, str] = field(default_factory=dict)

    @classmethod
    def load(cls, path: str | Path | None = None) -> "RuleSet":
        data = json.loads(Path(path or DEFAULT_RULES).read_text(encoding="utf-8"))
        rules = [
            Rule(
                id=r["id"], indicator=r["indicator"],
                max_severity=int(r.get("max_severity", ind.SEV_ENACTED)),
                all_of=tuple(tuple(g) for g in r["all_of"]),
                affects=tuple(r.get("affects", (UNIVERSAL,))),
                rationale=r.get("rationale", ""),
                none_of=tuple(r.get("none_of", ())),
                jurisdiction_scope=r.get("jurisdiction_scope", "any"),
            )
            for r in data["rules"]
        ]
        ids = [r.id for r in rules]
        duplicates = {i for i in ids if ids.count(i) > 1}
        if duplicates:
            raise ValueError(f"Duplicate rule ids: {', '.join(sorted(duplicates))}")
        return cls(rules=rules, category_phrases=data.get("category_phrases", {}))


def _find(haystack: str, needle: str) -> bool:
    """Case-insensitive match on word-ish boundaries.

    Plain `in` would let "alien" match "alienate" and "invasion" match
    "invasive species", which is exactly the noise that makes people stop
    reading a tool like this.
    """
    return re.search(rf"(?<![a-z0-9]){re.escape(needle.lower())}(?![a-z0-9])",
                     haystack) is not None


def matched_phrases(text: str, group: Sequence[str]) -> list[str]:
    lowered = text.lower()
    return [phrase for phrase in group if _find(lowered, phrase)]


def infer_categories(text: str, phrases: dict[str, str]) -> set[str]:
    """Category tokens a document appears to be about, from its own language."""
    lowered = text.lower()
    return {token for phrase, token in phrases.items() if _find(lowered, phrase)}


def severity_for(doc: Document, rule: Rule) -> int:
    return min(rule.max_severity, KIND_CEILING.get(doc.kind, DEFAULT_CEILING))


def apply_rule(doc: Document, rule: Rule, phrases: dict[str, str]) -> Finding | None:
    text = doc.text
    if rule.none_of and matched_phrases(text, rule.none_of):
        return None
    hits: list[str] = []
    for group in rule.all_of:
        group_hits = matched_phrases(text, group)
        if not group_hits:
            return None                  # every group must contribute
        hits.extend(group_hits)

    # A rule scoped to the destination country should not fire on home-country
    # documents, and vice versa. Scope is resolved by the caller via `home`/
    # `destination`; an unset jurisdiction never blocks a match.
    categories = set(rule.affects)
    inferred = infer_categories(text, phrases)
    if inferred:
        # A document that names specific categories is about those categories,
        # so a universal rule narrows to them rather than claiming everyone.
        categories = (categories - {UNIVERSAL}) | inferred if UNIVERSAL in categories \
            else categories | inferred

    severity = severity_for(doc, rule)
    rationale = f"{rule.rationale} Matched: {', '.join(sorted(set(hits))[:6])}."
    return Finding(
        doc_uid=doc.uid, indicator=rule.indicator, severity=severity,
        rule_id=rule.id, categories=frozenset(categories), rationale=rationale,
    )


def classify(doc: Document, ruleset: RuleSet, home: str = "", destination: str = "",
             ) -> list[Finding]:
    """All candidate findings for one document."""
    out: list[Finding] = []
    for rule in ruleset.rules:
        if not _in_scope(doc, rule, home, destination):
            continue
        finding = apply_rule(doc, rule, ruleset.category_phrases)
        if finding is not None:
            out.append(finding)
    return out


def _in_scope(doc: Document, rule: Rule, home: str, destination: str) -> bool:
    if rule.jurisdiction_scope == "any" or not doc.jurisdiction:
        return True
    country = doc.jurisdiction.split("/")[0].upper()
    if rule.jurisdiction_scope == "destination":
        return not destination or country == destination.upper()
    if rule.jurisdiction_scope == "home":
        return not home or country == home.upper()
    return True


def classify_all(docs: Iterable[Document], ruleset: RuleSet | None = None,
                 home: str = "", destination: str = "") -> list[Finding]:
    rs = ruleset or RuleSet.load()
    out: list[Finding] = []
    for doc in docs:
        out.extend(classify(doc, rs, home, destination))
    return out
