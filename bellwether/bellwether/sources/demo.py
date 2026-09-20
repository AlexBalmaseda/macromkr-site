"""Deterministic synthetic data for three *fictional* countries.

Nothing here refers to a real place, on purpose: a demo database that looked
like real intelligence would be worse than useless. The three profiles exist to
exercise the parts of the model that matter:

* ZZA Arcadia   — quiet and low-volume. Should stay LOW. Tests false positives
                  under thin data.
* ZZB Borduria  — a scripted escalation: unrest spreads, the state responds with
                  force, emergency powers follow, then armed clashes. Should
                  climb *before* the violence, which is the whole point.
* ZZC Carpathia — high volume and genuinely noisy, with large protest spikes
                  that never escalate. Should stay ELEVATED at worst. This is
                  the country that catches an over-eager model.
"""

from __future__ import annotations

import math
import random
from datetime import date, timedelta

from .. import taxonomy as tx
from ..models import Event, stable_id
from .base import SourceResult, register

NAME = "demo"

ADMIN1 = {
    "ZZA": ["Northmarch", "Southvale", "Eastport"],
    "ZZB": ["Zubrowka", "Klow", "Szohod", "Tapiocapolis", "Dbrnouk"],
    "ZZC": ["Ruritania", "Vulgaria", "Pottsylvania", "Latveria"],
}

# Baseline events/day by category for each country in calm conditions.
BASELINE = {
    "ZZA": {tx.PROTEST: 0.4, tx.DIPLOMATIC_COOPERATION: 1.2, tx.VERBAL_CONFLICT: 0.8,
            tx.ARREST_DETENTION: 0.15, tx.MILITARY_MOVEMENT: 0.1, tx.OTHER: 0.6},
    "ZZB": {tx.PROTEST: 1.0, tx.DIPLOMATIC_COOPERATION: 1.5, tx.VERBAL_CONFLICT: 1.8,
            tx.ARREST_DETENTION: 0.4, tx.MILITARY_MOVEMENT: 0.3,
            tx.DIPLOMATIC_HOSTILITY: 0.3, tx.OTHER: 1.2},
    "ZZC": {tx.PROTEST: 4.0, tx.RIOT: 0.7, tx.DIPLOMATIC_COOPERATION: 3.0,
            tx.VERBAL_CONFLICT: 4.0, tx.ARREST_DETENTION: 1.2,
            tx.MILITARY_MOVEMENT: 0.5, tx.DIPLOMATIC_HOSTILITY: 0.8, tx.OTHER: 3.5},
}

# Goldstein-style intensity per category (-10 conflictual .. +10 cooperative).
INTENSITY = {
    tx.PROTEST: -6.5, tx.RIOT: -7.5, tx.STATE_REPRESSION: -8.5,
    tx.ARREST_DETENTION: -5.0, tx.EMERGENCY_MEASURE: -6.0,
    tx.MILITARY_MOVEMENT: -4.0, tx.ARMED_CLASH: -10.0,
    tx.ATTACK_ON_CIVILIANS: -9.5, tx.REMOTE_VIOLENCE: -10.0,
    tx.COUP_MUTINY: -9.0, tx.ELECTORAL_DISPUTE: -4.5,
    tx.DIPLOMATIC_HOSTILITY: -4.0, tx.DIPLOMATIC_COOPERATION: 5.0,
    tx.AID_HUMANITARIAN: 7.0, tx.VERBAL_CONFLICT: -2.0, tx.OTHER: 0.0,
}

ACTORS = {
    tx.PROTEST: (tx.OPPOSITION, tx.STATE_CIVIL),
    tx.RIOT: (tx.OPPOSITION, tx.STATE_SECURITY),
    tx.STATE_REPRESSION: (tx.STATE_SECURITY, tx.OPPOSITION),
    tx.ARREST_DETENTION: (tx.STATE_SECURITY, tx.OPPOSITION),
    tx.EMERGENCY_MEASURE: (tx.STATE_CIVIL, tx.CIVILIAN),
    tx.MILITARY_MOVEMENT: (tx.STATE_SECURITY, tx.UNKNOWN),
    tx.ARMED_CLASH: (tx.STATE_SECURITY, tx.REBEL),
    tx.ATTACK_ON_CIVILIANS: (tx.UNKNOWN_ARMED, tx.CIVILIAN),
    tx.REMOTE_VIOLENCE: (tx.UNKNOWN_ARMED, tx.CIVILIAN),
    tx.COUP_MUTINY: (tx.STATE_SECURITY, tx.STATE_CIVIL),
    tx.ELECTORAL_DISPUTE: (tx.OPPOSITION, tx.STATE_CIVIL),
    tx.DIPLOMATIC_HOSTILITY: (tx.EXTERNAL_STATE, tx.STATE_CIVIL),
    tx.DIPLOMATIC_COOPERATION: (tx.STATE_CIVIL, tx.EXTERNAL_STATE),
    tx.AID_HUMANITARIAN: (tx.IGO, tx.CIVILIAN),
    tx.VERBAL_CONFLICT: (tx.STATE_CIVIL, tx.OPPOSITION),
    tx.OTHER: (tx.UNKNOWN, tx.UNKNOWN),
}

HEADLINE = {
    tx.PROTEST: "Demonstrators gather in {area} over {issue}",
    tx.RIOT: "Clashes between demonstrators and police in {area}",
    tx.STATE_REPRESSION: "Security forces disperse {area} crowd with live fire",
    tx.ARREST_DETENTION: "Opposition figures detained in {area}",
    tx.EMERGENCY_MEASURE: "Government declares curfew across {area}",
    tx.MILITARY_MOVEMENT: "Army units redeploy to {area}",
    tx.ARMED_CLASH: "Armed clashes reported in {area}",
    tx.ATTACK_ON_CIVILIANS: "Civilians attacked in {area} village",
    tx.REMOTE_VIOLENCE: "Explosion strikes {area} district",
    tx.COUP_MUTINY: "Soldiers mutiny at {area} barracks",
    tx.ELECTORAL_DISPUTE: "Opposition rejects {area} vote count",
    tx.DIPLOMATIC_HOSTILITY: "Neighbouring state recalls ambassador over {area} incident",
    tx.DIPLOMATIC_COOPERATION: "Trade delegation meets in {area}",
    tx.AID_HUMANITARIAN: "Relief convoy reaches {area}",
    tx.VERBAL_CONFLICT: "Minister criticises opposition over {issue}",
    tx.OTHER: "Local council meets in {area}",
}
ISSUES = ["fuel prices", "the electoral register", "wage arrears", "land reform",
          "a detained journalist", "water rationing", "a disputed appointment"]


def _poisson(rng: random.Random, lam: float) -> int:
    """Knuth's algorithm; lambdas here are small, so this is plenty fast."""
    if lam <= 0:
        return 0
    limit, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= limit:
            return k
        k += 1


def _ramp(t: float, start: float, full: float) -> float:
    """0 before `start`, rising linearly to 1 at `full`, flat after."""
    if t <= start:
        return 0.0
    if t >= full:
        return 1.0
    return (t - start) / (full - start)


def crisis_multipliers(country: str, days_from_end: int) -> dict[str, float]:
    """The scripted Borduria escalation, expressed as per-category multipliers.

    `days_from_end` counts backwards from the last generated day, so the
    scenario always lands in the same place relative to `as_of`.
    """
    if country != "ZZB":
        return {}
    t = -days_from_end  # -N (past) .. 0 (today)
    mob = _ramp(t, -120, -60)
    rep = _ramp(t, -95, -45)
    inst = _ramp(t, -70, -30)
    viol = _ramp(t, -45, -10)
    return {
        tx.PROTEST: 1 + 6 * mob,
        tx.RIOT: 1 + 10 * mob,
        tx.STATE_REPRESSION: 12 * rep,
        tx.ARREST_DETENTION: 1 + 9 * rep,
        tx.EMERGENCY_MEASURE: 6 * inst,
        tx.ELECTORAL_DISPUTE: 4 * inst,
        tx.MILITARY_MOVEMENT: 1 + 8 * inst,
        tx.DIPLOMATIC_HOSTILITY: 1 + 5 * inst,
        tx.ARMED_CLASH: 7 * viol,
        tx.REMOTE_VIOLENCE: 3 * viol,
        tx.ATTACK_ON_CIVILIANS: 4 * viol,
        tx.DIPLOMATIC_COOPERATION: 1 - 0.6 * inst,
    }


def _carpathia_noise(rng: random.Random, days_from_end: int) -> float:
    """Carpathia gets big, uncorrelated protest spikes that go nowhere."""
    return 5.0 if (days_from_end % 37) in (0, 1, 2) else 1.0


class DemoSource:
    name = NAME
    requires_key = False
    reports_fatalities = True

    def fetch(self, start: date, end: date, seed: int = 7, **kwargs) -> SourceResult:
        rng = random.Random(seed)
        events: list[Event] = []
        span = (end - start).days + 1
        for offset in range(span):
            day = start + timedelta(days=offset)
            days_from_end = (end - day).days
            for country, base in BASELINE.items():
                mult = crisis_multipliers(country, days_from_end)
                noise = _carpathia_noise(rng, days_from_end) if country == "ZZC" else 1.0
                cats = set(base) | set(mult)
                for cat in sorted(cats):
                    lam = base.get(cat, 0.15) * mult.get(cat, 1.0)
                    if cat in (tx.PROTEST, tx.RIOT):
                        lam *= noise
                    n = _poisson(rng, lam)
                    for j in range(n):
                        area = rng.choice(ADMIN1[country])
                        actor, target = ACTORS[cat]
                        fatal = 0
                        if cat in tx.VIOLENT:
                            fatal = _poisson(rng, 2.5)
                        elif cat == tx.STATE_REPRESSION:
                            fatal = _poisson(rng, 0.4)
                        headline = HEADLINE[cat].format(
                            area=area, issue=rng.choice(ISSUES))
                        events.append(Event(
                            event_id=stable_id(country, day, cat, j, seed),
                            day=day, country=country, source=NAME, category=cat,
                            actor=actor, target=target,
                            intensity=INTENSITY[cat] + rng.uniform(-0.5, 0.5),
                            mentions=max(1, _poisson(rng, 6)),
                            fatalities=fatal, admin1=area,
                            headline=headline,
                            url="https://example.invalid/synthetic",
                        ))
        return SourceResult(
            events=events, fetched=len(events),
            note="SYNTHETIC DATA — fictional countries ZZA/ZZB/ZZC, not real reporting.",
        )


register(DemoSource())
