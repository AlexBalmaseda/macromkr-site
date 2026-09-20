"""Match findings against a household: who does this actually touch?

The central insight, and the reason a mixed-status household cannot assess
itself by averaging:

**Direction matters.** If an action targets a status *more* protected than
yours, you are already inside it — when citizens are stripped, permanent
residents are long past exposed. That is the Nuremberg Laws pattern: the 1935
reclassification of full citizens told everyone below them that the categories
beneath had already stopped meaning anything. If an action targets a status
*less* protected than yours, it is a precedent rather than a present threat, and
is scored far lower — but not zero, because precedents are exactly what extend.

A household therefore does not get one exposure number. It gets one per person,
and a household-level reading that is driven by whoever is worst placed, because
that is the person the family's timeline actually belongs to.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Iterable, Sequence

from . import indicators as ind
from .profile import STATUS_PROTECTION, Household, Person

UNIVERSAL = "*"

# Relevance weights. These are judgement calls, stated openly so they can be argued
# with, and they are the only place in this project where a number is a value.
REL_DIRECT = 1.00      # names a category this person is in
REL_ABOVE = 0.90       # targets a *more* protected status: you are already inside it
REL_UNIVERSAL = 0.60   # applies to everyone, not aimed at you specifically
REL_AXIS = 0.70        # names your axis generically ("religious", "national origin")
REL_BELOW = 0.35       # targets a *less* protected status: precedent, not yet you
REL_NONE = 0.0


@dataclass(frozen=True)
class Match:
    finding_id: int | None
    indicator: str
    severity: int
    relevance: float
    reason: str
    title: str = ""
    published: date | None = None
    url: str = ""

    @property
    def weight(self) -> float:
        """Severity scaled by how much it is about you, on a 0-4 scale."""
        return self.severity * self.relevance


@dataclass
class PersonExposure:
    label: str
    status: str
    matches: list[Match] = field(default_factory=list)

    def by_indicator(self) -> dict[str, Match]:
        """The single heaviest match per indicator."""
        best: dict[str, Match] = {}
        for m in self.matches:
            current = best.get(m.indicator)
            if current is None or m.weight > current.weight:
                best[m.indicator] = m
        return best

    @property
    def peak(self) -> float:
        return max((m.weight for m in self.matches), default=0.0)

    @property
    def exit_pressure(self) -> float:
        """Heaviest match among the indicators that degrade the ability to leave."""
        return max((m.weight for m in self.matches
                    if m.indicator in ind.EXIT_CRITICAL), default=0.0)


@dataclass
class HouseholdExposure:
    people: list[PersonExposure] = field(default_factory=list)
    unmatched: int = 0        # confirmed findings that touch nobody here

    def by_label(self, label: str) -> PersonExposure:
        for p in self.people:
            if p.label == label:
                return p
        raise KeyError(label)

    @property
    def most_exposed(self) -> PersonExposure | None:
        """Heaviest match; ties go to the least protected member, as above."""
        return max(
            self.people,
            key=lambda p: (p.peak, -STATUS_PROTECTION.get(p.status, 1.0)),
            default=None,
        )

    @property
    def exit_pressure(self) -> float:
        """The household's exit pressure is its worst member's, not its average."""
        return max((p.exit_pressure for p in self.people), default=0.0)

    def indicator_peaks(self) -> dict[str, tuple[float, str]]:
        """Heaviest weight per indicator across the household, and who carries it.

        Ties go to the least protected member. Universal findings weigh the same
        for everyone, so without this the column would name whoever happened to
        be first in the list — usually the safest person in the house, which is
        precisely the wrong name to put next to a warning.
        """
        out: dict[str, tuple[float, str]] = {}
        by_exposure = sorted(self.people,
                             key=lambda p: (STATUS_PROTECTION.get(p.status, 1.0), p.label))
        for person in by_exposure:
            for indicator, match in person.by_indicator().items():
                if indicator not in out or match.weight > out[indicator][0]:
                    out[indicator] = (match.weight, person.label)
        return out


def relevance(category_tokens: Iterable[str], person: Person) -> tuple[float, str]:
    """How much a finding's affected categories are about this person."""
    own = person.categories()
    own_axes = {token.split(":", 1)[0] for token in own}
    best = (REL_NONE, "does not name any category this person is in")

    for token in category_tokens:
        if token == UNIVERSAL:
            candidate = (REL_UNIVERSAL, "applies to everyone, not targeted")
        elif token in own:
            candidate = (REL_DIRECT, f"names this person's category ({token})")
        elif token.endswith(":*") and token.split(":", 1)[0] in own_axes:
            axis = token.split(":", 1)[0]
            candidate = (REL_AXIS, f"names this person's {axis.replace('_', ' ')} generically")
        elif token.startswith("status:"):
            target = token.split(":", 1)[1]
            theirs = STATUS_PROTECTION.get(target)
            mine = person.protection
            if theirs is None:
                continue
            if theirs > mine:
                candidate = (REL_ABOVE,
                             f"targets {target.replace('_', ' ')}, which is more protected "
                             f"than this person — the categories below it are already exposed")
            elif theirs < mine:
                candidate = (REL_BELOW,
                             f"targets {target.replace('_', ' ')}, less protected than this "
                             f"person — precedent rather than present threat")
            else:
                candidate = (REL_DIRECT, f"names this person's status ({target})")
        else:
            continue
        if candidate[0] > best[0]:
            best = candidate
    return best


def assess(household: Household, findings: Sequence[dict],
           min_relevance: float = 0.01) -> HouseholdExposure:
    """Score a household against confirmed findings (rows from `Store.findings`)."""
    people = [PersonExposure(label=p.label, status=p.status) for p in household.people]
    index = {p.label: pe for p, pe in zip(household.people, people)}
    unmatched = 0

    for f in findings:
        touched = False
        for person in household.people:
            score, reason = relevance(f.get("categories", []), person)
            if score < min_relevance:
                continue
            touched = True
            index[person.label].matches.append(Match(
                finding_id=f.get("id"), indicator=f["indicator"],
                severity=int(f["severity"]), relevance=score, reason=reason,
                title=f.get("title", ""), published=f.get("published"),
                url=f.get("url", ""),
            ))
        if not touched:
            unmatched += 1

    return HouseholdExposure(people=people, unmatched=unmatched)


def summarise(exposure: HouseholdExposure) -> str:
    lines: list[str] = []
    peaks = exposure.indicator_peaks()
    for key in ind.KEYS:
        weight, who = peaks.get(key, (0.0, "-"))
        rung = ind.get(key)
        filled = max(0, min(4, int(round(weight))))
        bar = "#" * filled + "." * (4 - filled)
        flag = "EXIT" if rung.exit_critical else "    "
        name = rung.name if len(rung.name) <= 33 else rung.name[:32] + "\u2026"
        lines.append(f"  {name:<34}{bar}  {weight:4.1f}  {flag}  {who}")
    return "\n".join(lines)
