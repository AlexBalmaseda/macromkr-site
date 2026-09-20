"""Export scored results as JSON for the dashboard (or any other consumer)."""

from __future__ import annotations

import json
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Sequence

from . import MODEL_VERSION
from .config import Config
from .geo import display_name
from .models import RiskAssessment
from .pipeline import score_history
from .risk import CAVEAT
from .store import Store


def build_payload(
    store: Store,
    cfg: Config,
    assessments: Sequence[RiskAssessment],
    as_of: date,
    history_weeks: int = 12,
    backtest_report: dict | None = None,
) -> dict:
    countries = []
    for a in assessments:
        d = a.to_dict()
        d["name"] = display_name(a.country)
        d["history"] = score_history(store, cfg, a.country, as_of, history_weeks)
        countries.append(d)

    first, last = store.date_range()
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "as_of": as_of.isoformat(),
        "model_version": cfg.model_version or MODEL_VERSION,
        "horizon_days": cfg.horizon_days,
        "window_days": cfg.window_days,
        "baseline_days": cfg.baseline_days,
        "caveat": CAVEAT,
        "data_range": {
            "first": first.isoformat() if first else None,
            "last": last.isoformat() if last else None,
            "total_events": store.total_events(),
        },
        "backtest": backtest_report,
        "countries": countries,
    }


def write(payload: dict, path: str | Path) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return p
