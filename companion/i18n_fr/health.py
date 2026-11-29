# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-only
"""French strings for companion/layout.py's language-aware date
helpers and for the Health page (companion/pages/health_page.py),
companion/health_signals.py and companion/battery_chart.py. Every entry
is migrated onto a stable message id: the source-side Message is
declared where the English constant already lives, never here — this
module only carries each id's French translation. A handful of ids
(e.g. "health.resolve", "health.count") are shared by more than one
call site on the Health page — one catalogue entry, several readers.

Copy follows sentence case, the typographic apostrophe (U+2019,
never a straight quote), and a non-breaking space (U+00A0) before
":" ";" "?" "!". The relative-age connector and quantity strings
below additionally carry a real U+00A0 between a number and its
unit (e.g. "il y a 1\u00a0j").
"""

MESSAGES = {
    # companion/layout.py's relative_age_text()/local_clock_text() —
    # the copy lives here rather than as a layout.py literal so it
    # stays with the rest of the French catalogue.
    "health.just_now": "à l’instant",
    "health.ago": "il y a %s",

    # The same ladder read forwards, for layout.relative_future_text().
    # The connector and the under-a-minute collapse sit here, beside
    # the past form's own, and not as a literal in the script that
    # ticks these elements, which is what lets that script carry no
    # French at all. The quantity strings carry the same real U+00A0
    # between the number and the unit (e.g. "dans 4\u00a0min").
    "health.in_a_moment": "dans un instant",
    "health.in": "dans %s",

    # The same ladder again, this time as nine complete wordings
    # rather than as a connector plus a unit.
    # companion/static/relative-time.js rewrites these elements once a
    # second, so the wordings have to exist client-side; they are
    # rendered onto <body> and read back with getAttribute(), which is
    # what lets that script carry no French at all — the four English
    # forms above are its no-attribute fallbacks.
    #
    # "#" is where the number goes, never "%s": these strings reach the
    # browser as attribute values, and a stray "%s"/"%d"/"{}" here would
    # fail the harness's own scan. A wording with no "#" in it takes no
    # number at all, which is how French's collapsed sub-minute bucket
    # ("à l’instant", "dans un instant") stays data rather than a
    # branch in the script. These cannot drift from
    # layout.relative_age_text()/relative_future_text(): a test fills
    # each one with the quantity _age_bucket() picks and asserts
    # equality against those functions, in both languages, per bucket.
    "health.s_ago": "à l’instant",
    "health.m_ago": "il y a # min",
    "health.h_ago": "il y a # h",
    "health.d_ago": "il y a # j",
    "health.in_s": "dans un instant",
    "health.in_m": "dans # min",
    "health.in_h": "dans # h",
    "health.in_d": "dans # j",

    # What a countdown reads once its instant has passed — neutral,
    # and never a warning word.
    "health.waiting": "en attente…",

    # --- Page header / purpose / freshness (health_page.py) -----------
    "health.updating": "Mise à jour…",

    # --- Anomaly banner --------------------------------------------
    "health.something_needs_attention_check_the_tiles_below":
        "Quelque chose demande votre attention — vérifiez les lignes ci-dessous.",
    "health.warning": "avertissement",
    "health.error": "erreur",
    "health.issue": "problème",
    "health.device_check_in_is_stale": "Le cadre ne répond plus.",
    "health.fleet_database_unavailable":
        "Base de données de la flotte indisponible\u00a0: les fichiers "
        "d’appareils historiques sont utilisés.",
    "health.flight_data_is_stale": "Données de vol anciennes.",
    "health.battery_level_is_low": "Niveau de batterie bas.",
    "health.battery_dropped_abnormally":
        "Baisse anormale de batterie.",
    "health.data_sources_disagreed_recently":
        "Les sources ont divergé récemment.",
    "health.some_airlines_are_unidentified": "Compagnies non identifiées.",
    "health.all_data_sources_failed": "Toutes les sources ont échoué.",

    # --- Source-fault landing block ---------------------------------
    "health.ads_b_source_outage": "Panne de source ADS-B",
    "health.the_frame_s_alert_badge_is_showing_because":
        "Le badge d’alerte du cadre s’affiche parce qu’aucune source ADS-B "
        "configurée (%s) n’a répondu lors du dernier passage du pipeline — "
        "il s’agit d’une panne de source de données, pas d’un problème matériel.",

    # --- Frame connection / flight data / sources rows ------------------
    "health.last_aircraft_detected": "Dernier avion détecté",
    "health.checking_in_normally": "Se connecte normalement",
    "health.has_not_checked_in_for_a_while": "N’a pas répondu depuis un moment",
    "health.has_not_checked_in_for_a_long_time": "N’a pas répondu depuis longtemps",
    # The frame's own held state, the neutral "off" device_state —
    # never a warning.
    "health.asleep_for_quiet_hours": "En veille pendant les heures calmes",
    "health.running_on_schedule": "Fonctionne comme prévu",
    "health.a_little_behind": "Un peu en retard",
    "health.has_not_run_for_a_long_time": "N’a pas fonctionné depuis longtemps",
    # The pipeline's real never-ran state.
    "health.no_detection_yet": "Aucune détection pour l’instant.",
    "health.the_frame_has_not_reported_a_flight_since_it":
        "Le cadre n’a signalé aucun vol depuis son démarrage.",
    "health.sources_agree": "Les sources concordent",
    "health.sources_disagreed_recently": "Les sources ont divergé récemment",
    "health.nothing_to_compare_yet": "Rien à comparer pour l’instant",
    "health.this_appears_once_the_frame_has_recorded_at":
        "Ceci apparaît une fois que le cadre a enregistré au moins un vol.",
    "health.both_agree": "Les deux concordent",
    "health.only_one_saw_it": "Une seule l’a vu",
    "health.they_disagree": "Elles se contredisent",

    # --- Flight identification row ---------------------------------------
    # The singular sibling of the line above. A window holding
    # exactly one detection reads "1 events" in English and
    # "1 événements" here; only the noun loses its "s" (the day count
    # is a fixed 30, so it never needs a singular form of its own).

    # --- Battery trend section -------------------------------------------
    "health.battery": "Batterie",
    "health.low_battery_pct": "Batterie faible \u2014 %d\u00a0%%",
    "health.battery_unit_group": "Unité du graphique de batterie",
    "health.battery_unit_percent": "Pourcentage",
    "health.battery_unit_voltage": "Tension",
    "health.battery_last_90_days": "90 derniers jours",
    "health.battery_daily_averages": "Moyennes quotidiennes",
    "health.daily_average_reading": "%s — moyenne quotidienne (%d relevé)",
    "health.daily_average_readings": "%s — moyenne quotidienne (%d relevés)",
    "health.daily_average": "%s — moyenne quotidienne",
    # The drawn low-battery threshold's legend. The connector stays
    # the "—" every other label in this section uses, and the real
    # U+00A0 sits before the "%%" as it does above.
    "health.low_battery_mv":
        "Batterie faible \u2014 %d mV (\u2248 %d\u00a0%%)",
    "health.latest_readings": "%d derniers relevés",
    "health.no_battery_readings_yet": "Aucun relevé de batterie pour l’instant.",
    "health.no_battery_telemetry_recorded_yet_check_back":
        "Aucune télémétrie de batterie enregistrée pour l’instant — "
        "revenez après la prochaine vérification de l’appareil.",
    # The Battery card (companion/battery_card.py).
    "health.battery_low": "Le niveau est bas",
    "health.battery_level_group": "Niveau et tension de la batterie",
    "health.battery_last_reading": "Dernier relevé",
    "health.battery_col_time": "Heure",
    "health.battery_col_level": "Niveau",
    "health.battery_latest": "Dernier",
    "health.battery_chart_empty": "Pas encore assez de relevés pour une courbe",
    "health.battery_chart_empty_body":
        "La courbe apparaît à partir de %d relevés. %d pour l’instant.",
    "health.low_battery_off_range":
        "Batterie faible\u00a0: %d mV (\u2248 %d\u00a0%%), sous la plage affichée",
    "health.low_battery_off_range_pct":
        "Batterie faible\u00a0: %d\u00a0%%, sous la plage affichée",
    "health.battery_readings_heading": "Relevés (%d)",

    # --- Health rows (companion/health_rows.py, health_page.py) ----------
    # The four state words are spoken, never shown: each row's icon shape
    # carries the state visually.
    "health.row_state_ok": "Normal",
    "health.row_state_warn": "À surveiller",
    "health.row_state_error": "Problème",
    "health.row_state_off": "Neutre",
    "health.row_battery": "Batterie",
    "health.row_flight_data": "Données de vol",
    "health.row_sources": "Sources de données",
    "health.row_battery_ok": "Niveau normal",
    "health.row_battery_warn": "Baisse plus rapide que prévu",
    "health.row_backup_ok": "À jour",
    "health.row_backup_warn": "En retard",
    "health.row_no_readings": "Aucun relevé pour l’instant",
    "health.row_no_check_in": "Aucune connexion pour l’instant",
    "health.row_unavailable": "Indisponible",
    "health.row_next_wake": "Prochain réveil",
    "health.row_last_run": "Dernière exécution",
    "health.tile_server": "Serveur",
    # System view: the Battery history topic (frames and download links).
    "health.tile_battery_history": "Historique de batterie",
    "health.battery_history_frames": "%d cadres",
    "health.battery_history_frame": "1 cadre",
    "health.battery_history_clean_from": "Cadre actif propre depuis le %s",
    "health.battery_history_no_clean":
        "Cadre actif : pas encore d’instant de coupure",
    "health.battery_history_download": "Télécharger",
    "health.battery_history_download_frame":
        "Télécharger l’historique de batterie de %s",
    "health.battery_history_download_type":
        "Télécharger l’historique de batterie de tous les cadres %s",
    "health.battery_history_download_all":
        "Télécharger l’historique de batterie de toute la flotte",
    "health.battery_history_type": "Tous les cadres %s",
    "health.battery_history_all": "Toute la flotte",
    "health.battery_history_retired": "Retiré",
    # Real U+00A0 between each figure and its unit or sign.
    "health.row_battery_value": "%d\u00a0%% · %d\u00a0mV",
    "health.row_no_disagreement": "Aucun désaccord",
    "health.row_one_disagreement": "1\u00a0désaccord",
    "health.row_n_disagreements": "%d\u00a0désaccords",
    "health.row_to_resolve": "%d à résoudre",
    # System page cards. Real U+00A0 before "%" and before the colon.
    "health.sys_last_detection": "Dernière détection",
    "health.sys_both_note":
        "Les deux sources de données de vol du cadre ont choisi le même avion.",
    "health.sys_only_one_note":
        "Une seule des deux sources a renvoyé un avion à ce cycle.",
    "health.sys_disagree_note": "Les deux sources ont choisi des avions différents.",
    "health.sys_identified": "%s\u00a0%% des vols identifiés",
    "health.sys_identified_short": "%s\u00a0%% identifiés",
    "health.sys_window": "%d derniers jours\u00a0: %d vols",
    "health.sys_window_one": "%d derniers jours\u00a0: 1 vol",
    "health.sys_src_fresh": "Trajet trouvé à l’instant",
    "health.sys_src_cached": "Trajet repris d’une recherche précédente",
    "health.sys_src_airline": "Seule la compagnie est connue",
    "health.sys_src_manual": "Nommée par le propriétaire",
    "health.sys_src_miss": "Rien trouvé",
    "health.sys_src_other": "Autres cas",
    "health.row_nothing_to_resolve": "Rien à résoudre",

    # --- Screen / Server & data group headings ---------------------------
    "health.screen": "Écran",

    # --- Unresolved-prefix registry / filter bar --------------------------
    "health.airlines_we_could_not_name": "Compagnies non identifiées",
    # This note is one sentence; the instruction clause is in the
    # read-only note detail entry below.
    "health.of_shown": "%d sur %d affichés",
    "health.clear": "Effacer",
    "health.prefix": "Préfixe",
    "health.count": "Nombre",
    # These two keys are also read by
    # airlines_page.RESOLVE_CONTEXT_LABELS (the resolve dialog's <dt>
    # labels) — one catalogue entry, several readers.
    "health.first_seen": "Première fois",
    "health.last_seen": "Dernière fois",
    "health.example_callsign": "Exemple d’indicatif",

    # --- Resolution-statistics table --------------------------------------
    "health.how_well_we_name_flights": "Identification",
    # Kept as an unformatted "%d" template, exactly like the English
    # source constant.
    "health.no_flights_in_the_last_days": "Aucun vol depuis %d jours",
    "health.the_frame_has_not_recorded_a_detection_in_this":
        "Le cadre n’a enregistré aucune détection sur cette période. "
        "Elle apparaîtra ici après le prochain réveil.",
    "health.other": "Autre",
    "health.a_route_source_this_page_does_not_recognise_or":
        "Une source de trajet que cette page ne reconnaît pas, ou "
        "aucune n’a été enregistrée — comptabilisée ici afin que le "
        "total corresponde toujours à chaque événement de la période.",
    "health.source": "Source",
    "health.description": "Description",
    "health.fresh_lookup": "Recherche fraîche",
    "health.a_live_lookup_in_the_route_database_resolved_a":
        "Une recherche en direct dans la base de trajets a résolu un "
        "trajet complet ce cycle.",
    "health.cached_hit": "Résultat en cache",
    "health.a_previously_cached_route_was_reused_sparing_a":
        "Un trajet précédemment mis en cache a été réutilisé, évitant "
        "une requête réseau.",
    "health.airline_only": "Compagnie seulement",
    "health.the_route_database_had_no_route_but_the":
        "La base de trajets n’avait aucun trajet, mais le préfixe ICAO "
        "de l’indicatif a identifié la compagnie grâce à la table de "
        "préfixes statique.",
    "health.miss": "Échec",
    "health.neither_the_route_database_nor_the_static":
        "Ni la base de trajets ni la table de préfixes statique n’ont "
        "rien résolu pour cet indicatif, il apparaît donc dans la liste "
        "Compagnies non identifiées ci-dessus.",
    "health.manual": "Manuel",
    "health.the_operator_resolved_this_callsign_s_prefix_by":
        "L’opérateur a résolu à la main le préfixe de cet indicatif, "
        "depuis l’interface web companion.",

    # --- Off-box backup card --------------------------------------
    "health.off_box_backup": "Sauvegarde hors serveur",
    "health.last_off_box_backup": "Dernière sauvegarde hors serveur",
    # A real U+00A0 between the number and "jours".
    "health.no_off_box_backup_in_the_last_3_days":
        "Aucune sauvegarde hors serveur depuis 3 jours.",
    "health.no_off_box_backup_has_been_pulled_yet":
        "Aucune sauvegarde hors serveur n’a encore été récupérée.",
    # layout.concise_timestamp_html()'s own fallback parameter — this
    # card's one non-quantity, non-page-specific string; its only call
    # site across the app.
    "health.never": "jamais",

    # --- Degrade-not-raise fallback --------------------------------------
    "health.health_history_is_temporarily_unavailable_check":
        "L’historique d’état est temporairement indisponible — "
        "consultez les journaux du service companion.",

    # --- A selected device other than the live frame ---------------------
    "health.device_empty_heading": "Ce cadre ne s’est pas encore connecté",
    "health.device_empty_body":
        "Les relevés de batterie apparaîtront après son premier réveil. Vérifiez "
        "qu’il est allumé et à portée du Wi-Fi.",
    "health.device_battery_empty_heading": "Aucune mesure de batterie",
    "health.device_battery_empty_body": "Affichée après la première connexion.",

    # Route directories (Health page). Real U+00A0 before "%" and before
    # the colon.
    "health.rd_directories": "Annuaires de routes",
    "health.rd_answered_by": "Répondu par",
    "health.rd_vrs_name": "Données VRS",
    "health.rd_vrs_role": "Interrogées en premier",
    "health.rd_adsbdb_role": "Utilisé quand le premier n’a pas de route",
    "health.rd_reachable": "Joignable",
    "health.rd_not_reachable": "Injoignable",
    "health.rd_no_request": "Aucune requête pour l’instant",
    "health.rd_no_request_note":
        "Affichée après la première recherche envoyée à cet annuaire.",
    "health.rd_last_answer": "Dernière réponse",
    "health.rd_last_24h": "Dernières 24\u00a0h",
    "health.rd_lookups": "Recherches %d",
    "health.rd_found": "Route trouvée",
    "health.rd_failed": "En échec",
    "health.rd_percent": "%d\u00a0%%",
    "health.rd_never": "jamais",
    "health.rd_no_answers": "Aucune route d’un annuaire sur les %d derniers jours",
    "health.rd_no_answers_note":
        "Affichée dès qu’un vol reçoit sa route de l’un des annuaires.",
}
