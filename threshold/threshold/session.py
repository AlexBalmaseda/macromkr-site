"""Ties the encrypted vault and the public store together.

The split is the point: `Store` holds government documents and rule matches,
which are public and boring. `Vault` holds the household, the tripwires and the
exit plan, which are neither. Nothing in this module copies the second into the
first.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Sequence

from . import exposure as exp
from . import readiness as rd
from .classify import RuleSet, classify_all
from .models import Document
from .profile import Household
from .store import CONFIRMED, Store
from .tripwires import Tripwire, TripwireStatus, default_tripwires, evaluate
from .vault import Vault

VAULT_VERSION = 1


@dataclass
class Session:
    household: Household
    tripwires: list[Tripwire] = field(default_factory=list)
    exit_plan: rd.ExitPlan = field(default_factory=rd.ExitPlan)

    # -- vault round-trip --------------------------------------------------

    def to_payload(self) -> dict[str, Any]:
        return {
            "version": VAULT_VERSION,
            "household": self.household.to_dict(),
            "tripwires": [t.to_dict() for t in self.tripwires],
            "exit_plan": self.exit_plan.to_dict(),
        }

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> "Session":
        version = int(payload.get("version", 1))
        if version > VAULT_VERSION:
            raise ValueError(
                f"This vault was written by a newer version of Threshold "
                f"(v{version} > v{VAULT_VERSION}). Upgrade before opening it.")
        return cls(
            household=Household.from_dict(payload.get("household", {})),
            tripwires=[Tripwire.from_dict(t) for t in payload.get("tripwires", [])],
            exit_plan=rd.ExitPlan.from_dict(payload.get("exit_plan", {})),
        )

    def save(self, vault: Vault, passphrase: str) -> Path:
        return vault.save(self.to_payload(), passphrase)

    @classmethod
    def load(cls, vault: Vault, passphrase: str) -> "Session":
        return cls.from_payload(vault.load(passphrase))

    # -- the brief ---------------------------------------------------------

    def assess(self, store: Store, as_of: date) -> "Brief":
        """Everything the household needs to look at, in one object."""
        confirmed = store.findings(state=CONFIRMED)
        exposure = exp.assess(self.household, confirmed)
        statuses = evaluate(self.tripwires, exposure, as_of)
        readiness = rd.assess(self.exit_plan, exposure.exit_pressure)
        return Brief(
            as_of=as_of, household=self.household, exposure=exposure,
            tripwires=statuses, readiness=readiness, exit_plan=self.exit_plan,
            pending_review=len(store.findings(state="candidate")),
        )

    def tripwire(self, tripwire_id: str) -> Tripwire:
        for t in self.tripwires:
            if t.id == tripwire_id:
                return t
        raise KeyError(f"No tripwire {tripwire_id!r}")


@dataclass
class Brief:
    as_of: date
    household: Household
    exposure: exp.HouseholdExposure
    tripwires: list[TripwireStatus]
    readiness: rd.Readiness
    exit_plan: rd.ExitPlan
    pending_review: int = 0

    @property
    def fired(self) -> list[TripwireStatus]:
        return [s for s in self.tripwires if s.fired]

    @property
    def shortest_fired_lead_time(self) -> int | None:
        leads = [s.tripwire.lead_time_days for s in self.fired]
        return min(leads) if leads else None


def ingest(store: Store, source_name: str, start: date, end: date,
           household: Household, ruleset: RuleSet | None = None,
           **kwargs) -> dict[str, Any]:
    """Fetch public records, store them, and run the rules locally."""
    from .sources import get_source

    source = get_source(source_name)
    result = source.fetch(start, end, **kwargs)
    stored = store.add_documents(result.documents)
    findings = classify_all(
        result.documents, ruleset or RuleSet.load(),
        home=household.country, destination=household.destination,
    )
    new_findings = store.add_findings(findings)
    store.log_ingest(source_name, f"{start.isoformat()}..{end.isoformat()}",
                     result.fetched, stored, result.note)
    return {
        "source": source_name,
        "fetched": result.fetched,
        "documents_new": stored,
        "findings_matched": len(findings),
        "findings_new": new_findings,
        "note": result.note,
        "warnings": result.warnings[:10],
        "n_warnings": len(result.warnings),
    }
