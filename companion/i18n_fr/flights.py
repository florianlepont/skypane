# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-only
"""French strings for the Flights page
(companion/pages/history_page.py). Every entry is migrated onto a
stable message id: the source-side Message is declared where the
English constant already lives (companion/pages/history_page.py),
never here — this module only carries each id's French translation.

Several ids are deliberately absent here and reused from sibling
modules instead ("Flights", "Timestamp", "Flight", the filter-bar copy, "Close",
"Departing", "Arriving") — the auto-merge package raises ValueError on a
duplicate id across sibling modules.

Copy follows sentence case, the typographic apostrophe (U+2019, never
a straight quote), and a non-breaking space (U+00A0) before
":" ";" "?" "!".
"""

MESSAGES = {
    # --- Page header, empty/unavailable states --------------------------
    "flights.no_flights_detected_yet_check_back_after_the":
        "Aucun vol détecté pour l’instant — revenez après le prochain "
        "cycle de vérification.",
    "flights.the_flight_list_is_temporarily_unavailable_try":
        "La liste des vols est temporairement indisponible — réessayez "
        "dans une minute.",

    # --- Table column headers ---------------------------------------------
    "flights.when": "Quand",
    "flights.route": "Trajet",
    "flights.aircraft": "Avion",
    "flights.recent_flights_table_scrollable": "Tableau des vols récents, défilable",

    # --- The table's filter bar -----------------------------------------
    "flights.filter_flights": "Filtrer les vols",
    "flights.search_placeholder": "Rechercher…",
    "flights.filter_direction": "Filtrer par sens",
    "flights.chip_all": "Tous",
    "flights.chip_departures": "Départs",
    "flights.chip_arrivals": "Arrivées",
    "flights.flights_shown": "%d vols affichés",
    "flights.load_more": "Charger plus",
    "flights.no_matching_flights": "Aucun vol correspondant",
    "flights.try_a_different_search_or_clear_filter_to_see":
        "Essayez une autre recherche, ou effacez le filtre pour voir "
        "les %d vols.",

    "flights.sort_by": "Trier par",
    "flights.sort_newest": "Plus récents d’abord",
    "flights.sort_oldest": "Plus anciens d’abord",
    "flights.sort_airline": "Compagnie",
    "flights.sort_direction": "Sens",
    "flights.apply_filters": "Appliquer",
    "flights.count_of_total": "%d sur %d vols",
    "flights.info_label": "À propos de cette liste",
    "flights.info_directions":
        "Les départs ont décollé de la piste, les arrivées s’y sont posées.",
    "flights.info_folded": "Un avion vu deux fois de suite n’apparaît qu’une fois.",
    "flights.matches_none": "Aucun vol ne correspond",
    "flights.count_many": "%d vols",
    "flights.count_since": "%d vols depuis le %s",
    "flights.count_today": "%d vols aujourd’hui",
    "flights.count_one": "1 vol",
    "flights.count_none": "Aucun vol",

    # --- Copy-to-clipboard accessible names -------------------------------
    "flights.no_callsign": "aucun indicatif",
    "flights.no_reading_yet": "aucune mesure pour l’instant",
    # copy-button.js's on-success feedback text, server-rendered via
    # each button's data-copied-text attribute.

    # --- The per-row "View panel near this time" lightbox ---------------
    "flights.picture_shown_on_the_frame": "Image affichée sur le cadre",
    "flights.picture_from": "Image du %s",
    # --- The unresolved-airline link -------------------------------------
    # Links straight to the Airlines resolve view for this flight's own
    # prefix, naming the action it performs.
    "flights.airline_unknown": "Compagnie inconnue",
    "flights.route_unavailable": "Trajet indisponible",

    # --- The day separators -----------------------------------------
    # The absolute form ("26 août") is not a catalogue entry: it is
    # composed at render time from layout.month_abbr().
    "flights.today": "Aujourd’hui",
    "flights.yesterday": "Hier",

    # The row-level picture link: hidden column header and the per-row
    # accessible name.
    "flights.picture": "Image",
    "flights.view_picture_of": "Voir l’image de %s",
    # The phone card's placeholder where an airline has no artwork.
    # A selected device with no recorded flights yet.
    "flights.device_empty_heading": "Pas encore d’historique pour ce cadre",
    "flights.device_empty_body":
        "Les vols et vérifications apparaîtront après la première vérification du cadre.",
}
