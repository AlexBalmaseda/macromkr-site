"""Core value objects. Everything downstream speaks these types."""

from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass, field
from datetime import date


@dataclass(frozen=True)
class Event:
    """One normalised, geolocated incident from any upstream source."""

    event_id: str          # stable within `source`
    day: date
    country: str           # ISO-3166-1 alpha-3, or "FIPS:XX" when unmapped
    source: str            # "gdelt" | "acled" | "reliefweb" | "demo"
    category: str          # taxonomy.CATEGORIES
    actor: str             # taxonomy.ACTORS — who acted
    target: str            # taxonomy.ACTORS — who it was done to
    intensity: float       # Goldstein-style: -10 most conflictual .. +10 most cooperative
    mentions: int = 1      # media volume; the coverage denominator, not an importance score
    fatalities: int = 0    # 0 when the source does not report deaths (e.g. GDELT)
    admin1: str | None = None
    lat: float | None = None
    lon: float | None = None
    headline: str = ""
    url: str = ""

    @property
    def uid(self) -> str:
        return f"{self.source}:{self.event_id}"

    def to_dict(self) -> dict:
        d = asdict(self)
        d["day"] = self.day.isoformat()
        return d


@dataclass(frozen=True)
class SignalValue:
    """One indicator for one country on one day."""

    name: str
    share: float           # matched events / all events in window (coverage-normalised)
    per_day: float         # matched events / window days (raw volume)
    z: float               # robust z-score of `share` vs the pre-window baseline
    n_events: int          # matched events in the window
    n_baseline_days: int   # baseline days actually available
    reliable: bool         # False when the baseline is too thin to trust `z`


@dataclass(frozen=True)
class Driver:
    """A signal's signed contribution to the risk score, with evidence."""

    signal: str
    z: float
    weight: float
    contribution: float    # in log-odds
    direction: str         # "raises" | "lowers"
    evidence: list[str] = field(default_factory=list)  # representative headlines


@dataclass(frozen=True)
class Coverage:
    """How much data the assessment actually rests on."""

    events_in_window: int
    events_in_baseline: int
    sources: list[str]
    baseline_days: int
    sufficient: bool       # False => treat the probability as decoration, not a number


@dataclass(frozen=True)
class RiskAssessment:
    country: str
    as_of: date
    horizon_days: int
    probability: float     # P(escalation within horizon) — see backtest for what this means
    band: str              # LOW | ELEVATED | HIGH | SEVERE | INSUFFICIENT_DATA
    baseline_rate: float   # the historical base rate this is being compared against
    drivers: list[Driver]
    signals: dict[str, SignalValue]
    coverage: Coverage
    model_version: str
    caveat: str

    def to_dict(self) -> dict:
        return {
            "country": self.country,
            "as_of": self.as_of.isoformat(),
            "horizon_days": self.horizon_days,
            "probability": round(self.probability, 4),
            "band": self.band,
            "baseline_rate": round(self.baseline_rate, 4),
            "drivers": [asdict(d) for d in self.drivers],
            "signals": {k: asdict(v) for k, v in self.signals.items()},
            "coverage": asdict(self.coverage),
            "model_version": self.model_version,
            "caveat": self.caveat,
        }


def stable_id(*parts: object) -> str:
    """Deterministic id for sources that do not supply one."""
    joined = "|".join(str(p) for p in parts)
    return hashlib.sha1(joined.encode("utf-8")).hexdigest()[:16]
