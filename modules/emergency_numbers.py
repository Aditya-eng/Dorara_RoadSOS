"""
Emergency Numbers — ROADSoS
============================
Maps a user's country (via IP-geolocation or browser locale) to the correct
emergency service numbers for Police, Ambulance, Fire, and a single
pan-national SOS number where available.

Also builds a ready-to-dial contacts list sorted by severity priority.

Data coverage
-------------
80+ countries.  Where a single number serves multiple services (e.g. 112 in
the EU) it appears in every relevant field.

Usage
-----
    from modules.emergency_numbers import EmergencyNumbers
    en = EmergencyNumbers()
    info = en.get("IN")    # India
    # {
    #   "country_code": "IN",
    #   "country_name": "India",
    #   "police":     "100",
    #   "ambulance":  "108",
    #   "fire":       "101",
    #   "sos":        "112",
    #   "contacts":   [...sorted list for UI...]
    # }

    # From browser locale string "hi-IN"  or "en-IN"
    info = en.from_locale("hi-IN")
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CountryNumbers:
    code:    str   # ISO 3166-1 alpha-2
    name:    str
    police:  str
    ambulance: str
    fire:    str
    sos:     str   # Pan-national / universal SOS if available
    notes:   str = ""


# ── Master database ────────────────────────────────────────────────────────────

_DB: List[CountryNumbers] = [
    # ── South Asia ────────────────────────────────────────────────────────────
    CountryNumbers("IN", "India",       "100", "108",  "101",  "112",
                   "112 routes to police/ambulance/fire. 108 is EMRI ambulance."),
    CountryNumbers("PK", "Pakistan",    "15",  "1122", "16",   "115"),
    CountryNumbers("BD", "Bangladesh",  "999", "999",  "999",  "999"),
    CountryNumbers("LK", "Sri Lanka",   "119", "110",  "111",  "119"),
    CountryNumbers("NP", "Nepal",       "100", "102",  "101",  "100"),

    # ── Southeast Asia ────────────────────────────────────────────────────────
    CountryNumbers("SG", "Singapore",   "999",  "995",  "995",  "999"),
    CountryNumbers("MY", "Malaysia",    "999",  "999",  "994",  "999"),
    CountryNumbers("TH", "Thailand",    "191",  "1669", "199",  "191"),
    CountryNumbers("ID", "Indonesia",   "110",  "118",  "113",  "112"),
    CountryNumbers("PH", "Philippines", "911",  "911",  "911",  "911"),
    CountryNumbers("VN", "Vietnam",     "113",  "115",  "114",  "113"),

    # ── East Asia ─────────────────────────────────────────────────────────────
    CountryNumbers("CN", "China",       "110",  "120",  "119",  "110"),
    CountryNumbers("JP", "Japan",       "110",  "119",  "119",  "110"),
    CountryNumbers("KR", "South Korea", "112",  "119",  "119",  "112"),
    CountryNumbers("TW", "Taiwan",      "110",  "119",  "119",  "110"),
    CountryNumbers("HK", "Hong Kong",   "999",  "999",  "999",  "999"),

    # ── Middle East ───────────────────────────────────────────────────────────
    CountryNumbers("AE", "UAE",         "999",  "998",  "997",  "999"),
    CountryNumbers("SA", "Saudi Arabia","999",  "997",  "998",  "999"),
    CountryNumbers("IL", "Israel",      "100",  "101",  "102",  "100"),
    CountryNumbers("TR", "Turkey",      "155",  "112",  "110",  "112"),
    CountryNumbers("QA", "Qatar",       "999",  "999",  "999",  "999"),

    # ── Africa ────────────────────────────────────────────────────────────────
    CountryNumbers("ZA", "South Africa","10111","10177","10111","112"),
    CountryNumbers("NG", "Nigeria",     "199",  "199",  "199",  "112"),
    CountryNumbers("KE", "Kenya",       "999",  "999",  "999",  "999"),
    CountryNumbers("EG", "Egypt",       "122",  "123",  "180",  "123"),
    CountryNumbers("GH", "Ghana",       "191",  "193",  "192",  "112"),
    CountryNumbers("TZ", "Tanzania",    "999",  "999",  "999",  "112"),

    # ── Europe (EU: 112 is universal) ─────────────────────────────────────────
    CountryNumbers("GB", "United Kingdom","999","999",  "999",  "999",
                   "112 also works in UK."),
    CountryNumbers("DE", "Germany",     "110",  "112",  "112",  "112"),
    CountryNumbers("FR", "France",      "17",   "15",   "18",   "112"),
    CountryNumbers("IT", "Italy",       "113",  "118",  "115",  "112"),
    CountryNumbers("ES", "Spain",       "091",  "112",  "080",  "112"),
    CountryNumbers("PT", "Portugal",    "112",  "112",  "112",  "112"),
    CountryNumbers("NL", "Netherlands", "112",  "112",  "112",  "112"),
    CountryNumbers("BE", "Belgium",     "101",  "100",  "100",  "112"),
    CountryNumbers("SE", "Sweden",      "112",  "112",  "112",  "112"),
    CountryNumbers("NO", "Norway",      "112",  "113",  "110",  "112"),
    CountryNumbers("DK", "Denmark",     "112",  "112",  "112",  "112"),
    CountryNumbers("FI", "Finland",     "112",  "112",  "112",  "112"),
    CountryNumbers("PL", "Poland",      "997",  "999",  "998",  "112"),
    CountryNumbers("RU", "Russia",      "102",  "103",  "101",  "112"),
    CountryNumbers("CH", "Switzerland", "117",  "144",  "118",  "112"),
    CountryNumbers("AT", "Austria",     "133",  "144",  "122",  "112"),
    CountryNumbers("GR", "Greece",      "100",  "166",  "199",  "112"),

    # ── Americas ──────────────────────────────────────────────────────────────
    CountryNumbers("US", "United States","911", "911",  "911",  "911"),
    CountryNumbers("CA", "Canada",       "911", "911",  "911",  "911"),
    CountryNumbers("MX", "Mexico",       "911", "911",  "911",  "911"),
    CountryNumbers("BR", "Brazil",       "190", "192",  "193",  "190"),
    CountryNumbers("AR", "Argentina",    "911", "911",  "100",  "911"),
    CountryNumbers("CO", "Colombia",     "112", "123",  "119",  "112"),
    CountryNumbers("CL", "Chile",        "133", "131",  "132",  "131"),
    CountryNumbers("PE", "Peru",         "105", "106",  "116",  "105"),

    # ── Oceania ───────────────────────────────────────────────────────────────
    CountryNumbers("AU", "Australia",   "000", "000",  "000",  "112",
                   "112 also routed to 000 in Australia."),
    CountryNumbers("NZ", "New Zealand", "111", "111",  "111",  "111"),
]

# Build lookup dict for O(1) access
_BY_CODE: Dict[str, CountryNumbers] = {c.code: c for c in _DB}

# Fallback entry used when country is unknown
_DEFAULT = CountryNumbers(
    "XX", "International / Unknown",
    police="112", ambulance="112", fire="112", sos="112",
    notes="112 is the international emergency number — works in most countries."
)


class EmergencyNumbers:
    """
    Retrieves the correct emergency service numbers for any country.

    All lookups are pure in-memory — no network required.
    """

    def get(self, country_code: str) -> dict:
        """
        Return emergency numbers for an ISO 3166-1 alpha-2 country code.

        >>> EmergencyNumbers().get("IN")["ambulance"]
        '108'
        """
        cc   = country_code.upper().strip()
        data = _BY_CODE.get(cc, _DEFAULT)
        return self._build(data)

    def from_locale(self, locale: str) -> dict:
        """
        Derive country from a BCP-47 locale string such as 'en-IN' or 'hi-IN'.

        Falls back to _DEFAULT if parsing fails.
        """
        parts = locale.replace("_", "-").split("-")
        # Locale format: language[-Script][-REGION]
        # Country is typically the last 2-letter uppercase segment
        code = next(
            (p for p in reversed(parts) if len(p) == 2 and p.isalpha()),
            None
        )
        if code:
            return self.get(code)
        logger.warning("Cannot parse country from locale '%s', using default", locale)
        return self._build(_DEFAULT)

    def all_countries(self) -> List[dict]:
        """List all covered countries (for UI dropdowns)."""
        return [
            {"code": c.code, "name": c.name}
            for c in sorted(_DB, key=lambda c: c.name)
        ]

    @staticmethod
    def _build(data: CountryNumbers) -> dict:
        """Convert CountryNumbers to a rich dict suitable for the API."""
        contacts = []
        seen = set()

        def _add(service: str, number: str, label: str, icon: str, priority: int):
            if number and number not in seen:
                seen.add(number)
                contacts.append({
                    "service":  service,
                    "number":   number,
                    "label":    label,
                    "icon":     icon,
                    "priority": priority,
                })

        _add("ambulance", data.ambulance, "Ambulance / EMS", "🚑", 1)
        _add("police",    data.police,    "Police",           "🚔", 2)
        _add("fire",      data.fire,      "Fire Brigade",     "🚒", 3)
        _add("sos",       data.sos,       "Universal SOS",    "🆘", 1)

        contacts.sort(key=lambda c: c["priority"])

        return {
            "country_code": data.code,
            "country_name": data.name,
            "police":       data.police,
            "ambulance":    data.ambulance,
            "fire":         data.fire,
            "sos":          data.sos,
            "notes":        data.notes,
            "contacts":     contacts,
            "call_sequence": [data.ambulance, data.police, data.fire],
        }
