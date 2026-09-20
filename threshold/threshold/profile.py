"""Household profile: who is in it, and what makes each person exposed.

Design rules, all of them privacy rules:

* **Pseudonyms by default.** The model never needs a real name. Labels like
  "adult-1" or "the kids" work identically. `threshold init` says so out loud.
* **Attributes, not identity.** What matters is which administrative categories a
  person falls into, because that is what a state acts on. Nothing here records
  who someone *is* beyond that.
* **Coarse location.** County or metro is enough for proximity matching. Street
  addresses are never asked for and have no field to go in.
* **Everything in this module is encrypted at rest** (see `vault.py`) and never
  transmitted anywhere by any code path in this project.

Attributes are drawn from the axes states have historically used to sort people.
Listing them is not an endorsement of the sorting; it is what makes the matching
work, and a household cannot assess its own exposure without naming it.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Any, Final

# --- Legal status ---------------------------------------------------------
# Ordered roughly from most to least protected *under ordinary conditions*.
# The whole point of `status_revocation` is that this order is not permanent.
STATUS_CITIZEN_BIRTH: Final = "citizen_birth"
STATUS_CITIZEN_NATURALIZED: Final = "citizen_naturalized"
STATUS_PERMANENT_RESIDENT: Final = "permanent_resident"
STATUS_VISA_HOLDER: Final = "visa_holder"
STATUS_PROTECTED_TEMPORARY: Final = "protected_temporary"   # TPS, parole, DACA-like
STATUS_ASYLUM_PENDING: Final = "asylum_pending"
STATUS_UNDOCUMENTED: Final = "undocumented"
STATUS_STATELESS: Final = "stateless"

STATUSES: Final = (
    STATUS_CITIZEN_BIRTH, STATUS_CITIZEN_NATURALIZED, STATUS_PERMANENT_RESIDENT,
    STATUS_VISA_HOLDER, STATUS_PROTECTED_TEMPORARY, STATUS_ASYLUM_PENDING,
    STATUS_UNDOCUMENTED, STATUS_STATELESS,
)

# How much ordinary legal protection each status confers, 0 (none) to 1 (most).
# Used only to rank who in a household is most exposed.
STATUS_PROTECTION: Final[dict[str, float]] = {
    STATUS_CITIZEN_BIRTH: 1.00,
    STATUS_CITIZEN_NATURALIZED: 0.85,   # naturalisation has historically been reopened
    STATUS_PERMANENT_RESIDENT: 0.60,
    STATUS_VISA_HOLDER: 0.40,
    STATUS_PROTECTED_TEMPORARY: 0.30,   # protection that is explicitly revocable
    STATUS_ASYLUM_PENDING: 0.20,
    STATUS_UNDOCUMENTED: 0.05,
    STATUS_STATELESS: 0.00,
}

# --- Other exposure axes --------------------------------------------------
ATTR_NATIONAL_ORIGIN: Final = "national_origin"
ATTR_ETHNICITY: Final = "ethnicity"
ATTR_RELIGION: Final = "religion"
ATTR_LANGUAGE: Final = "language"
ATTR_POLITICAL: Final = "political_activity"   # organiser, journalist, union, NGO, party
ATTR_PROFESSION: Final = "profession"          # civil servant, academic, lawyer, clinician
ATTR_LGBTQ: Final = "lgbtq"
ATTR_DISABILITY: Final = "disability"
ATTR_PRIOR_CONTACT: Final = "prior_system_contact"  # any immigration/criminal record
ATTR_PUBLIC_PROFILE: Final = "public_profile"       # named publicly, visible online

ATTRIBUTE_AXES: Final = (
    ATTR_NATIONAL_ORIGIN, ATTR_ETHNICITY, ATTR_RELIGION, ATTR_LANGUAGE,
    ATTR_POLITICAL, ATTR_PROFESSION, ATTR_LGBTQ, ATTR_DISABILITY,
    ATTR_PRIOR_CONTACT, ATTR_PUBLIC_PROFILE,
)

# Axes that historically raise exposure regardless of legal status, because they
# are visible or recorded and cannot be changed in a hurry.
IMMUTABLE_AXES: Final = frozenset({
    ATTR_NATIONAL_ORIGIN, ATTR_ETHNICITY, ATTR_RELIGION, ATTR_LGBTQ, ATTR_DISABILITY,
})


@dataclass
class TravelDocument:
    """A document that might let someone cross a border."""

    country: str                     # ISO-3 of the issuing country
    kind: str = "passport"           # passport | residence_card | citizenship_certificate
    expires: date | None = None
    in_hand: bool = True             # physically held, not "we could apply for it"

    def usable_on(self, day: date) -> bool:
        if not self.in_hand:
            return False
        return self.expires is None or self.expires > day

    def months_of_validity(self, day: date) -> int | None:
        if self.expires is None:
            return None
        return max(0, (self.expires - day).days) // 30


@dataclass
class Person:
    """One household member. `label` should be a pseudonym."""

    label: str
    status: str = STATUS_CITIZEN_BIRTH
    attributes: dict[str, list[str]] = field(default_factory=dict)
    documents: list[TravelDocument] = field(default_factory=list)
    depends_on: list[str] = field(default_factory=list)  # labels of carers/guardians
    notes: str = ""

    def __post_init__(self) -> None:
        if self.status not in STATUS_PROTECTION:
            raise ValueError(
                f"Unknown status {self.status!r}. Known: {', '.join(STATUSES)}")
        for axis in self.attributes:
            if axis not in ATTRIBUTE_AXES:
                raise ValueError(
                    f"Unknown attribute axis {axis!r}. Known: {', '.join(ATTRIBUTE_AXES)}")

    # -- exposure ----------------------------------------------------------

    @property
    def protection(self) -> float:
        return STATUS_PROTECTION[self.status]

    def categories(self) -> set[str]:
        """Every administrative category this person belongs to, as flat tokens.

        Tokens are lowercased `axis:value` pairs plus the bare status, which is
        what the classifier matches findings against.
        """
        out = {f"status:{self.status}"}
        for axis, values in self.attributes.items():
            for value in values:
                out.add(f"{axis}:{str(value).strip().lower()}")
        return out

    def exit_options(self, day: date) -> list[str]:
        """Countries this person could actually enter *today*, document in hand."""
        return sorted({d.country for d in self.documents if d.usable_on(day)})

    def has_exit_option(self, day: date) -> bool:
        return bool(self.exit_options(day))

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["documents"] = [
            {**asdict(doc), "expires": doc.expires.isoformat() if doc.expires else None}
            for doc in self.documents
        ]
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Person":
        docs = [
            TravelDocument(
                country=doc["country"], kind=doc.get("kind", "passport"),
                expires=date.fromisoformat(doc["expires"]) if doc.get("expires") else None,
                in_hand=doc.get("in_hand", True),
            )
            for doc in d.get("documents", [])
        ]
        return cls(
            label=d["label"], status=d.get("status", STATUS_CITIZEN_BIRTH),
            attributes={k: list(v) for k, v in (d.get("attributes") or {}).items()},
            documents=docs, depends_on=list(d.get("depends_on", [])),
            notes=d.get("notes", ""),
        )


@dataclass
class Household:
    """The unit that actually makes the decision.

    A household moves at the speed of its most constrained member. Modelling it
    any other way produces the specific failure this tool exists to prevent: the
    protected members reassure themselves using their own exposure, and the
    household discovers the real constraint at the border.
    """

    people: list[Person] = field(default_factory=list)
    country: str = "USA"
    region: str = ""          # state or province
    locality: str = ""        # county or metro — never a street address
    destination: str = ""     # ISO-3 of the intended destination, if any
    notes: str = ""

    # -- composition -------------------------------------------------------

    def by_label(self, label: str) -> Person:
        for p in self.people:
            if p.label == label:
                return p
        raise KeyError(f"No household member labelled {label!r}")

    @property
    def is_mixed_status(self) -> bool:
        return len({p.status for p in self.people}) > 1

    def categories(self) -> set[str]:
        out: set[str] = set()
        for p in self.people:
            out |= p.categories()
        return out

    def most_exposed(self) -> Person | None:
        """The member whose status confers the least protection."""
        if not self.people:
            return None
        return min(self.people, key=lambda p: (p.protection, p.label))

    def without_exit_option(self, day: date) -> list[Person]:
        """Members who could not leave today even if the decision were made now."""
        return [p for p in self.people if not p.has_exit_option(day)]

    def shared_destinations(self, day: date) -> list[str]:
        """Countries *every* member could enter today. Usually empty, which is the point."""
        if not self.people:
            return []
        common: set[str] | None = None
        for p in self.people:
            options = set(p.exit_options(day))
            common = options if common is None else (common & options)
        return sorted(common or set())

    def expiring_documents(self, day: date, within_months: int = 12) -> list[tuple[str, TravelDocument]]:
        out = []
        for p in self.people:
            for doc in p.documents:
                months = doc.months_of_validity(day)
                if months is not None and months <= within_months:
                    out.append((p.label, doc))
        return sorted(out, key=lambda t: (t[1].months_of_validity(day) or 0))

    # -- serialisation -----------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        return {
            "people": [p.to_dict() for p in self.people],
            "country": self.country, "region": self.region, "locality": self.locality,
            "destination": self.destination, "notes": self.notes,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Household":
        return cls(
            people=[Person.from_dict(p) for p in d.get("people", [])],
            country=d.get("country", "USA"), region=d.get("region", ""),
            locality=d.get("locality", ""), destination=d.get("destination", ""),
            notes=d.get("notes", ""),
        )


def example_household() -> Household:
    """The shape this tool was built around: mixed status, one usable exit option.

    Deliberately generic — no real names, no real address. Used by `threshold
    demo` and as the starting template for `threshold init`.
    """
    return Household(
        country="USA", region="", locality="", destination="CAN",
        people=[
            Person(
                label="adult-1",
                status=STATUS_CITIZEN_BIRTH,
                attributes={ATTR_NATIONAL_ORIGIN: ["usa", "canada"]},
                documents=[TravelDocument("USA"), TravelDocument("CAN")],
                notes="Dual national. Has an independent right of entry to the destination.",
            ),
            Person(
                label="adult-2",
                status=STATUS_PERMANENT_RESIDENT,
                attributes={ATTR_NATIONAL_ORIGIN: ["other"]},
                documents=[TravelDocument("OTH")],
                notes="No right of entry to the destination. This is the binding constraint.",
            ),
            Person(
                label="child-1",
                status=STATUS_CITIZEN_BIRTH,
                attributes={ATTR_NATIONAL_ORIGIN: ["usa"]},
                documents=[TravelDocument("USA")],
                depends_on=["adult-1", "adult-2"],
            ),
        ],
    )
