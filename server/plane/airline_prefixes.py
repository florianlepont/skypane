# SPDX-License-Identifier: AGPL-3.0-only
"""The static ICAO callsign-prefix to airline-name table and its two
lookups: the airline whose built-in name a bare prefix has, and the
prefixes a built-in name belongs to. Pure data and lookups: no network
access, no file.
"""


# --- ICAO callsign-prefix -> airline-name fallback --------------------------
#
# Independent of adsbdb: the callsign's first three letters are a
# standardised ICAO airline designator — stable reference data, not a
# per-flight lookup. Values are copied verbatim from live-resolved
# results, never retyped from a current public brand name and never
# guessed.
#
# Three entries (FPO, CRL, CCM) hold the CORRECTED current name rather
# than whatever adsbdb itself still resolves to — `test_enrich.py`
# enforces the invariant that for every `_AIRLINE_NAME_CORRECTIONS` row,
# this table's value for that prefix equals the corrected value, since
# this table is itself the illustration-selection key and cannot mirror
# a string the correction seam would immediately rewrite on the
# adsbdb-hit path.
#
# La Compagnie's real ICAO prefix was for a while absent, after an
# earlier candidate resolved to a different real airline in adsbdb; see
# the DJT row below for how it was eventually confirmed.
_ICAO_AIRLINE_PREFIXES = {
    "AFR": "Air France",
    # Corrected value: adsbdb still resolves this prefix to the
    # pre-rebrand string "CCM Airlines" (see _AIRLINE_NAME_CORRECTIONS'
    # CCM row); this table stores the corrected name directly.
    "CCM": "Air Corsica",
    "VLG": "Vueling Airlines",
    "IBE": "Iberia Airlines",
    "TAP": "TAP Portugal",
    "TVF": "Transavia France",
    "EZY": "easyJet",  # UK AOC
    # EJU (easyJet Europe, Austrian AOC) flies the same brand/livery as
    # EZY; this project vendors one asset for the brand and EJU is a
    # confirmed permanent adsbdb miss, so it can never contradict a live
    # adsbdb hit.
    "EJU": "easyJet",
    "WZZ": "Wizz Air",
    "VOE": "Volotea",
    "ITY": "ITA Airways",
    "AEA": "Air Europa",
    "DAH": "Air Algerie",
    # Corrected value: adsbdb still resolves this prefix to the
    # pre-rebrand "Europe Airpost" (see _AIRLINE_NAME_CORRECTIONS' FPO
    # row); this table stores the corrected name directly.
    "FPO": "ASL Airlines France",
    "RAM": "Royal Air Maroc",
    "TAR": "Tunisair",
    "PGT": "Pegasus Airlines",
    "LOT": "LOT Polish Airlines",
    "CLG": "Chalair Aviation",
    "TJT": "Twin Jet",
    "FWI": "Air Caraïbes",
    # Corrected value: adsbdb still resolves this prefix to the
    # pre-rebrand "Corsairfly" (see _AIRLINE_NAME_CORRECTIONS' CRL row);
    # this table stores the corrected name directly.
    "CRL": "Corsair",
    "FBU": "French Bee",
    # Confirmed permanent adsbdb miss: KM Malta Airlines replaced Air
    # Malta (ceased operations 2024) and adsbdb was never updated.
    "KMM": "KM Malta Airlines",
    # adsbdb resolves this prefix to the pre-2016 legacy brand name
    # "Jetairfly"; this table deliberately keeps the current brand name
    # instead. A flight whose callsign hits adsbdb still renders
    # "Jetairfly" and drops to a lower illustration tier — the
    # airline-only fallback path (this table) renders "TUIfly Belgium".
    "JAF": "TUIfly Belgium",
    # adsbdb's AIA callsign resolves live to "Avies", a different,
    # defunct Estonian carrier that held the same ICAO prefix before
    # ceasing operations in 2016. The real prefix is independently
    # corroborated by Flightradar24, Airhex, Wikipedia, ERAA and IATA.
    # Must equal _AIRLINE_NAME_CORRECTIONS' ("AIA", "Avies") value.
    "AIA": "Amelia",
    # adsbdb resolves this prefix correctly already — no correction row
    # exists or should be added for it.
    "HOP": "Air France Hop",
    # Wizz Air Malta: a separate legal entity/AOC from WZZ (main Wizz
    # Air), mapped to the parent brand name deliberately — same
    # brand-standard livery, visually indistinguishable at this
    # project's flat side-profile illustration fidelity. Wizz Air UK
    # (WUK/W9) is out of scope and must not be added here.
    "WMT": "Wizz Air",
    # KlasJet, confirmed via a real observed flight at Orly.
    "KLJ": "KlasJet",
    # Air Caraïbes Atlantique: the group's long-haul AOC, a separate
    # legal entity from FWI above but the same brand/livery — mapped to
    # the parent brand's existing key, zero new artwork.
    "CAJ": "Air Caraïbes",
    # La Compagnie: adsbdb's airline endpoint for this code resolves to
    # a different, unrelated US operator ("Denver Jet") — see the
    # matching _AIRLINE_NAME_CORRECTIONS row.
    "DJT": "La Compagnie",
    "QAF": "Qatar Amiri Flight",
    # South Korea Government: the ROKAF-operated presidential fleet.
    # Not Kuwait Air Force, despite the shared "KAF" reading.
    "KAF": "South Korea Government",
    "RJA": "Royal Jordanian",
    # French Air Force. The operator's real name is COTAM (Commandement
    # du Transport Aerien Militaire) — named here for greppability; the
    # illustration is filed under the broader "French Air Force" name.
    "CTM": "French Air Force",
    "SRA": "Saudi Royal Aviation",
    "SVA": "Saudia",  # current name; "Saudi Arabian Airlines" is a legacy alias, never stored
    # Defensive alias, not a second ICAO code: the observed callsign read
    # TFV60HA, but the official prefix (above) is TVF — a letter
    # transposition in the observed data is more likely than a real
    # second code. Maps to the same "Transavia France" value.
    "TFV": "Transavia France",
    # Gendarmerie Nationale: the aviation branch of the French national
    # gendarmerie, a state law-enforcement operator, not a commercial
    # airline.
    "FGN": "Gendarmerie Nationale",
    # Iraqi Government: the Iraqi Prime Minister's Office aircraft
    # (observed tail YI-ASF), a state operator, not a commercial
    # airline.
    "IPF": "Iraqi Government",
}


def static_airline_name_for_prefix(prefix):
    """Return the static-table-only airline name for a bare 3-letter ICAO
    `prefix`, or `None`. Deliberately narrower than
    `airline_from_callsign()`: never consults the manual registry, only
    `_ICAO_AIRLINE_PREFIXES`. Its one consumer is the companion's
    supersession check on the Airlines management list, which needs to
    ask "has the built-in table caught up with this prefix yet?" — a
    question `airline_from_callsign()` alone can no longer answer once
    the manual registry is in play.

    Returns `None` for anything that is not exactly three uppercase ASCII
    letters. Never raises.
    """
    if not isinstance(prefix, str) or len(prefix) != 3 or not prefix.isalpha() or prefix != prefix.upper():
        return None
    return _ICAO_AIRLINE_PREFIXES.get(prefix)


def static_prefixes_for_name(airline_name):
    """The built-in 3-letter prefixes whose built-in name is exactly
    `airline_name`, sorted; `[]` for anything else. Never raises."""
    if not isinstance(airline_name, str):
        return []
    return sorted(p for p, name in _ICAO_AIRLINE_PREFIXES.items() if name == airline_name)
