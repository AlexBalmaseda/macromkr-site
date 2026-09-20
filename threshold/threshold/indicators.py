"""The escalation ladder: what to watch, and why each rung is on the list.

Every indicator here earns its place by having preceded mass persecution in a
documented historical case, early enough that people who acted on it survived.
The ordering is deliberate. Violence is at the bottom of this file, not the top,
because by the time violence is the signal, the signal is no longer useful.

Scholarly grounding: Gregory Stanton's stages of genocide (Genocide Watch),
Barbara Harff's 2003 risk model for genocide and politicide onset, and the
USHMM/Dartmouth Early Warning Project. Where a rung cites a historical event,
the citation is to a specific, checkable law, decree or decision — not a vibe.

A NOTE ON WHAT THIS FILE IS NOT: these are structural categories describing how
states and movements have historically organised persecution. Nothing here
asserts anything about any present-day government. What the indicators read is
whatever public records you ingest.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Final

# --- Severity ------------------------------------------------------------
# 0 is not "safe", it is "not observed in what you have ingested".
SEV_NONE: Final = 0
SEV_PROPOSED: Final = 1      # floated, drafted, introduced, campaigned on
SEV_ENACTED: Final = 2       # law, rule, executive order — legally operative
SEV_OPERATING: Final = 3     # being applied to real people, at scale
SEV_IRREVERSIBLE: Final = 4  # the option it forecloses is now effectively gone

SEVERITY_NAMES: Final = {
    SEV_NONE: "not observed",
    SEV_PROPOSED: "proposed",
    SEV_ENACTED: "enacted",
    SEV_OPERATING: "operating",
    SEV_IRREVERSIBLE: "closing",
}


@dataclass(frozen=True)
class Indicator:
    key: str
    name: str
    question: str               # the plain-language question it answers
    why: str                    # what makes this a *leading* indicator
    precedent: str              # the documented case it is drawn from
    typical_lead_time: str      # observed gap to serious harm, historically
    exit_critical: bool = False # does this degrade the ability to leave?
    watch_for: tuple[str, ...] = field(default_factory=tuple)


LADDER: Final[tuple[Indicator, ...]] = (
    Indicator(
        key="categorization",
        name="Categorization",
        question="Is a new official category being created that includes someone in my household?",
        why=(
            "Persecution requires a list. Before anyone can be targeted at scale they "
            "must first be *defined and enumerated*, and that step is administrative, "
            "public, and early. It is the single most reliable advance warning there is, "
            "and it is almost always mistaken for paperwork."
        ),
        precedent=(
            "The Law for the Restoration of the Professional Civil Service (7 April 1933) "
            "required Germany to legally define who was Jewish in order to purge the civil "
            "service — over two years before the Nuremberg Laws and more than eight before "
            "the deportations. In Rwanda, ethnicity printed on national identity cards, "
            "introduced under Belgian administration and retained after independence, is "
            "what made selection at roadblocks possible in 1994."
        ),
        typical_lead_time="2-8 years",
        watch_for=(
            "new registries or mandatory reporting requirements for a class of people",
            "an agency being told to compile, link or share lists of people by status",
            "a legal definition written for one narrow purpose (employment, benefits, "
            "licensing) that establishes who belongs to a category",
            "data-sharing agreements between agencies that previously kept data separate",
        ),
    ),
    Indicator(
        key="due_process",
        name="Due process removal",
        question="Is a class of people being moved outside ordinary legal protection?",
        why=(
            "Rights are rarely abolished for everyone at once. They are withdrawn from a "
            "category first, while the majority still has them and therefore does not "
            "notice. The withdrawal is the mechanism; the category is the target."
        ),
        precedent=(
            "The Reichstag Fire Decree (28 February 1933) suspended habeas corpus, free "
            "expression and free assembly under an emergency that was never lifted; it "
            "remained the legal basis for protective custody until 1945. Dachau opened "
            "three weeks later, on 22 March 1933, for political prisoners held without trial."
        ),
        typical_lead_time="1-5 years",
        watch_for=(
            "detention without a hearing, or hearings stripped of counsel or review",
            "judicial review narrowed or removed for a category of case",
            "emergency or wartime statutes invoked in the absence of a war",
            "expedited procedures extended from a narrow group to a broader one",
        ),
    ),
    Indicator(
        key="status_revocation",
        name="Status revocation",
        question="Are existing legal statuses being reopened, revoked or devalued?",
        why=(
            "A status you already hold feels permanent. Historically it is the least "
            "permanent thing about you. Revocation converts a protected person into an "
            "unprotected one without any new violence, and it is usually retroactive."
        ),
        precedent=(
            "The Reich Citizenship Law (15 September 1935) reclassified German Jews from "
            "citizens to 'state subjects', stripping the legal standing they had held for "
            "generations. Earlier, the Law on the Revocation of Naturalisations (14 July "
            "1933) retroactively cancelled naturalisations granted after 1918."
        ),
        typical_lead_time="1-4 years",
        exit_critical=True,
        watch_for=(
            "denaturalization programs, or review of past grants of citizenship",
            "termination of a protected status held by a large existing group",
            "challenges to birthright or derived citizenship",
            "dual nationality treated as disloyalty or grounds for review",
        ),
    ),
    Indicator(
        key="exit_restriction",
        name="Exit restriction",
        question="Is leaving getting harder, slower, more expensive, or conditional on permission?",
        why=(
            "This is the asymmetric one, and the reason this tool exists. Almost every "
            "other harm is survivable or reversible. Being unable to leave is not. Exit "
            "closes through bureaucracy — fees, paperwork, invalidated documents, refusals "
            "by destination countries — long before it closes through force, and each step "
            "looks individually minor."
        ),
        precedent=(
            "The Reich Flight Tax, originally a 1931 capital-control measure, was turned "
            "into a confiscatory 25% exit levy with a lowered threshold. On 5 October 1938 "
            "German Jews' passports were invalidated and reissued stamped with a red 'J' — "
            "added at Swiss and Swedish request, so that *other* countries could identify "
            "and refuse them. The door was also closing from the outside: the Evian "
            "Conference (July 1938) gathered 32 nations and produced almost no additional "
            "quota; the MS St. Louis was turned away by Cuba, the United States and Canada "
            "in 1939. Emigration from the Reich was banned outright on 23 October 1941."
        ),
        typical_lead_time="months — the shortest on this ladder",
        exit_critical=True,
        watch_for=(
            "exit taxes, departure fees, or limits on moving money or property out",
            "passport revocation, invalidation, or new status markers in travel documents",
            "destination countries tightening entry for people like you (the door closes "
            "from both sides — watch Canada's rules as closely as the ones at home)",
            "permission requirements for departure; watchlists that block boarding",
            "processing backlogs that quietly turn a 3-month application into a 12-month one",
        ),
    ),
    Indicator(
        key="enforcement_capacity",
        name="Enforcement capacity",
        question="Is the machinery to detain or remove people at scale being built?",
        why=(
            "Capacity is built before it is used, it is expensive, and it is therefore "
            "visible in budgets, contracts and job postings. Capacity built for a stated "
            "narrow purpose does not stay narrow — it creates institutional pressure to "
            "be filled."
        ),
        precedent=(
            "The FBI's Custodial Detention Index was compiled from 1939 onward. When "
            "Executive Order 9066 was signed on 19 February 1942 the lists already existed, "
            "and the 1940 Census provided the neighbourhood-level data used to locate "
            "Japanese American communities. The apparatus preceded the decision by years."
        ),
        typical_lead_time="1-3 years",
        watch_for=(
            "detention capacity expansion, new facilities, or contracts for them",
            "arrest, removal or referral quotas assigned to agencies",
            "deputizing local police, other agencies, or private actors with enforcement power",
            "bounty, informant, or civil-enforcement schemes that pay people to report others",
        ),
    ),
    Indicator(
        key="local_enforcement",
        name="Local enforcement activity",
        question="Is this happening where my household actually lives?",
        why=(
            "National policy and local practice diverge widely, in both directions. "
            "Proximity converts a policy question into a logistics question, and it is the "
            "difference between watching and moving."
        ),
        precedent=(
            "Enforcement intensity in the 1930s varied sharply by region and by local "
            "official long before it was uniform; families in some districts had months "
            "more warning than families in others, and the difference was observable locally."
        ),
        typical_lead_time="days to weeks",
        watch_for=(
            "operations, checkpoints or workplace actions in your county or metro area",
            "local officials volunteering for, or refusing, federal enforcement agreements",
            "schools, hospitals, courts or places of worship losing protected status",
        ),
    ),
    Indicator(
        key="official_rhetoric",
        name="Dehumanizing official rhetoric",
        question="Are officials describing a group my household belongs to as a contaminant, invader, or enemy within?",
        why=(
            "Stanton's fourth stage. Language that reclassifies people as vermin, disease, "
            "infestation or invasion is not decoration around policy — it is the "
            "precondition that makes the policy acceptable to implement, and it reliably "
            "precedes it. Sustained and official is the test; isolated and fringe is not "
            "the same signal."
        ),
        precedent=(
            "Der Sturmer's vermin imagery ran for years before the camps. In Rwanda, RTLM "
            "and Kangura broadcast 'inyenzi' (cockroach) framing for months before April "
            "1994; the ICTR's Media Case later convicted broadcasters for it."
        ),
        typical_lead_time="1-5 years",
        watch_for=(
            "disease, vermin, infestation, invasion or poison metaphors applied to people",
            "a group described as inherently disloyal, criminal or foreign regardless of status",
            "officials naming a group as the cause of a national emergency",
        ),
    ),
    Indicator(
        key="non_state_violence",
        name="Organized non-state violence and impunity",
        question="Are armed or organized civilian groups targeting people like us, and is anyone stopping them?",
        why=(
            "The critical variable is not whether such groups exist — they usually do — but "
            "whether the state prosecutes them. Tolerated violence is state violence "
            "conducted deniably, and impunity is the measurable part."
        ),
        precedent=(
            "Kristallnacht (9-10 November 1938) was staged as spontaneous public anger. "
            "Police were instructed not to intervene, roughly 30,000 Jewish men were "
            "arrested and sent to camps, and the victims were then collectively fined one "
            "billion Reichsmark for the damage done to them."
        ),
        typical_lead_time="weeks to months",
        watch_for=(
            "organized group activity targeting a category, especially at homes or worship sites",
            "prosecutions not brought, charges dropped, or pardons issued for such acts",
            "officials praising, excusing or appearing with the groups involved",
            "police standing down, or being ordered to",
        ),
    ),
    Indicator(
        key="guardrail_erosion",
        name="Institutional guardrail erosion",
        question="Are the mechanisms that could reverse any of this still working?",
        why=(
            "This indicator does not describe harm. It describes whether harm remains "
            "*correctable*. Every other rung is far more dangerous when this one is high, "
            "because the assumption 'the courts will stop it' is the assumption that kept "
            "people in place in 1935."
        ),
        precedent=(
            "The Enabling Act (23 March 1933) let the cabinet legislate without the "
            "Reichstag, and was renewed until the legislature was decorative. The formal "
            "structures of the Weimar constitution were never repealed; they were made "
            "irrelevant, which is why so many observers reported that nothing had changed."
        ),
        typical_lead_time="1-5 years",
        watch_for=(
            "court orders defied, ignored, or met with attacks on the judges",
            "election administration altered, results rejected, or officials replaced",
            "press credentials, licences or access conditioned on coverage",
            "inspectors general, auditors or prosecutors removed en masse",
            "emergency powers renewed as a matter of routine",
        ),
    ),
)

BY_KEY: Final[dict[str, Indicator]] = {i.key: i for i in LADDER}
KEYS: Final[tuple[str, ...]] = tuple(i.key for i in LADDER)
EXIT_CRITICAL: Final[frozenset[str]] = frozenset(
    i.key for i in LADDER if i.exit_critical)


def get(key: str) -> Indicator:
    try:
        return BY_KEY[key]
    except KeyError:
        raise KeyError(
            f"Unknown indicator {key!r}. Known: {', '.join(KEYS)}") from None


def describe(key: str) -> str:
    """Full explanation of one rung, for `threshold ladder <key>`."""
    i = get(key)
    lines = [
        f"{i.name}  [{i.key}]",
        f"  {i.question}",
        "",
        "  Why this is a leading indicator:",
        f"    {i.why}",
        "",
        "  Historical precedent:",
        f"    {i.precedent}",
        "",
        f"  Typical lead time: {i.typical_lead_time}",
    ]
    if i.exit_critical:
        lines.append("  EXIT-CRITICAL: this degrades your ability to leave.")
    lines += ["", "  Watch for:"]
    lines += [f"    - {w}" for w in i.watch_for]
    return "\n".join(lines)
