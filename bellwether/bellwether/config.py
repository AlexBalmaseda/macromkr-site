"""Runtime configuration. Defaults live in data/weights.json; anything can be overridden."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

PACKAGE_DATA = Path(__file__).parent / "data"
DEFAULT_WEIGHTS = PACKAGE_DATA / "weights.json"


@dataclass
class Config:
    db_path: str = field(default_factory=lambda: os.environ.get("BELLWETHER_DB", "bellwether.db"))
    window_days: int = 14
    baseline_days: int = 180
    horizon_days: int = 30
    weights_path: Path = DEFAULT_WEIGHTS
    model: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.model:
            self.model = json.loads(Path(self.weights_path).read_text(encoding="utf-8"))

    @classmethod
    def load(cls, weights_path: str | Path | None = None, **overrides) -> "Config":
        kwargs = dict(overrides)
        if weights_path:
            kwargs["weights_path"] = Path(weights_path)
        return cls(**kwargs)

    # Convenience accessors -------------------------------------------------
    @property
    def weights(self) -> dict[str, float]:
        return self.model["weights"]

    @property
    def intercept(self) -> float:
        return float(self.model["intercept"])

    @property
    def bands(self) -> dict[str, float]:
        return {k: v for k, v in self.model["bands"].items() if not k.startswith("_")}

    @property
    def model_version(self) -> str:
        return self.model.get("model_version", "unversioned")

    def save_model(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps(self.model, indent=2) + "\n", encoding="utf-8")
