"""Pre-committed decisions: if this happens, we do that.

This is the part of the tool that is actually load-bearing, and it is the direct
countermeasure to the thing that killed people in the 1930s — not ignorance, but
normalcy bias. Families watched each step, judged each one individually
survivable, and kept revising the threshold at which they would leave. Every
revision was locally reasonable. The sequence was fatal.

A tripwire is a sentence you write while calm, in advance, naming a condition
and what you will do when it is met. When it fires, the decision has already
been made: the frightened version of you does not get a vote, because it is the
version least able to weigh an irreversible risk.

Tripwires are stored in the encrypted vault, not the public database, because
what you are watching for reveals as much as who you are.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from typing import Any, Sequence

from . import indicators as ind
from .exposure import HouseholdExposure, Match


@dataclass(frozen=True)
class Condition:
    """A predicate over the household's matched findings.

    Kinds:
      indicator — an indicator reached a severity, at some relevance to us
      count     — N such findings within a rolling window (pattern, not incident)
      any_of / all_of — combinations
    """

    kind: str
    indicator: str = ""
    min_severity: int = ind.SEV_ENACTED
    min_relevance: float = 0.5
    window_days: int = 90
    min_count: int = 1
    conditions: tuple["Condition", ...] = ()

    def describe(self) -> str:
        if self.kind == "indicator":
            rung = ind.get(self.indicator)
            return (f"{rung.name} reaches '{ind.SEVERITY_NAMES[self.min_severity]}' "
                    f"with relevance >= {self.min_relevance:g} to someone here")
        if self.kind == "count":
            rung = ind.get(self.indicator)
            return (f"{self.min_count} or more {rung.name} findings at "
                    f"'{ind.SEVERITY_NAMES[self.min_severity]}' or above "
                    f"within {self.window_days} days")
        joiner = " OR " if self.kind == "any_of" else " AND "
        return "(" + joiner.join(c.describe() for c in self.conditions) + ")"

    def evaluate(self, matches: Sequence[Match], as_of: date) -> tuple[bool, list[Match]]:
        if self.kind == "indicator":
            hits = [m for m in matches
                    if m.indicator == self.indicator
                    and m.severity >= self.min_severity
                    and m.relevance >= self.min_relevance]
            return bool(hits), hits
        if self.kind == "count":
            cutoff = as_of - timedelta(days=self.window_days)
            hits = [m for m in matches
                    if m.indicator == self.indicator
                    and m.severity >= self.min_severity
                    and m.relevance >= self.min_relevance
                    and (m.published is None or m.published >= cutoff)]
            return len(hits) >= self.min_count, hits
        if self.kind in ("any_of", "all_of"):
            results = [c.evaluate(matches, as_of) for c in self.conditions]
            fired = [r for r in results if r[0]]
            hits = [m for r in results for m in r[1]]
            ok = bool(fired) if self.kind == "any_of" else len(fired) == len(results)
            return ok, hits
        raise ValueError(f"Unknown condition kind {self.kind!r}")

    def to_dict(self) -> dict[str, Any]:
        d = {k: v for k, v in asdict(self).items() if k != "conditions"}
        if self.conditions:
            d["conditions"] = [c.to_dict() for c in self.conditions]
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Condition":
        return cls(
            kind=d["kind"], indicator=d.get("indicator", ""),
            min_severity=int(d.get("min_severity", ind.SEV_ENACTED)),
            min_relevance=float(d.get("min_relevance", 0.5)),
            window_days=int(d.get("window_days", 90)),
            min_count=int(d.get("min_count", 1)),
            conditions=tuple(cls.from_dict(c) for c in d.get("conditions", [])),
        )


@dataclass
class Tripwire:
    id: str
    description: str          # what you are watching for, in your own words
    action: str               # what you have already decided to do
    condition: Condition
    lead_time_days: int = 0   # how long `action` takes once started
    armed: bool = True
    fired_on: date | None = None
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id, "description": self.description, "action": self.action,
            "condition": self.condition.to_dict(), "lead_time_days": self.lead_time_days,
            "armed": self.armed,
            "fired_on": self.fired_on.isoformat() if self.fired_on else None,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Tripwire":
        return cls(
            id=d["id"], description=d["description"], action=d["action"],
            condition=Condition.from_dict(d["condition"]),
            lead_time_days=int(d.get("lead_time_days", 0)),
            armed=bool(d.get("armed", True)),
            fired_on=date.fromisoformat(d["fired_on"]) if d.get("fired_on") else None,
            note=d.get("note", ""),
        )


@dataclass
class TripwireStatus:
    tripwire: Tripwire
    fired: bool
    evidence: list[Match] = field(default_factory=list)

    @property
    def state(self) -> str:
        if not self.tripwire.armed:
            return "DISARMED"
        return "FIRED" if self.fired else "holding"


def evaluate(tripwires: Sequence[Tripwire], exposure: HouseholdExposure,
             as_of: date) -> list[TripwireStatus]:
    """Evaluate every tripwire against the household's matched findings."""
    matches = [m for p in exposure.people for m in p.matches]
    out: list[TripwireStatus] = []
    for tw in tripwires:
        if not tw.armed:
            out.append(TripwireStatus(tw, False))
            continue
        fired, evidence = tw.condition.evaluate(matches, as_of)
        out.append(TripwireStatus(tw, fired, _dedupe(evidence)))
    # Fired first, then by how much lead time the action needs — the ones you
    # cannot start late are the ones you need to see first.
    out.sort(key=lambda s: (not s.fired, -s.tripwire.lead_time_days))
    return out


def _dedupe(matches: Sequence[Match], limit: int = 5) -> list[Match]:
    """One entry per underlying document.

    A finding that touches three household members arrives here three times.
    Showing the same headline three times makes a single event look like a
    pattern, which is the one distortion this tool cannot afford.
    """
    best: dict[object, Match] = {}
    for m in matches:
        key = m.finding_id if m.finding_id is not None else (m.title, m.published)
        if key not in best or m.weight > best[key].weight:
            best[key] = m
    return sorted(best.values(), key=lambda m: m.weight, reverse=True)[:limit]


def default_tripwires() -> list[Tripwire]:
    """A starting set, written to be edited rather than adopted.

    These encode the historical lessons as conditions: watch the exit before you
    watch the violence, treat registration as an event rather than paperwork, and
    do not wait for a second example of something irreversible.
    """
    return [
        Tripwire(
            id="exit-window",
            description="Any action making departure harder, costlier or permission-based",
            action="Start the destination paperwork immediately, in full, for every "
                   "member — do not wait to see whether it is enforced",
            condition=Condition("indicator", indicator="exit_restriction",
                                min_severity=ind.SEV_PROPOSED, min_relevance=0.5),
            lead_time_days=240,
            note="Deliberately set to fire at 'proposed'. Exit restriction is the one "
                 "rung where being early costs paperwork and being late costs everything.",
        ),
        Tripwire(
            id="registration",
            description="A registry or mandatory reporting requirement covering someone here",
            action="Confirm every document is current and held physically; move the "
                   "destination application to the front of the queue",
            condition=Condition("indicator", indicator="categorization",
                                min_severity=ind.SEV_ENACTED, min_relevance=0.6),
            lead_time_days=90,
            note="The list precedes the action, by years. It is the earliest reliable rung.",
        ),
        Tripwire(
            id="status-reopened",
            description="Revocation or reopening of a status someone here currently holds",
            action="Treat the status as already gone for planning purposes; consult an "
                   "immigration lawyer this week",
            condition=Condition("indicator", indicator="status_revocation",
                                min_severity=ind.SEV_ENACTED, min_relevance=0.6),
            lead_time_days=120,
        ),
        Tripwire(
            id="process-removed",
            description="Detention or removal without a hearing, reaching our categories",
            action="The most exposed member travels to the destination now; the rest follow",
            condition=Condition("indicator", indicator="due_process",
                                min_severity=ind.SEV_OPERATING, min_relevance=0.6),
            lead_time_days=14,
        ),
        Tripwire(
            id="pattern-not-incident",
            description="A sustained pattern of local enforcement rather than one event",
            action="Move to readiness stage 'position': documents, funds and one member "
                   "already across",
            condition=Condition("count", indicator="local_enforcement",
                                min_severity=ind.SEV_OPERATING, min_relevance=0.5,
                                window_days=60, min_count=3),
            lead_time_days=30,
            note="One raid is news. Three in two months is a policy.",
        ),
        Tripwire(
            id="guardrails-and-violence",
            description="Organised violence against our categories AND courts being defied",
            action="Leave. This combination is the one that historically does not reverse",
            condition=Condition("all_of", conditions=(
                Condition("indicator", indicator="non_state_violence",
                          min_severity=ind.SEV_OPERATING, min_relevance=0.5),
                Condition("indicator", indicator="guardrail_erosion",
                          min_severity=ind.SEV_ENACTED, min_relevance=0.5),
            )),
            lead_time_days=7,
            note="Impunity plus unenforceable court orders is the configuration in which "
                 "non-state violence stops being punished and starts being policy.",
        ),
    ]
