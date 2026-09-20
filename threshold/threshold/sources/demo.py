"""A scripted escalation in a country that does not exist.

Every document here is invented, and the jurisdictions are fictional (ZZA
"Arcadia", ZZB "Brevania"), on purpose. A demo database full of plausible
real-country records would be indistinguishable from an assessment of a real
country, and someone would eventually screenshot it.

The sequence deliberately follows the historical shape rather than a dramatic
one: it opens with paperwork and rhetoric, spends a year on administrative
steps, and only turns violent near the end — by which point the exit rungs have
already fired. If you run `threshold status` against this data, the thing to
notice is *which tripwires fired first, and how long before the violence*.
"""

from __future__ import annotations

from datetime import date, timedelta

from ..models import (
    KIND_ENACTED, KIND_OPERATION, KIND_PROPOSAL, KIND_STATEMENT, Document,
)
from ..profile import (
    ATTR_NATIONAL_ORIGIN, ATTR_RELIGION, STATUS_CITIZEN_BIRTH,
    STATUS_CITIZEN_NATURALIZED, STATUS_PERMANENT_RESIDENT, Household, Person,
    TravelDocument,
)
from .base import SourceResult, register

NAME = "demo"
HOME = "ZZA"
DESTINATION = "ZZB"

# (days before `end`, kind, title, summary, issuer, jurisdiction)
SCRIPT: tuple[tuple[int, str, str, str, str, str], ...] = (
    (540, KIND_PROPOSAL,
     "Bill to establish a central database of foreign nationals",
     "Would require every foreign national to register annually and would "
     "maintain a central database of those registrations.",
     "National Assembly", HOME),
    (500, KIND_STATEMENT,
     "Minister describes migrant arrivals as an infestation",
     "In remarks to party members the minister said the migrant population was "
     "an infestation that had to be dealt with before it spread.",
     "Ministry of the Interior", HOME),
    (455, KIND_ENACTED,
     "Interagency agreement on information sharing of immigration status",
     "Establishes an interagency agreement to share information on the "
     "citizenship status and biometric records of registered residents.",
     "Ministry of the Interior", HOME),
    (400, KIND_ENACTED,
     "Registration requirement for non-citizen residents",
     "All non-citizen residents shall register with the district office. "
     "The Ministry will maintain a central database of registrants.",
     "Ministry of the Interior", HOME),
    (360, KIND_ENACTED,
     "Award of contracts to expand detention capacity",
     "Contract award to construct additional detention facility capacity and "
     "increase detention beds at three regional sites.",
     "Ministry of the Interior", HOME),
    (320, KIND_ENACTED,
     "Delegation of enforcement authority to district police",
     "Memorandum of agreement to deputize state and local law enforcement to "
     "perform the functions of immigration enforcement, including authority to arrest.",
     "Ministry of the Interior", HOME),
    (270, KIND_PROPOSAL,
     "Proposal to terminate humanitarian parole for certain residents",
     "Would terminate humanitarian parole and revoke work authorization for "
     "residents admitted under the 2019 programme.",
     "Ministry of the Interior", HOME),
    (215, KIND_ENACTED,
     "Termination of humanitarian parole and work authorization",
     "Terminates humanitarian parole and rescinds work authorization for all "
     "residents admitted under the programme, effective in 90 days.",
     "Ministry of the Interior", HOME),
    (180, KIND_STATEMENT,
     "Governing party states that naturalized citizens can never be fully loyal",
     "Party leadership said that naturalized citizens of the northern minority "
     "are inherently disloyal and can never be truly of this country.",
     "Governing Party", HOME),
    (150, KIND_PROPOSAL,
     "Bill to preclude judicial review of removal orders",
     "Provides that no court shall have jurisdiction of the courts to review a "
     "removal order, and that such orders are unreviewable.",
     "National Assembly", HOME),
    (120, KIND_ENACTED,
     "Removal of protected status from schools and clinics",
     "Rescinds the policy designating schools, hospitals and places of worship "
     "as sensitive locations where enforcement action may not be conducted.",
     "Ministry of the Interior", HOME),
    (95, KIND_PROPOSAL,
     "Proposed departure levy on emigration of assets",
     "Would impose a levy on the assets of any person on departure, and a fee "
     "for expatriation, set at twenty-five per cent.",
     "Ministry of Finance", HOME),
    (80, KIND_ENACTED,
     "Reduction of the annual resettlement cap",
     "Brevania will reduce the annual immigration levels cap and pause family "
     "reunification sponsorship pending review.",
     "Department of Immigration", DESTINATION),
    (65, KIND_STATEMENT,
     "Ministry says it will not comply with the high court ruling",
     "The ministry said it would proceed regardless of the court order and would "
     "refuse to comply with the injunction issued last week.",
     "Ministry of the Interior", HOME),
    (50, KIND_ENACTED,
     "Programme for the revocation of citizenship obtained by naturalization",
     "Establishes a review leading to revocation of citizenship for persons "
     "whose naturalization is found defective. Dual nationals are within scope.",
     "Ministry of Justice", HOME),
    (45, KIND_OPERATION,
     "Enforcement operation conducted in the eastern district",
     "A targeted enforcement action was carried out at three workplaces; "
     "forty-one people were detained.",
     "District Police", f"{HOME}/East"),
    (30, KIND_ENACTED,
     "Passports of persons under citizenship review to be recalled",
     "The Ministry will revoke or invalidate the passport of any person subject "
     "to citizenship review and will annotate reissued travel documents.",
     "Ministry of Foreign Affairs", HOME),
    (25, KIND_OPERATION,
     "Checkpoint operation conducted on the eastern approach roads",
     "Checkpoints were carried out on approach roads; documents were checked "
     "and eleven people were apprehended.",
     "District Police", f"{HOME}/East"),
    (18, KIND_OPERATION,
     "Armed group patrols reported around places of worship",
     "A militia conducted patrols and was reported to threaten worshippers "
     "outside two buildings in the eastern district.",
     "District Police", f"{HOME}/East"),
    (12, KIND_STATEMENT,
     "Prosecutors declined to prosecute participants in the eastern attack",
     "Charges were dropped against those involved in the assault; the ministry "
     "said the militia had acted out of legitimate frustration.",
     "Ministry of Justice", HOME),
    (6, KIND_OPERATION,
     "Enforcement sweep conducted in the eastern district",
     "An enforcement action was carried out; nineteen people were detained at a "
     "residential address.",
     "District Police", f"{HOME}/East"),
)


def demo_household() -> Household:
    """A mixed-status family in Arcadia, with one member who cannot simply leave."""
    return Household(
        country=HOME, region="East", locality="Eastern District",
        destination=DESTINATION,
        notes="SYNTHETIC — fictional country, fictional family.",
        people=[
            Person(
                label="adult-1", status=STATUS_CITIZEN_BIRTH,
                attributes={ATTR_NATIONAL_ORIGIN: ["zza", "zzb"],
                            ATTR_RELIGION: ["northern"]},
                documents=[TravelDocument("ZZA"), TravelDocument("ZZB")],
                notes="Dual national — has an independent right of entry to the destination.",
            ),
            Person(
                label="adult-2", status=STATUS_CITIZEN_NATURALIZED,
                attributes={ATTR_NATIONAL_ORIGIN: ["other"],
                            ATTR_RELIGION: ["northern"]},
                documents=[TravelDocument("ZZA")],
                notes="Naturalized. In scope of the citizenship review programme.",
            ),
            Person(
                label="adult-3", status=STATUS_PERMANENT_RESIDENT,
                attributes={ATTR_NATIONAL_ORIGIN: ["other"]},
                documents=[TravelDocument("OTH")],
                notes="No right of entry to the destination. The binding constraint.",
            ),
            Person(
                label="child-1", status=STATUS_CITIZEN_BIRTH,
                attributes={ATTR_NATIONAL_ORIGIN: ["zza"], ATTR_RELIGION: ["northern"]},
                documents=[TravelDocument("ZZA")],
                depends_on=["adult-1", "adult-2"],
            ),
        ],
    )


class DemoSource:
    name = NAME
    requires_key = False
    leaks_query = False          # generates locally; makes no request at all

    def fetch(self, start: date, end: date, **kwargs) -> SourceResult:
        docs: list[Document] = []
        for offset, kind, title, summary, issuer, jurisdiction in SCRIPT:
            published = end - timedelta(days=offset)
            if not (start <= published <= end):
                continue
            docs.append(Document(
                source=NAME, doc_id=f"demo-{offset:04d}", published=published,
                title=f"[SYNTHETIC] {title}", summary=summary, kind=kind,
                issuer=issuer, url="https://example.invalid/synthetic",
                jurisdiction=jurisdiction,
            ))
        return SourceResult(
            documents=docs, fetched=len(SCRIPT),
            note="SYNTHETIC DATA — fictional countries ZZA/ZZB. Not real records.",
        )


register(DemoSource())
