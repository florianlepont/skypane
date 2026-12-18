# SPDX-License-Identifier: AGPL-3.0-only
"""An airport's name in the request language.

The catalogue (`server/data`) names most French airports in English
("Paris-Orly Airport", "Amiens Glisy Airfield", "Cazaux (BA 120) Air
Base"). A French page turns the English kind at the end of the name into
its French word in front ("Aéroport de Paris-Orly", "Aérodrome d'Amiens
Glisy", "Base aérienne de Cazaux (BA 120)"); a name already in French, or
one without a known kind, is shown as stored. Search keeps matching the
stored name.
"""
from companion import prefs

# English ending -> French kind, longest ending first.
_KINDS = (
    (" International Airport", "Aéroport international"),
    (" Air Base", "Base aérienne"),
    (" Airport", "Aéroport"),
    (" airport", "Aéroport"),
    (" Airfield", "Aérodrome"),
    (" Aerodrome", "Aérodrome"),
)
_VOWELS = "AEIOUYÂÉÈÊÎÏÔÛHaeiouyâéèêîïôûh"


def _of(place):
    """"de X", "d'X", "du X" or "des X" for a French place name."""
    if place.startswith("Le "):
        return "du " + place[3:]
    if place.startswith("Les "):
        return "des " + place[4:]
    if place[:1] in _VOWELS:
        return "d\u2019" + place
    return "de " + place


def french_name(name):
    """`name` with an English kind ending turned into French, else `name`."""
    for ending, kind in _KINDS:
        if name.endswith(ending) and len(name) > len(ending):
            return "%s %s" % (kind, _of(name[:-len(ending)].strip()))
    return name


def display_name(airport):
    """The airport's name for the current request's language."""
    return french_name(airport.name) if prefs.current_lang() == "fr" else airport.name
