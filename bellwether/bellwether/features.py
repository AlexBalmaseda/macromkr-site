"""Turn raw events into comparable signals.

Two corrections do most of the work here, and skipping either is how naive
event-count dashboards end up measuring journalism instead of politics:

1. **Coverage normalisation.** Raw counts track how much the press wrote about a
   country, which moves for reasons that have nothing to do with risk (an
   election, a World Cup, a news cycle). Every signal is therefore a *share* of
   that country's total event volume in the same window, not a raw count.

2. **Self-referential baselines.** Countries differ enormously in their normal
   level of unrest. A signal is scored against *that country's own* recent
   history, using a median/MAD robust z-score, so "unusual for Norway" and
   "unusual for Mali" both mean something. The baseline window deliberately
   stops before the scoring window so a spike cannot inflate its own baseline.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta
from statistics import median
from typing import Callable, Sequence

from . import taxonomy as tx
from .models import Event, SignalValue
from .store import Store

DEFAULT_WINDOW_DAYS = 14
DEFAULT_BASELINE_DAYS = 180

# Shrinkage constant for the share denominator: with very few events in a
# window, `matched/total` is wildly unstable (1 event out of 1 = 1.0). Adding a
# constant to the denominator pulls thin windows toward zero instead.
SHARE_SHRINKAGE = 5.0

MIN_BASELINE_WINDOWS = 30   # below this, z-scores are reported but flagged unreliable
Z_FLOOR, Z_CEILING = -5.0, 10.0


@dataclass(frozen=True)
class SignalDef:
    name: str
    description: str
    categories: frozenset[str] = frozenset()
    actors: frozenset[str] = frozenset()      # empty = any
    kind: str = "share"                       # share | spread | tone | fatality_rate

    def matches(self, e: Event) -> bool:
        if self.categories and e.category not in self.categories:
            return False
        if self.actors and e.actor not in self.actors:
            return False
        return True


SIGNAL_DEFS: tuple[SignalDef, ...] = (
    SignalDef(
        "armed_violence", "Organised lethal violence already occurring",
        categories=frozenset({tx.ARMED_CLASH, tx.ATTACK_ON_CIVILIANS, tx.REMOTE_VIOLENCE}),
    ),
    SignalDef(
        "state_repression", "Coercion of civilians or opposition by state forces",
        categories=frozenset({tx.STATE_REPRESSION, tx.ARREST_DETENTION}),
        actors=frozenset({tx.STATE_SECURITY, tx.STATE_CIVIL}),
    ),
    SignalDef(
        "mass_mobilization", "Protest and riot activity",
        categories=frozenset({tx.PROTEST, tx.RIOT}),
    ),
    SignalDef(
        "mobilization_spread", "Geographic breadth of unrest (distinct sub-national areas)",
        categories=frozenset({tx.PROTEST, tx.RIOT}), kind="spread",
    ),
    SignalDef(
        "security_posture", "Deployments, mobilisation and force-posture signalling",
        categories=frozenset({tx.MILITARY_MOVEMENT}),
    ),
    SignalDef(
        "institutional_stress", "Emergency powers, coup activity, contested elections",
        categories=frozenset({tx.EMERGENCY_MEASURE, tx.COUP_MUTINY, tx.ELECTORAL_DISPUTE}),
    ),
    SignalDef(
        "external_hostility", "Hostile acts and pressure involving foreign states",
        categories=frozenset({tx.DIPLOMATIC_HOSTILITY}),
    ),
    SignalDef(
        "conflictual_tone", "Mean conflictuality of all recorded government behaviour",
        kind="tone",
    ),
    SignalDef(
        "lethality", "Reported fatalities per day (sources that report deaths)",
        kind="fatality_rate",
    ),
)

SIGNALS_BY_NAME = {s.name: s for s in SIGNAL_DEFS}


# --- helpers --------------------------------------------------------------

def _robust_scale(values: Sequence[float], centre: float, n_eff: float) -> float:
    """Scale estimate that survives an all-zero baseline.

    MAD alone collapses to 0 for a signal that is normally absent, which would
    make every first occurrence infinitely surprising. We floor it with the
    sampling noise a share of this size would have at this sample size.
    """
    mad = median([abs(v - centre) for v in values]) if values else 0.0
    sigma_mad = 1.4826 * mad
    p = min(max(centre, 1e-4), 1 - 1e-4)
    sigma_binom = math.sqrt(p * (1 - p) / max(n_eff, 1.0))
    return max(sigma_mad, sigma_binom, 1e-3)


def _clamp_z(z: float) -> float:
    return max(Z_FLOOR, min(Z_CEILING, z))


def _prefix(seq: Sequence[float]) -> list[float]:
    out = [0.0]
    for v in seq:
        out.append(out[-1] + v)
    return out


def _window_sum(prefix: list[float], start_idx: int, end_idx: int) -> float:
    """Sum over the inclusive index range [start_idx, end_idx]."""
    lo = max(0, start_idx)
    hi = min(len(prefix) - 2, end_idx)
    if hi < lo:
        return 0.0
    return prefix[hi + 1] - prefix[lo]


# --- main entry point -----------------------------------------------------

def compute_signals(
    store: Store,
    country: str,
    as_of: date,
    window_days: int = DEFAULT_WINDOW_DAYS,
    baseline_days: int = DEFAULT_BASELINE_DAYS,
) -> dict[str, SignalValue]:
    """Compute every signal for `country` as of `as_of`."""
    history_start = as_of - timedelta(days=window_days + baseline_days - 1)
    events = store.events_between(country, history_start, as_of)
    return compute_signals_from_events(events, as_of, window_days, baseline_days)


def compute_signals_from_events(
    events: Sequence[Event],
    as_of: date,
    window_days: int = DEFAULT_WINDOW_DAYS,
    baseline_days: int = DEFAULT_BASELINE_DAYS,
) -> dict[str, SignalValue]:
    """Pure-function core, so tests and backtests never need a database."""
    n_days = window_days + baseline_days
    history_start = as_of - timedelta(days=n_days - 1)
    idx_of = {history_start + timedelta(days=i): i for i in range(n_days)}

    # Daily aggregates, one pass over the events.
    total = [0.0] * n_days
    matched: dict[str, list[float]] = {s.name: [0.0] * n_days for s in SIGNAL_DEFS}
    areas: dict[str, list[set[str]]] = {
        s.name: [set() for _ in range(n_days)] for s in SIGNAL_DEFS if s.kind == "spread"
    }
    intensity_sum = [0.0] * n_days
    fatalities = [0.0] * n_days

    for e in events:
        i = idx_of.get(e.day)
        if i is None:
            continue
        total[i] += 1
        intensity_sum[i] += e.intensity
        fatalities[i] += e.fatalities
        for s in SIGNAL_DEFS:
            if not s.matches(e):
                continue
            matched[s.name][i] += 1
            if s.kind == "spread":
                areas[s.name][i].add(e.admin1 or "NATIONAL")

    p_total = _prefix(total)
    p_int = _prefix(intensity_sum)
    p_fat = _prefix(fatalities)
    p_matched = {name: _prefix(v) for name, v in matched.items()}

    last = n_days - 1

    def stat_at(sig: SignalDef, end_idx: int) -> float:
        """The signal's value for the window ending at `end_idx` (inclusive)."""
        start_idx = end_idx - window_days + 1
        tot = _window_sum(p_total, start_idx, end_idx)
        if sig.kind == "tone":
            if tot <= 0:
                return 0.0
            # Negate so that "more conflictual" is always "higher".
            return -(_window_sum(p_int, start_idx, end_idx) / tot)
        if sig.kind == "fatality_rate":
            return _window_sum(p_fat, start_idx, end_idx) / window_days
        if sig.kind == "spread":
            seen: set[str] = set()
            for i in range(max(0, start_idx), end_idx + 1):
                seen |= areas[sig.name][i]
            return float(len(seen))
        hits = _window_sum(p_matched[sig.name], start_idx, end_idx)
        return hits / (tot + SHARE_SHRINKAGE)

    # Baseline windows end strictly before the current window begins, so the
    # current spike never contributes to the distribution it is measured against.
    baseline_ends = range(window_days - 1, last - window_days + 1)

    out: dict[str, SignalValue] = {}
    current_volume = _window_sum(p_total, last - window_days + 1, last)
    for sig in SIGNAL_DEFS:
        current = stat_at(sig, last)
        baseline_vals = [stat_at(sig, i) for i in baseline_ends]
        n_base = len(baseline_vals)
        if n_base == 0:
            z = 0.0
        else:
            centre = median(baseline_vals)
            scale = _robust_scale(baseline_vals, centre, current_volume)
            if sig.kind in ("spread", "fatality_rate"):
                # Counts, not shares: MAD-only scaling with a unit floor.
                mad = median([abs(v - centre) for v in baseline_vals])
                scale = max(1.4826 * mad, 1.0)
            z = _clamp_z((current - centre) / scale)

        n_events = int(_window_sum(p_matched[sig.name], last - window_days + 1, last))
        out[sig.name] = SignalValue(
            name=sig.name,
            share=round(current, 6),
            per_day=round(n_events / window_days, 4),
            z=round(z, 3),
            n_events=n_events,
            n_baseline_days=n_base,
            reliable=n_base >= MIN_BASELINE_WINDOWS and current_volume > 0,
        )
    return out


def conflict_persistence(events: Sequence[Event], as_of: date, lookback_days: int = 365) -> float:
    """Fraction of the last `lookback_days` with at least one violent event.

    This is the single strongest predictor of conflict anywhere in the
    literature — conflict is sticky. It is kept separate from the z-scored
    signals precisely so the backtest can measure what the rest of the model
    adds *beyond* it.
    """
    start = as_of - timedelta(days=lookback_days - 1)
    violent_days = {
        e.day for e in events
        if e.category in tx.VIOLENT and start <= e.day <= as_of
    }
    return len(violent_days) / lookback_days


def representative_headlines(events: Sequence[Event], signal: str, as_of: date,
                             window_days: int, limit: int = 3) -> list[str]:
    """The most-reported events that drove a signal, for the evidence trail."""
    sig = SIGNALS_BY_NAME.get(signal)
    if sig is None:
        return []
    start = as_of - timedelta(days=window_days - 1)
    hits = [e for e in events if start <= e.day <= as_of and sig.matches(e) and e.headline]
    if sig.kind == "fatality_rate":
        # A fatality signal's evidence must be events that actually killed people.
        hits = [e for e in hits if e.fatalities > 0]
        hits.sort(key=lambda e: (e.fatalities, e.mentions), reverse=True)
    elif sig.kind == "tone":
        # Tone is an average over everything; show what dragged it down.
        hits.sort(key=lambda e: (e.intensity, -e.mentions))
    else:
        hits.sort(key=lambda e: (e.mentions, e.day), reverse=True)
    seen: set[str] = set()
    out: list[str] = []
    for e in hits:
        key = e.headline.strip().lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(f"{e.day.isoformat()} — {e.headline.strip()}")
        if len(out) >= limit:
            break
    return out
