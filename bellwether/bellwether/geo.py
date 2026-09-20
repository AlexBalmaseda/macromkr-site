"""Country code normalisation.

GDELT geocodes with FIPS 10-4 two-letter codes; ACLED and most reference data
use ISO-3166 alpha-3. We standardise on ISO-3. Codes we cannot map are kept as
``FIPS:XX`` rather than dropped, so an ingest never silently loses events — and
`unmapped_codes()` reports them so the table can be extended.
"""

from __future__ import annotations

from typing import Final

FIPS_TO_ISO3: Final[dict[str, str]] = {
    "AF": "AFG", "AL": "ALB", "AG": "DZA", "AN": "AND", "AO": "AGO", "AC": "ATG",
    "AR": "ARG", "AM": "ARM", "AS": "AUS", "AU": "AUT", "AJ": "AZE", "BF": "BHS",
    "BA": "BHR", "BG": "BGD", "BB": "BRB", "BO": "BLR", "BE": "BEL", "BH": "BLZ",
    "BN": "BEN", "BT": "BTN", "BL": "BOL", "BK": "BIH", "BC": "BWA", "BR": "BRA",
    "BX": "BRN", "BU": "BGR", "UV": "BFA", "BY": "BDI", "CB": "KHM", "CM": "CMR",
    "CA": "CAN", "CV": "CPV", "CT": "CAF", "CD": "TCD", "CI": "CHL", "CH": "CHN",
    "CO": "COL", "CN": "COM", "CF": "COG", "CG": "COD", "CS": "CRI", "IV": "CIV",
    "HR": "HRV", "CU": "CUB", "CY": "CYP", "EZ": "CZE", "DA": "DNK", "DJ": "DJI",
    "DO": "DMA", "DR": "DOM", "EC": "ECU", "EG": "EGY", "ES": "SLV", "EK": "GNQ",
    "ER": "ERI", "EN": "EST", "ET": "ETH", "FJ": "FJI", "FI": "FIN", "FR": "FRA",
    "GB": "GAB", "GA": "GMB", "GG": "GEO", "GM": "DEU", "GH": "GHA", "GR": "GRC",
    "GT": "GTM", "GV": "GIN", "PU": "GNB", "GY": "GUY", "HA": "HTI", "HO": "HND",
    "HU": "HUN", "IC": "ISL", "IN": "IND", "ID": "IDN", "IR": "IRN", "IZ": "IRQ",
    "EI": "IRL", "IS": "ISR", "IT": "ITA", "JM": "JAM", "JA": "JPN", "JO": "JOR",
    "KZ": "KAZ", "KE": "KEN", "KR": "KIR", "KN": "PRK", "KS": "KOR", "KU": "KWT",
    "KG": "KGZ", "LA": "LAO", "LG": "LVA", "LE": "LBN", "LT": "LSO", "LI": "LBR",
    "LY": "LBY", "LS": "LIE", "LH": "LTU", "LU": "LUX", "MK": "MKD", "MA": "MDG",
    "MI": "MWI", "MY": "MYS", "MV": "MDV", "ML": "MLI", "MT": "MLT", "RM": "MHL",
    "MR": "MRT", "MP": "MUS", "MX": "MEX", "FM": "FSM", "MD": "MDA", "MN": "MCO",
    "MG": "MNG", "MJ": "MNE", "MO": "MAR", "MZ": "MOZ", "BM": "MMR", "WA": "NAM",
    "NR": "NRU", "NP": "NPL", "NL": "NLD", "NZ": "NZL", "NU": "NIC", "NG": "NER",
    "NI": "NGA", "NO": "NOR", "MU": "OMN", "PK": "PAK", "PS": "PLW", "PM": "PAN",
    "PP": "PNG", "PA": "PRY", "PE": "PER", "RP": "PHL", "PL": "POL", "PO": "PRT",
    "QA": "QAT", "RO": "ROU", "RS": "RUS", "RW": "RWA", "SC": "KNA", "ST": "LCA",
    "VC": "VCT", "WS": "WSM", "SM": "SMR", "TP": "STP", "SA": "SAU", "SG": "SEN",
    "RI": "SRB", "SE": "SYC", "SL": "SLE", "SN": "SGP", "LO": "SVK", "SI": "SVN",
    "BP": "SLB", "SO": "SOM", "SF": "ZAF", "OD": "SSD", "SP": "ESP", "CE": "LKA",
    "SU": "SDN", "NS": "SUR", "WZ": "SWZ", "SW": "SWE", "SZ": "CHE", "SY": "SYR",
    "TW": "TWN", "TI": "TJK", "TZ": "TZA", "TH": "THA", "TT": "TLS", "TO": "TGO",
    "TN": "TON", "TD": "TTO", "TS": "TUN", "TU": "TUR", "TX": "TKM", "TV": "TUV",
    "UG": "UGA", "UP": "UKR", "AE": "ARE", "UK": "GBR", "US": "USA", "UY": "URY",
    "UZ": "UZB", "NH": "VUT", "VT": "VAT", "VE": "VEN", "VM": "VNM", "YM": "YEM",
    "ZA": "ZMB", "ZI": "ZWE",
    # Territories that carry their own conflict dynamics.
    "WE": "PSE", "GZ": "PSE", "KV": "XKX",
}

# Synthetic codes used only by the demo source. Never real places.
DEMO_COUNTRIES: Final[dict[str, str]] = {
    "ZZA": "Arcadia (synthetic)",
    "ZZB": "Borduria (synthetic)",
    "ZZC": "Carpathia (synthetic)",
}

_unmapped: set[str] = set()


def to_iso3(code: str) -> str:
    """Normalise a country code to ISO-3, recording anything we cannot map."""
    c = (code or "").strip().upper()
    if not c:
        return "UNK"
    if len(c) == 3 and c.isalpha():
        return c
    mapped = FIPS_TO_ISO3.get(c)
    if mapped:
        return mapped
    _unmapped.add(c)
    return f"FIPS:{c}"


def unmapped_codes() -> list[str]:
    """Country codes seen this run that the table does not cover."""
    return sorted(_unmapped)


def reset_unmapped() -> None:
    _unmapped.clear()


def display_name(iso3: str) -> str:
    return DEMO_COUNTRIES.get(iso3, iso3)
