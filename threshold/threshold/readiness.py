"""The lead-time gap: does your exit take longer than you think you have?

This is the arithmetic families avoid doing, and it is the arithmetic that
decides the outcome. A tripwire that fires with three months left, attached to
an action that takes eight, is not a warning system — it is a record of how the
decision was missed.

So Threshold computes two numbers and subtracts them:

  days_to_ready  — the critical path through everything still incomplete, given
                   what depends on what. Real, checkable, yours.
  window_days    — how long you assume departure stays available at the current
                   level of exit pressure. An ASSUMPTION, always labelled as
                   one, set by you and never inferred from the data.

  gap = days_to_ready - window_days

A positive gap means that if your assumption is right, you are already late.
The tool will not tell you your assumption is right. It will only make sure you
have written it down and done the subtraction.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Iterable, Sequence

from . import indicators as ind

# Readiness stages. Each is a state the household can actually be in, not a mood.
STAGE_BASELINE = 0    # documents exist and are current
STAGE_PREPARE = 1     # applications filed, funds reachable, records gathered
STAGE_POSITION = 2    # route tested, one member across, ties that cannot move reduced
STAGE_MOVE = 3        # go

STAGE_NAMES = {
    STAGE_BASELINE: "baseline",
    STAGE_PREPARE: "prepare",
    STAGE_POSITION: "position",
    STAGE_MOVE: "move",
}

# How long departure stays available, by exit-pressure level. USER ASSUMPTIONS.
# The historical anchor for the low end: German Jews had roughly three years
# between the Nuremberg Laws (Sept 1935) and the passport J-stamp (Oct 1938),
# and roughly three years more before emigration was banned outright — but the
# *practical* window closed much earlier for anyone who had not already started,
# because destination countries tightened first. Replace these with your own.
DEFAULT_WINDOW_DAYS: dict[int, int] = {
    0: 1825,   # nothing observed
    1: 730,    # proposed
    2: 365,    # enacted
    3: 120,    # operating
    4: 30,     # closing
}


class PlanError(ValueError):
    pass


@dataclass
class Step:
    """One prerequisite for leaving."""

    id: str
    description: str
    days_required: int
    stage: int = STAGE_PREPARE
    done: bool = False
    depends_on: list[str] = field(default_factory=list)
    owner: str = ""       # household member label, or "" for the whole household
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Step":
        return cls(
            id=d["id"], description=d["description"],
            days_required=int(d.get("days_required", 0)),
            stage=int(d.get("stage", STAGE_PREPARE)), done=bool(d.get("done", False)),
            depends_on=list(d.get("depends_on", [])), owner=d.get("owner", ""),
            note=d.get("note", ""),
        )


@dataclass
class ExitPlan:
    destination: str = ""
    steps: list[Step] = field(default_factory=list)
    window_days: dict[int, int] = field(default_factory=lambda: dict(DEFAULT_WINDOW_DAYS))
    note: str = ""

    def by_id(self, step_id: str) -> Step:
        for s in self.steps:
            if s.id == step_id:
                return s
        raise PlanError(f"No step {step_id!r}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "destination": self.destination,
            "steps": [s.to_dict() for s in self.steps],
            "window_days": {str(k): v for k, v in self.window_days.items()},
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "ExitPlan":
        return cls(
            destination=d.get("destination", ""),
            steps=[Step.from_dict(s) for s in d.get("steps", [])],
            window_days={int(k): int(v)
                         for k, v in (d.get("window_days") or DEFAULT_WINDOW_DAYS).items()},
            note=d.get("note", ""),
        )


@dataclass
class Readiness:
    days_to_ready: int
    critical_path: list[Step]
    window_days: int
    exit_pressure: float
    stage_reached: int
    incomplete: int
    total: int

    @property
    def gap(self) -> int:
        """Positive means your exit takes longer than you assume you have."""
        return self.days_to_ready - self.window_days

    @property
    def behind(self) -> bool:
        return self.gap > 0

    @property
    def owners_on_path(self) -> list[str]:
        return sorted({s.owner for s in self.critical_path if s.owner})


def critical_path(steps: Sequence[Step]) -> tuple[int, list[Step]]:
    """Longest chain of incomplete work through the dependency graph.

    Completed steps contribute no time but still satisfy dependencies, so
    finishing something genuinely shortens the path rather than just
    decorating the checklist.
    """
    index = {s.id: s for s in steps}
    for s in steps:
        for dep in s.depends_on:
            if dep not in index:
                raise PlanError(f"Step {s.id!r} depends on unknown step {dep!r}")

    finish: dict[str, int] = {}
    predecessor: dict[str, str | None] = {}
    visiting: set[str] = set()

    def resolve(step_id: str) -> int:
        if step_id in finish:
            return finish[step_id]
        if step_id in visiting:
            raise PlanError(f"Circular dependency involving step {step_id!r}")
        visiting.add(step_id)
        step = index[step_id]
        best_dep, best_time = None, 0
        for dep in step.depends_on:
            t = resolve(dep)
            if t >= best_time:
                best_dep, best_time = dep, t
        own = 0 if step.done else max(0, step.days_required)
        finish[step_id] = best_time + own
        predecessor[step_id] = best_dep
        visiting.discard(step_id)
        return finish[step_id]

    for s in steps:
        resolve(s.id)

    if not finish:
        return 0, []
    end = max(finish, key=lambda k: (finish[k], k))
    total = finish[end]

    chain: list[Step] = []
    node: str | None = end
    while node is not None:
        chain.append(index[node])
        node = predecessor.get(node)
    chain.reverse()
    # Report only the work actually remaining.
    return total, [s for s in chain if not s.done]


def stage_reached(steps: Sequence[Step]) -> int:
    """Highest stage whose every step is complete."""
    reached = -1
    for stage in (STAGE_BASELINE, STAGE_PREPARE, STAGE_POSITION, STAGE_MOVE):
        in_stage = [s for s in steps if s.stage == stage]
        if in_stage and all(s.done for s in in_stage):
            reached = stage
        else:
            break
    return reached


def assess(plan: ExitPlan, exit_pressure: float) -> Readiness:
    days, path = critical_path(plan.steps)
    level = max(0, min(4, int(round(exit_pressure))))
    window = plan.window_days.get(level, DEFAULT_WINDOW_DAYS[level])
    return Readiness(
        days_to_ready=days, critical_path=path, window_days=window,
        exit_pressure=exit_pressure, stage_reached=stage_reached(plan.steps),
        incomplete=sum(1 for s in plan.steps if not s.done), total=len(plan.steps),
    )


def default_plan(destination: str = "CAN", most_exposed: str = "") -> ExitPlan:
    """A template to edit, not a schedule to trust.

    Every `days_required` here is a PLACEHOLDER. Real processing times depend on
    the specific stream, the country and the month, they change without notice,
    and they are the one input where being wrong defeats the entire exercise.
    Look up the current published times for your actual case and replace them —
    and get an immigration lawyer to tell you which stream you are even in.
    """
    owner = most_exposed or "most-exposed-member"
    return ExitPlan(
        destination=destination,
        note="PLACEHOLDER DURATIONS — replace every one with current published "
             "processing times for your specific case before relying on the gap.",
        steps=[
            Step("passports", "Every member holds a valid passport with 12+ months left",
                 days_required=45, stage=STAGE_BASELINE),
            Step("civil-docs", "Birth certificates, marriage certificate, custody orders "
                 "— originals or certified copies, held physically",
                 days_required=30, stage=STAGE_BASELINE),
            Step("lawyer", "Immigration lawyer engaged; the right stream identified "
                 "for each member",
                 days_required=21, stage=STAGE_BASELINE,
                 note="Do this first. Which stream applies is not something to guess at."),
            Step("eligibility", "Eligibility confirmed for the identified stream",
                 days_required=30, stage=STAGE_PREPARE, depends_on=["lawyer"], owner=owner),
            Step("application", "Destination application filed for the most exposed member",
                 days_required=240, stage=STAGE_PREPARE,
                 depends_on=["eligibility", "civil-docs", "passports"], owner=owner,
                 note="Usually the longest single item, and usually the binding constraint."),
            Step("funds", "Funds reachable from outside the country, in an institution "
                 "with no domestic dependency",
                 days_required=30, stage=STAGE_PREPARE),
            Step("records", "Medical, school, employment and vaccination records copied "
                 "and stored where they can be reached remotely",
                 days_required=21, stage=STAGE_PREPARE),
            Step("income", "Income that survives the move, or savings to cover the gap",
                 days_required=90, stage=STAGE_PREPARE),
            Step("route", "Route tested at least once — the actual crossing, with the "
                 "actual documents",
                 days_required=7, stage=STAGE_POSITION, depends_on=["passports"]),
            Step("housing", "Somewhere to arrive: a lease, a host, or a booking",
                 days_required=30, stage=STAGE_POSITION, depends_on=["funds"]),
            Step("dependents", "Care arrangements for anyone who cannot travel quickly "
                 "— elderly relatives, pets, medical needs",
                 days_required=45, stage=STAGE_POSITION),
            Step("go-bag", "Documents, medication and essentials packed and ready",
                 days_required=2, stage=STAGE_MOVE, depends_on=["civil-docs"]),
        ],
    )


def format_readiness(r: Readiness, plan: ExitPlan) -> str:
    lines = [
        f"Exit readiness ({plan.destination or 'no destination set'})",
        f"  stage reached:  {STAGE_NAMES.get(r.stage_reached, 'none — baseline incomplete')}",
        f"  steps done:     {r.total - r.incomplete}/{r.total}",
        f"  days to ready:  {r.days_to_ready}   (critical path, not the sum)",
        f"  window assumed: {r.window_days} days at exit pressure {r.exit_pressure:.1f}"
        f" — YOUR assumption, not a measurement",
    ]
    if r.behind:
        lines.append(f"  GAP:            +{r.gap} days BEHIND. If your assumption holds, "
                     f"starting today is already too late.")
    else:
        lines.append(f"  margin:         {-r.gap} days of slack.")
    if r.critical_path:
        lines += ["", "  Critical path (shortening anything else changes nothing):"]
        for s in r.critical_path:
            who = f" [{s.owner}]" if s.owner else ""
            lines.append(f"    {s.days_required:>4}d  {s.description}{who}")
    if r.owners_on_path:
        lines += ["", f"  The path runs through: {', '.join(r.owners_on_path)}. "
                      f"The household moves at this person's speed."]
    return "\n".join(lines)
