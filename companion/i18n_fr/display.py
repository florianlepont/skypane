# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-only
"""French strings for the Display and Device pages, keyed by stable
message id (see companion/i18n.py's Message/msg()). Every id is
declared at its own display site, in companion/pages/config_page.py or
one of companion/settings/*.py — this module only carries each id's
French translation.

"Theme", "Display" and "Device" are already defined in
companion/i18n_fr/nav.py, and "Screen" in
companion/i18n_fr/health.py — deliberately absent here since the
package's duplicate-id guard would raise otherwise. Every theme/runway
*name* shown to people, and the screen label, are translated at the
config_page.py/settings display sites that call i18n.t() on the
registry's own returned text; their French entries live in
companion/i18n_fr/registry.py, not here.

Copy follows sentence case, the typographic apostrophe (U+2019, never
a straight quote), and a non-breaking space (U+00A0) before
":" ";" "?" "!".

Four retired action wordings ("Switch on"/"Switch off"/"Turn on"/
"Turn off", French "Allumer"/"Éteindre"/"Activer"/"Désactiver") used to
live here as a legacy English-keyed residual: a role="switch" control
is now named by the setting via aria-labelledby, never by an action,
so companion/ui/base.py's own QUICK_ACTION_SWITCH_ON_BUTTON/
QUICK_ACTION_SWITCH_OFF_BUTTON/QUICK_ACTION_QUIET_TURN_ON_BUTTON/
QUICK_ACTION_QUIET_TURN_OFF_BUTTON reach no i18n.t() call site any
more. With no call site left to declare a stable-id Message, and the
legacy English-keyed lookup removed entirely, these four entries were
deleted rather than migrated. Reintroducing one of these actions means
adding a fresh i18n.msg() declaration and a fresh MESSAGES entry, not
restoring these.
"""

MESSAGES = {
    # --- Display/Device page shells -------------------------------------
    "display.settings": "Réglages",
    "display.selected": "Sélectionné",
    "display.current": "Actuel",

    # --- Display's three supersections ----------------------------
    "display.the_theme_flight_colours_and_calendar_that":
        "— le thème, les couleurs de vol et le calendrier qui "
        "décident de l’apparence de l’image.",
    "display.applies_the_next_time_the_frame_wakes_up":
        "S’applique au prochain réveil du cadre.",

    # --- Aspect card ---------------------------------------------------
    # This identity translation is required, not optional: the
    # FR-completeness harness fails an untranslated id regardless of
    # the two words being the same.
    "display.aspect": "L’allure de votre cadre",
    "display.departures": "Départs",
    "display.arrivals": "Arrivées",
    "display.calendar_flights": "Vols du calendrier",
    "display.same_as_departures": "Comme les départs",

    # --- Quiet hours card pointer to the Location and detection page ----
    "display.location_title": "Lieu",

    # --- Calendar row's connection block --------------------------------
    # The confirmation-page strings below (with a question mark, or
    # naming "calendar"/"calendar?" alone) belong to
    # calendar_disconnect_confirm_page(); the Manage sheet's own strings
    # live in companion/i18n_fr/calendar_group.py.
    "display.disconnect_calendar": "Déconnecter le calendrier ?",
    "display.this_disconnects_your_calendar_and_deletes_the":
        "Ceci déconnecte votre calendrier et supprime du serveur les "
        "vols qu’il a fournis. Cette action est irréversible — vous "
        "devrez coller à nouveau l’URL du flux pour vous reconnecter.",
    "display.disconnect_calendar_2": "Déconnecter le calendrier",
    "display.cancel": "Annuler",

    # --- Flight colours / per-flight rules ------------------------------
    "display.match_by": "S’applique à",
    "display.value": "Valeur",
    "display.callsign": "Indicatif",
    "display.icao24_hex": "Code hexadécimal ICAO24",
    "display.callsign_prefix": "Préfixe d’indicatif",

    # --- Quiet hours card ------------------------------------------------
    "display.quiet_hours": "Heures calmes",
    "display.pauses_the_frame_s_wake_poll_and_display_cycle":
        "Suspend le réveil, la vérification et l’affichage du cadre "
        "pendant cette plage.",
    "display.start": "Début",
    "display.end": "Fin",
    # The two quiet-hours dial handles' accessible names. Each handle is
    # a real <button> carrying role="slider" with a bare time as its
    # aria-valuetext, so only these two names need a French sibling.
    # Not composed from "Quiet hours" + "Start": a French accessible
    # name is a phrase, not two catalogue entries joined with a space.
    "display.quiet_hours_start": "Début des heures calmes",
    "display.quiet_hours_end": "Fin des heures calmes",
    # The duration ladder's client-side wordings, pinned equal to
    # duration_text()'s own return per bucket. The real U+00A0 between
    # "#" and the unit matches duration_text()'s French branch
    # byte-for-byte; a plain space would silently desync the two.
    "display.s": "# s",
    "display.m": "# min",
    "display.h": "# h",
    "display.d": "# j",
    "display.night": "Nuit",
    "display.day": "Journée",
    "display.always_on": "Toujours actif",
    "display.personalisation_sections": "Sections de style",
    "display.special_looks_none": "Aucune allure spéciale.",
    "display.calendar_not_connected": "Aucun calendrier connecté",
    "display.choose_calendar": "Choisir un calendrier",
    "display.connect_a_calendar": "Connecter un calendrier",
    "display.calendar_flights_on": "Vols de votre calendrier : activés",
    "display.calendar_flights_off": "Vols de votre calendrier : désactivés",
    "display.on": "Allumé",
    "display.off": "Éteint",
    "display.on_to": "Allumé — %s à %s",

    # --- Device-only groups ----------------------------------------------
    "display.diagnostic_led": "LED de diagnostic",
    "display.lights_briefly_while_the_frame_checks_for_flights":
        "S’allume brièvement lorsque le cadre vérifie de nouvelles données de vol.",
    "display.wake_interval": "Fréquence de connexion au serveur",
    "display.choose_how_often_the_frame_checks":
        "Choisissez à quelle fréquence le cadre se connecte au serveur.",
    "display.wake_interval_minutes_input": "Fréquence de connexion au serveur (minutes)",
    "display.wake_interval_unit_min": "min",
    "display.wake_minutes_value": "# min",
    "display.wake_seconds_value": "# s",
    "display.wake_interval_default_tag": "Par défaut",
    "display.wake_interval_range_hint": "De 1 à 60 min, par pas d’1 min.",
    "display.wake_interval_default_hint": "Par défaut\u00a0: # min.",
    "display.wake_interval_shortcuts": "Raccourcis",
    "display.wake_interval_decrease": "Diminuer d’une minute",
    "display.wake_interval_increase": "Augmenter d’une minute",
    # The redraw period: choices keep a non-breaking space before the unit.
    "display.redraw_period": "Actualisation",
    "display.redraw_period_caption":
        "Choisissez au bout de combien de temps l’image est redessinée. "
        "Le cadre se connecte toujours au serveur à la fréquence réglée plus haut.",
    "display.redraw_period_unit_h": "h",
    "display.redraw_period_shorter": "Période plus courte",
    "display.redraw_period_longer": "Période plus longue",
    "display.redraw_period_2_min": "2\u00a0min",
    "display.redraw_period_5_min": "5\u00a0min",
    "display.redraw_period_15_min": "15\u00a0min",
    "display.redraw_debug_label": "Mode débogage",
    "display.redraw_debug_text":
        "Une image toutes les # min épuise la batterie et use l’écran beaucoup "
        "plus vite. Retour automatique à 15\u00a0min le %s.",
    "display.redraw_debug_back": "Revenir à 15\u00a0min",
    "display.redraw_period_30_min": "30\u00a0min",
    "display.redraw_period_1_h": "1\u00a0h",
    "display.redraw_period_2_h": "2\u00a0h",
    "display.redraw_period_3_h": "3\u00a0h",
    "display.redraw_period_6_h": "6\u00a0h",
    "display.redraw_period_12_h": "12\u00a0h",
    "display.redraw_period_cost":
        "Un nouvel avion apparaît au plus tard après %s\u00a0; un changement de "
        "réglage au plus tard après %s.",
    "display.redraw_period_cost_only_period":
        "Un nouvel avion apparaît au plus tard après %s.",
    "display.redraw_period_no_effect":
        "Cette durée n’est pas plus longue que la fréquence de connexion au serveur\u00a0: "
        "rien ne change.",
    # The two gauges: "#" is the quantity's place in both, and the unit
    # is always whole minutes in both languages, which keeps these
    # sentences free of a plural form. U+00A0 between the number and
    # its unit, as layout.duration_text() does for its French branch.
    "display.a_plane_reaches_the_frame_at_most_min_later":
        "Un avion apparaît sur le cadre au plus # min plus tard.",
    # The two absolute-figure wordings, singular and plural both — a
    # days count of 1 is reachable (a nearly empty battery).
    "display.day_of_battery_left_from_this_frame_s_own":
        "≈ # jour d’autonomie restante, d’après les relevés "
        "récents de ce cadre.",
    "display.days_of_battery_left_from_this_frame_s_own":
        "≈ # jours d’autonomie restante, d’après les relevés "
        "récents de ce cadre.",
    "display.not_enough_battery_history_yet_to_say_how_long":
        "Pas encore assez d’historique de batterie pour dire combien "
        "de temps dure une charge.",
    "display.while_the_screen_is_off_the_frame_wakes_every":
        "Quand l’écran est éteint, le cadre se réveille toutes les %s "
        "à la place.",
    # "%d" is the saved cadence, filled server-side; "#" is the
    # proposed one, filled client-side as the slider moves. The
    # relative clause names both cadences rather than a ratio, so it
    # carries no decimal at all.
    "display.this_setting_wakes_the_frame_every_min_instead":
        "Ce réglage réveille le cadre toutes les # min au lieu de toutes "
        "les %d min.",

    # --- Save --------------------------------------------------------
    # Symbolic notation ("≈" plus a placeholder already localized by its
    # caller), identical in both languages — not a missed translation,
    # listed in test_i18n.py's _UNCHANGED_IN_FRENCH cognate set.

    # The save bar's words: the "Saving…" progressive shares the
    # "Enregistrer" verb and the "Vérification en cours…" ellipsis style above.
    "display.saving": "Enregistrement…",
    "display.unsaved_changes": "Modifications non enregistrées",
    "display.leave_title": "Quitter sans enregistrer\u00a0?",
    "display.leave_text": "Vos modifications ne sont pas encore enregistrées.",
    "display.leave_save": "Enregistrer et quitter",
    "display.leave_discard": "Quitter sans enregistrer",
    "display.leave_stay": "Rester ici",
    "display.leave_save_only": "Enregistrer",
    "display.leave_stays_note": "Après l’enregistrement, vous restez sur cette page.",
    "display.unsaved_changes_in": "Modifications non enregistrées\u00a0:",

    # --- Field-level validation errors ------------------------------
    "display.that_is_not_one_of_the_available_choices":
        "Ce n’est pas l’un des choix disponibles.",
    "display.that_switch_sent_an_unexpected_value":
        "Cet interrupteur a envoyé une valeur inattendue.",
    "display.enter_a_whole_number_of_seconds_between_60_and":
        "Entrez un nombre entier de secondes entre 60 et 3600.",
    "display.quiet_hours_same_time":
        "Le début et la fin doivent être deux heures différentes.",
    "display.enter_a_time_as_hh_mm_for_example_23_00":
        "Entrez une heure au format HH:MM, par exemple 23:00.",
    "display.that_link_is_too_long_or_conflicts_with_the":
        "Ce lien est trop long, ou entre en conflit avec l’option de "
        "déconnexion ci-dessous.",

    # --- Time zone field and its readout clause ----------------------
    "display.timezone_label": "Fuseau horaire",
    "display.quiet_hours_zone_note":
        "Les heures calmes suivent le fuseau horaire choisi dans {card}.",
    "display.timezone_invalid": "Choisissez un fuseau horaire dans la liste.",
    "display.timezone_invalid_toast":
        "Fuseau horaire non enregistré — Choisissez-en un dans la liste. "
        "Rien n’a été appliqué.",
    "display.readout_zone_clause": "heure de {zone}",
    "display.timezone_opt_paris": "Métropole (Paris)",
    "display.timezone_opt_martinique": "Martinique",
    "display.timezone_opt_guadeloupe": "Guadeloupe",
    "display.timezone_opt_french_guiana": "Guyane",
    "display.timezone_opt_reunion": "La Réunion",
    "display.timezone_opt_mayotte": "Mayotte",
    "display.timezone_opt_saint_pierre_miquelon": "Saint-Pierre-et-Miquelon",
    "display.timezone_opt_tahiti": "Polynésie française (Tahiti)",
    "display.timezone_opt_new_caledonia": "Nouvelle-Calédonie",
    "display.timezone_opt_wallis_futuna": "Wallis-et-Futuna",
}
