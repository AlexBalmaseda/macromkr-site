"""Canonical event taxonomy, plus mappings from each upstream source's coding scheme.

Every source speaks its own dialect (GDELT uses CAMEO codes, ACLED uses its own
event/sub-event types, ReliefWeb uses free text). Normalising them here is what
makes cross-source aggregation honest: a "protest" means the same thing in every
signal regardless of which feed reported it.
"""

from __future__ import annotations

from typing import Final

# --- Canonical categories -------------------------------------------------

PROTEST: Final = "PROTEST"
RIOT: Final = "RIOT"
STATE_REPRESSION: Final = "STATE_REPRESSION"
ARREST_DETENTION: Final = "ARREST_DETENTION"
EMERGENCY_MEASURE: Final = "EMERGENCY_MEASURE"
MILITARY_MOVEMENT: Final = "MILITARY_MOVEMENT"
ARMED_CLASH: Final = "ARMED_CLASH"
ATTACK_ON_CIVILIANS: Final = "ATTACK_ON_CIVILIANS"
REMOTE_VIOLENCE: Final = "REMOTE_VIOLENCE"
COUP_MUTINY: Final = "COUP_MUTINY"
ELECTORAL_DISPUTE: Final = "ELECTORAL_DISPUTE"
DIPLOMATIC_HOSTILITY: Final = "DIPLOMATIC_HOSTILITY"
DIPLOMATIC_COOPERATION: Final = "DIPLOMATIC_COOPERATION"
AID_HUMANITARIAN: Final = "AID_HUMANITARIAN"
VERBAL_CONFLICT: Final = "VERBAL_CONFLICT"
OTHER: Final = "OTHER"

CATEGORIES: Final = frozenset({
    PROTEST, RIOT, STATE_REPRESSION, ARREST_DETENTION, EMERGENCY_MEASURE,
    MILITARY_MOVEMENT, ARMED_CLASH, ATTACK_ON_CIVILIANS, REMOTE_VIOLENCE,
    COUP_MUTINY, ELECTORAL_DISPUTE, DIPLOMATIC_HOSTILITY,
    DIPLOMATIC_COOPERATION, AID_HUMANITARIAN, VERBAL_CONFLICT, OTHER,
})

# Categories that represent organised lethal violence already underway.
VIOLENT: Final = frozenset({ARMED_CLASH, ATTACK_ON_CIVILIANS, REMOTE_VIOLENCE})

# --- Canonical actor roles ------------------------------------------------

STATE_SECURITY: Final = "STATE_SECURITY"      # army, police, intelligence
STATE_CIVIL: Final = "STATE_CIVIL"            # executive, legislature, judiciary
REBEL: Final = "REBEL"                        # insurgents, separatists
MILITIA: Final = "MILITIA"                    # irregular/criminal armed groups
OPPOSITION: Final = "OPPOSITION"              # parties, unions, activists
CIVILIAN: Final = "CIVILIAN"
EXTERNAL_STATE: Final = "EXTERNAL_STATE"      # a foreign government acting here
IGO: Final = "IGO"                            # UN, AU, EU, NATO ...
UNKNOWN_ARMED: Final = "UNKNOWN_ARMED"
UNKNOWN: Final = "UNKNOWN"

ACTORS: Final = frozenset({
    STATE_SECURITY, STATE_CIVIL, REBEL, MILITIA, OPPOSITION, CIVILIAN,
    EXTERNAL_STATE, IGO, UNKNOWN_ARMED, UNKNOWN,
})

STATE_ACTORS: Final = frozenset({STATE_SECURITY, STATE_CIVIL})

# --- CAMEO (GDELT) --------------------------------------------------------
# Keyed by the most specific CAMEO code we are confident about. Lookup walks
# from the 4-digit code down to the 2-digit root, so partial coverage of the
# sub-codes degrades to the root's meaning instead of to OTHER.
#
# Source: CAMEO Conflict and Mediation Event Observations codebook, event
# taxonomy v1.1b3. Sub-codes not listed here simply inherit their root.
CAMEO_TO_CATEGORY: Final[dict[str, str]] = {
    # 01-09 cooperative / verbal
    "01": VERBAL_CONFLICT,          # public statement: direction comes from Goldstein
    "02": DIPLOMATIC_COOPERATION,
    "03": DIPLOMATIC_COOPERATION,
    "04": DIPLOMATIC_COOPERATION,
    "05": DIPLOMATIC_COOPERATION,
    "06": DIPLOMATIC_COOPERATION,
    "07": AID_HUMANITARIAN,
    "08": DIPLOMATIC_COOPERATION,
    "09": OTHER,                    # investigate
    # 10-13 verbal conflict
    "10": VERBAL_CONFLICT,          # demand
    "11": VERBAL_CONFLICT,          # disapprove
    "12": VERBAL_CONFLICT,          # reject
    "13": DIPLOMATIC_HOSTILITY,     # threaten
    "138": DIPLOMATIC_HOSTILITY,    # threaten with military force
    # 14 protest
    "14": PROTEST,
    "145": RIOT,                    # protest violently / riot
    # 15 force posture
    "15": MILITARY_MOVEMENT,
    # 16 reduce relations
    "16": DIPLOMATIC_HOSTILITY,
    # 17 coerce
    "17": STATE_REPRESSION,
    "172": EMERGENCY_MEASURE,       # impose administrative sanctions (curfew, bans, censorship)
    "173": ARREST_DETENTION,
    "174": ARREST_DETENTION,        # expel or deport individuals
    "175": STATE_REPRESSION,        # use tactics of violent repression
    # 18 assault
    "18": ATTACK_ON_CIVILIANS,
    "183": REMOTE_VIOLENCE,         # bombing / suicide / vehicular attack
    # 19 fight
    "19": ARMED_CLASH,
    "195": REMOTE_VIOLENCE,         # employ aerial weapons
    # 20 unconventional mass violence
    "20": REMOTE_VIOLENCE,
}

# Standard CAMEO agent codes -> canonical actor roles.
CAMEO_AGENT_TO_ACTOR: Final[dict[str, str]] = {
    "MIL": STATE_SECURITY, "COP": STATE_SECURITY, "SPY": STATE_SECURITY,
    "GOV": STATE_CIVIL, "LEG": STATE_CIVIL, "JUD": STATE_CIVIL, "ELI": STATE_CIVIL,
    "REB": REBEL, "INS": REBEL, "SEP": REBEL,
    "CRM": MILITIA, "UAF": UNKNOWN_ARMED, "RAD": MILITIA,
    "OPP": OPPOSITION, "LAB": OPPOSITION, "HRI": OPPOSITION, "ENV": OPPOSITION,
    "CVL": CIVILIAN, "HLH": CIVILIAN, "EDU": CIVILIAN, "MED": CIVILIAN,
    "IGO": IGO, "NGO": IGO, "UNO": IGO,
}

# Keyword backstop for the two categories CAMEO codes alone do not isolate.
# Applied to the headline only, and only when the coded category is weaker.
COUP_KEYWORDS: Final = ("coup", "coup d'etat", "junta seized", "mutiny", "mutinied",
                        "seized power", "ousted the president", "military takeover")
ELECTION_KEYWORDS: Final = ("election result", "disputed election", "vote rigging",
                            "electoral fraud", "annulled the election", "poll was rigged",
                            "contested the election")
EMERGENCY_KEYWORDS: Final = ("state of emergency", "martial law", "curfew",
                             "internet shutdown", "emergency decree", "mobilisation order",
                             "mobilization order", "conscription order")


def cameo_category(event_code: str, headline: str = "") -> str:
    """Map a CAMEO event code (2-4 digits) to a canonical category."""
    code = (event_code or "").strip()
    for width in (4, 3, 2):
        if len(code) >= width:
            hit = CAMEO_TO_CATEGORY.get(code[:width])
            if hit is not None:
                return _keyword_override(hit, headline)
    return _keyword_override(OTHER, headline)


def _keyword_override(category: str, headline: str) -> str:
    """Promote a category when the headline names an event CAMEO cannot encode.

    Only ever promotes *towards* a more specific institutional-crisis category,
    and never overrides an already-violent coding.
    """
    if not headline or category in VIOLENT:
        return category
    text = headline.lower()
    if any(k in text for k in COUP_KEYWORDS):
        return COUP_MUTINY
    if category in (OTHER, VERBAL_CONFLICT, PROTEST):
        if any(k in text for k in ELECTION_KEYWORDS):
            return ELECTORAL_DISPUTE
        if any(k in text for k in EMERGENCY_KEYWORDS):
            return EMERGENCY_MEASURE
    return category


def cameo_actor(actor_code: str, actor_type1: str, actor_country: str,
                event_country: str) -> str:
    """Map GDELT actor fields to a canonical actor role.

    ``actor_code`` is the full CAMEO actor string (e.g. ``USAMIL``); the type
    codes are the pre-split role codes GDELT also provides.
    """
    for candidate in (actor_type1, actor_code[3:6] if len(actor_code) >= 6 else ""):
        role = CAMEO_AGENT_TO_ACTOR.get((candidate or "").strip().upper())
        if role is not None:
            # A state actor whose country differs from where the event happened
            # is a foreign government operating on someone else's territory.
            if role in STATE_ACTORS and actor_country and event_country \
                    and actor_country != event_country:
                return EXTERNAL_STATE
            return role
    if actor_country and event_country and actor_country != event_country:
        return EXTERNAL_STATE
    return UNKNOWN


# --- ACLED ----------------------------------------------------------------
# ACLED's own event_type / sub_event_type vocabulary.
ACLED_TO_CATEGORY: Final[dict[str, str]] = {
    "battles": ARMED_CLASH,
    "explosions/remote violence": REMOTE_VIOLENCE,
    "violence against civilians": ATTACK_ON_CIVILIANS,
    "protests": PROTEST,
    "riots": RIOT,
    "strategic developments": OTHER,
}
ACLED_SUB_TO_CATEGORY: Final[dict[str, str]] = {
    "peaceful protest": PROTEST,
    "protest with intervention": STATE_REPRESSION,
    "excessive force against protesters": STATE_REPRESSION,
    "violent demonstration": RIOT,
    "mob violence": RIOT,
    "arrests": ARREST_DETENTION,
    "change to group/activity": OTHER,
    "agreement": DIPLOMATIC_COOPERATION,
    "non-violent transfer of territory": OTHER,
    "headquarters or base established": MILITARY_MOVEMENT,
    "looting/property destruction": OTHER,
    "disrupted weapons use": OTHER,
    "government regains territory": ARMED_CLASH,
    "non-state actor overtakes territory": ARMED_CLASH,
    "armed clash": ARMED_CLASH,
    "air/drone strike": REMOTE_VIOLENCE,
    "shelling/artillery/missile attack": REMOTE_VIOLENCE,
    "suicide bomb": REMOTE_VIOLENCE,
    "remote explosive/landmine/ied": REMOTE_VIOLENCE,
    "attack": ATTACK_ON_CIVILIANS,
    "abduction/forced disappearance": ATTACK_ON_CIVILIANS,
    "sexual violence": ATTACK_ON_CIVILIANS,
}


def acled_category(event_type: str, sub_event_type: str = "") -> str:
    """Map an ACLED event/sub-event pair to a canonical category (sub wins)."""
    sub = ACLED_SUB_TO_CATEGORY.get((sub_event_type or "").strip().lower())
    if sub is not None:
        return sub
    return ACLED_TO_CATEGORY.get((event_type or "").strip().lower(), OTHER)
