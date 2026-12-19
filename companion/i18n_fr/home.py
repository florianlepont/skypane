# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-only
"""French strings for the Home page (companion/pages/home_page.py).
Every entry is migrated onto a stable message id: the source-side
Message is declared where the English constant already lives
(companion/pages/home_page.py, companion/frame_state.py,
companion/ui/base.py), never here — this module only carries each id's
French translation.

Deliberately absent: "Home" — companion/i18n_fr/nav.py already owns
that id, and home_page.py's page-title render site reuses that Message
rather than redeclaring it (the auto-merge package raises ValueError on
a duplicate id across sibling modules).

Copy follows sentence case, the typographic apostrophe (U+2019,
never a straight quote), and a non-breaking space (U+00A0) before
":" ";" "?" "!".
"""

MESSAGES = {
    "home.the_picture_currently_on_the_frame":
        "L’image actuellement affichée sur le cadre",
    "home.the_picture_currently_on_the_frame_flight":
        "L’image actuellement affichée sur le cadre\u00a0: %s",
    "home.the_server_saves_a_copy_of_each_picture_it":
        "Le serveur conserve une copie de chaque image envoyée au cadre ; "
        "la plus récente apparaîtra ici.",

    "home.departing": "Au départ",
    "home.arriving": "À l’arrivée",
    "home.overhead": "Au-dessus",

    # Reconciled to the same French key the frame-strip headline
    # consumer (companion/layout.py's frame_strip_html()) renders
    # live — grammatical agreement matches that shared context, not
    # a re-derivation of this page's own former wording.
    "home.next_update": "Prochain rafraîchissement %s",
    "home.expected_since": "Mise à jour en retard · attendue à %s",

    # companion/layout.py's own frame_strip_html(), keyed here for
    # the same shared-catalogue reason as the entry above.
    "home.change_the_schedule": "Modifier l’horaire",

    "home.frame": "Cadre",

    "home.frame_state": "État du cadre",
    "home.state_title_quiet_hours": "Heures calmes",
    "home.cadence_info":
        "Le cadre dort entre deux mises à jour pour économiser sa batterie\u00a0: "
        "il se réveille environ toutes les %s, il ne se rafraîchit donc pas en continu.",
    "home.cadence_info_label": "À propos des mises à jour",
    "home.next_picture": "Image suivante %s",
    "home.cadence_rule": "Le cadre change d’image toutes les %s",
    "home.cadence_rule_short": "Toutes les %s",
    "home.cadence_no_interval":
        "Pour économiser sa batterie, le cadre dort entre deux mises à jour\u00a0: "
        "il ne se rafraîchit donc pas en continu.",
    "home.switches": "Commandes du cadre",
    "home.edit_quiet_hours": "Modifier les heures calmes (%s)",
    "home.use_quiet_hours": "Utiliser les heures calmes",
    "home.save_quiet_hours": "Enregistrer les heures calmes",
    "home.quiet_hours_zone_sentence": "Fuseau\u00a0: {zone}. Changer dans {card}.",
    "home.quiet_hours_zone_sentence_photo": "Fuseau\u00a0: {zone}.",
    "home.quiet_intro": "Quand l’écran doit-il se reposer\u00a0?",
    "home.quiet_presets_label": "Préréglages des heures calmes",
    "home.quiet_or_choose": "Ou choisir ses heures",
    "home.quiet_switch_caption_on": "L’écran se repose pendant les heures choisies.",
    "home.quiet_switch_caption_off": "L’écran reste actif jour et nuit.",
    "home.panel_screen_title": "Écran éteint",
    "home.panel_screen_text":
        "Le cadre économise sa batterie\u00a0: il ne vérifie plus le serveur que "
        "toutes les %d minutes. Rallumez-le ici, il reprend à son prochain contact.",
    "home.panel_quiet_title": "Heures calmes activées",
    "home.panel_quiet_text":
        "De %s à %s, le cadre dort et ne vérifie pas le serveur. Pour le réveiller, "
        "appuyez sur n’importe quel bouton au dos du cadre.",
    "home.panel_quiet_back": "Au dos",
    "home.panel_battery_title": "Batterie",
    "home.panel_battery_life": "Autonomie estimée",
    "home.panel_battery_days": "environ %d jours",
    "home.panel_battery_one_day": "environ 1 jour",
    "home.panel_battery_under_day": "moins d’un jour",
    "home.panel_battery_unknown": "Pas encore assez de mesures",
    "home.panel_battery_low_note":
        "Le cadre vérifie le serveur toutes les %d minutes, sans accélérer après vos "
        "changements. Pensez à le recharger.",
    "home.panel_battery_critical_note":
        "Le cadre ne vérifie plus le serveur qu’une fois par heure. Rechargez-le "
        "pour qu’il reprenne.",
    "home.panel_every": "toutes les",
    "home.panel_got_it": "Compris",
    "home.panel_close": "Fermer",
    "home.battery_label": "Batterie",
    "home.battery_low": "Faible",
    "home.battery_critical": "Très faible",
    "home.battery_row_percent": "%d\u00a0%%",
    "home.battery_row_none": "Aucune mesure pour l’instant",
    "home.action_needed": "Un élément demande votre attention",

    "home.see_all_flights": "Voir tous les vols",
    "home.no_flights_yet": "Aucun vol pour l’instant.",
    "home.the_first_aircraft_the_frame_detects_on_the":
        "Le premier avion détecté par le cadre sur la piste surveillée "
        "apparaîtra ici.",
    "home.pill_settings": "Réglages",
    "home.pill_quiet_off": "Heures calmes\u00a0· Éteintes",
    "home.flight_heading": "Dernier vol",
    "home.flight_detected": "Détecté %s",
    "home.strip_heading": "Derniers vols",
    "home.strip_arrival": "Arrivée",
    "home.strip_departure": "Décollage",
    "home.strip_age_days": "%d j",

    "home.stats_day": "Jour",
    "home.stats_week": "Semaine",
    "home.stats_today": "Auj.",
    "home.stats_flights_today": "vols aujourd’hui",
    "home.stats_flight_today": "vol aujourd’hui",
    "home.stats_flights_week": "vols en 7 jours",
    "home.stats_flight_week": "vol en 7 jours",
    "home.stats_arrivals": "%d arrivées",
    "home.stats_arrival": "%d arrivée",
    "home.stats_departures": "%d départs",
    "home.stats_departure": "%d départ",
    "home.stats_most_seen": "la plus vue · %d",
    "home.stats_new_airlines": "nouvelles compagnies",
    "home.stats_new_airline": "nouvelle compagnie",
    "home.stats_timeline_label": "Vols par heure de la journée",
    "home.stats_mon": "Lun",
    "home.stats_tue": "Mar",
    "home.stats_wed": "Mer",
    "home.stats_thu": "Jeu",
    "home.stats_fri": "Ven",
    "home.stats_sat": "Sam",
    "home.stats_sun": "Dim",

    "home.device_no_image_heading": "Pas encore d’image",
    "home.device_no_image_body":
        "La première image apparaîtra après une vérification ou le premier "
        "réveil du cadre.",

    "home.notice_explain_not_seen":
        "Votre cadre n’a pas encore contacté SkyPane.",
    "home.notice_explain_low_battery":
        "La batterie de votre cadre est faible.",
    "home.notice_explain_no_contact":
        "Votre cadre n’est plus en contact avec le serveur.",
    "home.notice_line_battery": "Batterie du cadre à %d %%",
    "home.notice_line_charging": "Le cadre est peut-être en charge.",
    "home.notice_line_last_contact": "Dernier contact : %s",
    "home.notice_tip_low_battery": "Rechargez-le ou branchez-le.",
    "home.notice_tip_not_seen":
        "Vérifiez qu’il est alimenté, s’il reste muet, contactez un "
        "administrateur.",
    "home.notice_tip_no_contact":
        "Vérifiez son alimentation et votre Wi-Fi, s’il reste muet, contactez "
        "un administrateur.",
    "home.notice_contact_label": "Contacter un administrateur",
    "home.notice_mail_subject": "SkyPane : aide pour le cadre %s (%s)",
    "home.notice_mail_body":
        "Bonjour,\n\nMon cadre %s affiche l’état %s dans SkyPane.\n%s\nPouvez-vous "
        "regarder ?\n",

    "home.photo_empty_text": "Ce cadre affichera vos photos",
    "home.photo_empty_label": "Aucune photo pour l’instant",
    "home.photo_pill": "Photos",
    "home.photo_coming_soon": "L’envoi de photos arrive bientôt.",
}
