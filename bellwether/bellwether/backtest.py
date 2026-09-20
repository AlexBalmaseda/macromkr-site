"""Walk-forward evaluation.

This module exists because the failure mode of every conflict-prediction
project is the same: a dashboard that looks authoritative and has never been
scored against what actually happened. A risk number without a backtest is
decoration.

Three predictors are always evaluated side by side:

* ``base_rate``   — always predict the historical average. Embarrassingly hard
                    to beat on Brier score when events are rare.
* ``persistence`` — predict from "has this country been violent lately?" alone.
                    Conflict is extremely autocorrelated, so this is the real
                    bar. A model that does not beat persistence has learned
                    nothing about escalation, only about which countries are
                    already at war.
* ``model``       — the full behavioural index.

If ``model`` does not beat ``persistence``, the honest report is that the extra
signals are not earning their keep — and this module will say so.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Sequence

from . import taxonomy as tx
from .config import Config
from .features import conflict_persistence
from .models import Event
from .risk import score_events, sigmoid
from .store import Store


@dataclass(frozen=True)
class LabelSpec:
    """What counts as 'escalation' in the horizon window.

    The default asks for *both* a meaningful absolute jump and a relative one,
    so a country that always has three clashes a week is not labelled every
    single day, and a normally-peaceful country is not labelled for one riot.
    """

    horizon_days: int = 30
    min_violent_events: int = 5          # absolute floor
    escalation_factor: float = 2.0       # times the trailing rate
    trailing_days: int = 180

    def label(self, events: Sequence[Event], as_of: date) -> int | None:
        """1 = escalation, 0 = none, None = not enough future data to judge."""
        horizon_end = as_of + timedelta(days=self.horizon_days)
        observed_end = max((e.day for e in events), default=None)
        if observed_end is None or observed_end < horizon_end:
            return None
        future = [e for e in events
                  if as_of < e.day <= horizon_end and e.category in tx.VIOLENT]
        trailing_start = as_of - timedelta(days=self.trailing_days - 1)
        trailing = [e for e in events
                    if trailing_start <= e.day <= as_of and e.category in tx.VIOLENT]
        expected = len(trailing) / self.trailing_days * self.horizon_days
        hit = (len(future) >= self.min_violent_events
               and len(future) >= self.escalation_factor * max(expected, 0.5))
        return 1 if hit else 0


@dataclass
class Prediction:
    country: str
    as_of: date
    label: int
    model: float
    persistence: float


@dataclass
class Metrics:
    name: str
    n: int
    base_rate: float
    brier: float
    log_loss: float
    auc: float | None
    brier_skill: float          # vs. always predicting the base rate
    reliability: list[dict] = field(default_factory=list)


def brier(preds: Sequence[float], labels: Sequence[int]) -> float:
    return sum((p - y) ** 2 for p, y in zip(preds, labels)) / len(preds)


def log_loss(preds: Sequence[float], labels: Sequence[int], eps: float = 1e-9) -> float:
    total = 0.0
    for p, y in zip(preds, labels):
        p = min(max(p, eps), 1 - eps)
        total -= y * math.log(p) + (1 - y) * math.log(1 - p)
    return total / len(preds)


def auc(preds: Sequence[float], labels: Sequence[int]) -> float | None:
    """Mann-Whitney U / ROC AUC, with proper handling of tied scores."""
    pos = [p for p, y in zip(preds, labels) if y == 1]
    neg = [p for p, y in zip(preds, labels) if y == 0]
    if not pos or not neg:
        return None  # undefined when one class never occurs
    order = sorted(range(len(preds)), key=lambda i: preds[i])
    ranks = [0.0] * len(preds)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and preds[order[j + 1]] == preds[order[i]]:
            j += 1
        avg_rank = (i + j) / 2 + 1  # 1-based, averaged across the tie group
        for k in range(i, j + 1):
            ranks[order[k]] = avg_rank
        i = j + 1
    rank_sum_pos = sum(r for r, y in zip(ranks, labels) if y == 1)
    n_pos, n_neg = len(pos), len(neg)
    return (rank_sum_pos - n_pos * (n_pos + 1) / 2) / (n_pos * n_neg)


def reliability_table(preds: Sequence[float], labels: Sequence[int],
                      bins: int = 5) -> list[dict]:
    """Predicted vs. observed frequency — does 30% actually mean 30%?"""
    table = []
    for b in range(bins):
        lo, hi = b / bins, (b + 1) / bins
        idx = [i for i, p in enumerate(preds)
               if (p >= lo and p < hi) or (b == bins - 1 and p == 1.0)]
        if not idx:
            table.append({"bin": f"{lo:.0%}-{hi:.0%}", "n": 0,
                          "mean_predicted": None, "observed": None})
            continue
        table.append({
            "bin": f"{lo:.0%}-{hi:.0%}",
            "n": len(idx),
            "mean_predicted": round(sum(preds[i] for i in idx) / len(idx), 4),
            "observed": round(sum(labels[i] for i in idx) / len(idx), 4),
        })
    return table


def evaluate(name: str, preds: Sequence[float], labels: Sequence[int]) -> Metrics:
    rate = sum(labels) / len(labels)
    b = brier(preds, labels)
    b_ref = brier([rate] * len(labels), labels)
    return Metrics(
        name=name, n=len(preds), base_rate=round(rate, 4),
        brier=round(b, 5), log_loss=round(log_loss(preds, labels), 5),
        auc=round(auc(preds, labels), 4) if auc(preds, labels) is not None else None,
        brier_skill=round(1 - b / b_ref, 4) if b_ref > 0 else 0.0,
        reliability=reliability_table(preds, labels),
    )


def collect_predictions(
    store: Store,
    countries: Sequence[str],
    start: date,
    end: date,
    cfg: Config,
    spec: LabelSpec,
    step_days: int = 7,
) -> list[Prediction]:
    """Walk forward through time, scoring each country with past data only."""
    out: list[Prediction] = []
    for country in countries:
        all_events = store.events_between(country, date(1900, 1, 1), date(2999, 1, 1))
        if not all_events:
            continue
        as_of = start
        while as_of <= end:
            y = spec.label(all_events, as_of)
            if y is None:
                break  # no future data left for this or any later date
            past = [e for e in all_events if e.day <= as_of]
            if past:
                assessment = score_events(past, country, as_of, cfg)
                out.append(Prediction(
                    country=country, as_of=as_of, label=y,
                    model=assessment.probability,
                    persistence=conflict_persistence(past, as_of),
                ))
            as_of += timedelta(days=step_days)
    return out


def run(
    store: Store,
    countries: Sequence[str],
    start: date,
    end: date,
    cfg: Config | None = None,
    spec: LabelSpec | None = None,
    step_days: int = 7,
) -> dict:
    cfg = cfg or Config()
    spec = spec or LabelSpec(horizon_days=cfg.horizon_days)
    preds = collect_predictions(store, countries, start, end, cfg, spec, step_days)
    if not preds:
        return {"error": "No scoreable country-days. Widen the date range or "
                         "ingest more history (you need at least "
                         f"{cfg.window_days + cfg.baseline_days} days before "
                         f"`start`, plus {spec.horizon_days} days after `end`)."}

    labels = [p.label for p in preds]
    rate = sum(labels) / len(labels)
    results = {
        "model": evaluate("model", [p.model for p in preds], labels),
        "persistence": evaluate("persistence", [p.persistence for p in preds], labels),
        "base_rate": evaluate("base_rate", [rate] * len(labels), labels),
    }

    beats_persistence = results["model"].brier < results["persistence"].brier
    beats_base = results["model"].brier < results["base_rate"].brier
    if beats_persistence and beats_base:
        verdict = ("The behavioural signals add real information beyond "
                   "'this country was already violent'.")
    elif beats_base:
        verdict = ("The model beats the base rate but NOT persistence. It is "
                   "mostly re-detecting existing conflict, not anticipating new "
                   "escalation. Do not present it as an early-warning system.")
    else:
        verdict = ("The model does not beat simply predicting the average. "
                   "Treat every probability it produces as unusable until the "
                   "weights are refit or the label definition is revisited.")

    return {
        "window": {"start": start.isoformat(), "end": end.isoformat(),
                   "step_days": step_days},
        "label": {"horizon_days": spec.horizon_days,
                  "min_violent_events": spec.min_violent_events,
                  "escalation_factor": spec.escalation_factor},
        "n_country_days": len(preds),
        "n_countries": len({p.country for p in preds}),
        "observed_event_rate": round(rate, 4),
        "metrics": {k: v.__dict__ for k, v in results.items()},
        "verdict": verdict,
    }


def format_report(report: dict) -> str:
    if "error" in report:
        return f"Backtest could not run: {report['error']}"
    lines = [
        f"Backtest {report['window']['start']} .. {report['window']['end']}"
        f"  (step {report['window']['step_days']}d)",
        f"  {report['n_country_days']} country-days across "
        f"{report['n_countries']} countries; "
        f"escalation occurred in {report['observed_event_rate']:.1%} of them",
        "",
        f"  {'predictor':<14}{'Brier':>9}{'LogLoss':>10}{'AUC':>8}{'BrierSkill':>12}",
    ]
    for name in ("model", "persistence", "base_rate"):
        m = report["metrics"][name]
        a = f"{m['auc']:.3f}" if m["auc"] is not None else "n/a"
        lines.append(f"  {name:<14}{m['brier']:>9.5f}{m['log_loss']:>10.5f}"
                     f"{a:>8}{m['brier_skill']:>12.4f}")
    lines += ["", "  Calibration (model):",
              f"    {'bin':<12}{'n':>6}{'predicted':>12}{'observed':>11}"]
    for row in report["metrics"]["model"]["reliability"]:
        if not row["n"]:
            continue
        lines.append(f"    {row['bin']:<12}{row['n']:>6}"
                     f"{row['mean_predicted']:>12.3f}{row['observed']:>11.3f}")
    lines += ["", f"  VERDICT: {report['verdict']}"]
    return "\n".join(lines)
