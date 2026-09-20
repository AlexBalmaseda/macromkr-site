"""The risk model: a transparent, additive log-odds index.

Deliberately *not* a black box. Every number in the output can be traced to a
weight, a z-score and a set of headlines, because an early-warning score that a
human analyst cannot argue with is a score they will (rightly) ignore.

The functional form is ordinary logistic regression:

    logit(p) = intercept
             + persistence_weight * conflict_persistence
             + Σ  wᵢ · tanh(zᵢ / squash_scale) · reliabilityᵢ

`tanh` bounds each signal's influence, so one freak z-score cannot stampede the
whole index. `conflict_persistence` is kept out of the z-scored block on
purpose: it is the naive "conflict continues" predictor, and separating it lets
`bellwether backtest` measure what the behavioural signals actually add.
"""

from __future__ import annotations

import math
from datetime import date, timedelta
from typing import Sequence

from . import MODEL_VERSION
from . import taxonomy as tx
from .config import Config
from .features import (
    compute_signals_from_events,
    conflict_persistence,
    representative_headlines,
)
from .models import Coverage, Driver, Event, RiskAssessment, SignalValue

CAVEAT = (
    "Indicator, not a forecast. This measures how far current recorded behaviour "
    "has moved from this country's own recent baseline. Probabilities are "
    "uncalibrated unless a backtest on your own data says otherwise; media "
    "coverage gaps, state censorship and source bias all shift these numbers."
)


def sigmoid(x: float) -> float:
    if x >= 0:
        return 1.0 / (1.0 + math.exp(-x))
    e = math.exp(x)
    return e / (1.0 + e)


def logit(p: float) -> float:
    p = min(max(p, 1e-9), 1 - 1e-9)
    return math.log(p / (1 - p))


def score_events(
    events: Sequence[Event],
    country: str,
    as_of: date,
    cfg: Config | None = None,
) -> RiskAssessment:
    """Score one country from an already-loaded event history."""
    cfg = cfg or Config()
    m = cfg.model
    signals = compute_signals_from_events(
        events, as_of, cfg.window_days, cfg.baseline_days
    )
    persistence = conflict_persistence(events, as_of)

    squash = float(m.get("squash_scale", 3.0))
    discount = float(m.get("unreliable_signal_discount", 0.5))
    total = cfg.intercept + float(m["persistence_weight"]) * persistence

    drivers: list[Driver] = []
    for name, sv in signals.items():
        w = float(cfg.weights.get(name, 0.0))
        if w == 0.0:
            continue
        reliability = 1.0 if sv.reliable else discount
        contribution = w * math.tanh(sv.z / squash) * reliability
        total += contribution
        drivers.append(Driver(
            signal=name,
            z=sv.z,
            weight=w,
            contribution=round(contribution, 4),
            direction="raises" if contribution >= 0 else "lowers",
            evidence=representative_headlines(events, name, as_of, cfg.window_days),
        ))

    probability = sigmoid(total)
    drivers.sort(key=lambda d: abs(d.contribution), reverse=True)

    window_start = as_of - timedelta(days=cfg.window_days - 1)
    baseline_start = as_of - timedelta(days=cfg.window_days + cfg.baseline_days - 1)
    in_window = sum(1 for e in events if window_start <= e.day <= as_of)
    in_baseline = sum(1 for e in events if baseline_start <= e.day < window_start)
    cov_cfg = m.get("coverage", {})
    sufficient = (
        in_window >= int(cov_cfg.get("min_events_in_window", 10))
        and in_baseline >= int(cov_cfg.get("min_events_in_baseline", 150))
    )
    coverage = Coverage(
        events_in_window=in_window,
        events_in_baseline=in_baseline,
        sources=sorted({e.source for e in events if window_start <= e.day <= as_of}),
        baseline_days=cfg.baseline_days,
        sufficient=sufficient,
    )

    return RiskAssessment(
        country=country,
        as_of=as_of,
        horizon_days=cfg.horizon_days,
        probability=probability,
        band=band_for(probability, cfg) if sufficient else "INSUFFICIENT_DATA",
        baseline_rate=sigmoid(cfg.intercept),
        drivers=drivers[:5],
        signals=signals,
        coverage=coverage,
        model_version=cfg.model_version or MODEL_VERSION,
        caveat=CAVEAT if sufficient else (
            "INSUFFICIENT DATA: too few events to establish a baseline for this "
            "country. The probability shown is the model prior, not a measurement."
        ),
    )


def band_for(p: float, cfg: Config) -> str:
    b = cfg.bands
    if p >= b.get("SEVERE", 0.5):
        return "SEVERE"
    if p >= b.get("HIGH", 0.25):
        return "HIGH"
    if p >= b.get("ELEVATED", 0.1):
        return "ELEVATED"
    return "LOW"


def score_country(store, country: str, as_of: date, cfg: Config | None = None) -> RiskAssessment:
    """Score one country straight from the store."""
    cfg = cfg or Config()
    # Pull a year of history so `conflict_persistence` has its full lookback.
    history_days = max(365, cfg.window_days + cfg.baseline_days)
    events = store.events_between(country, as_of - timedelta(days=history_days), as_of)
    return score_events(events, country, as_of, cfg)


def explain(a: RiskAssessment) -> str:
    """Human-readable explanation — what a analyst should actually read."""
    lines = [
        f"{a.country}  as of {a.as_of}   {a.band}",
        f"  P(escalation within {a.horizon_days}d) = {a.probability:.1%}"
        f"   ({a.probability / max(a.baseline_rate, 1e-9):.1f}x the model's base rate"
        f" of {a.baseline_rate:.1%})",
        f"  coverage: {a.coverage.events_in_window} events in window,"
        f" {a.coverage.events_in_baseline} in baseline,"
        f" sources: {', '.join(a.coverage.sources) or 'none'}",
        "  top drivers:",
    ]
    for d in a.drivers:
        lines.append(f"    {d.direction:>6} {d.signal:<22} z={d.z:+6.2f}"
                     f"  contribution={d.contribution:+.3f}")
        for ev in d.evidence[:2]:
            lines.append(f"             · {ev}")
    lines.append(f"  {a.caveat}")
    return "\n".join(lines)
