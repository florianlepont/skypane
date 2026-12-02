# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-only
"""French strings of the Diagnostics block on a frame's page in the Fleet
console. The source-side Message for each id is declared in
companion/console/fleet_view.py and companion/pages/diag_card.py; this module
only carries the French.
"""

MESSAGES = {
    "diag_admin.heading": "Diagnostic",
    "diag_admin.row_diagnostics": "Diagnostic",
    "diag_admin.not_reported": "Non communiqué par ce firmware",
    "diag_admin.not_reported_hint":
        "Ce cadre n’envoie pas encore de diagnostic.",
    "diag_admin.refused_one": "1 rapport refusé",
    "diag_admin.refused_many": "%d rapports refusés",
    "diag_admin.refused_last": "Dernier refus %s",
    "diag_admin.unavailable": "Indisponible pour le moment",
    "diag_admin.last_report": "Dernier rapport",
    "diag_admin.last_restart": "Dernier redémarrage",
    "diag_admin.restart_normal": "Démarrage normal",
    "diag_admin.restart_unexpected": "Redémarrage inattendu",
    "diag_admin.restart_crash": "Plantage à l’étape %s",
    "diag_admin.restarts_one": "%d redémarrage",
    "diag_admin.restarts_many": "%d redémarrages",
    "diag_admin.memory": "Mémoire libre minimale",
    "diag_admin.memory_internal": "Interne %s",
    "diag_admin.memory_external": "Externe %s",
    "diag_admin.wifi": "Connexion Wi-Fi",
    "diag_admin.wifi_none": "Aucune déconnexion enregistrée",
    "diag_admin.wifi_channel": "Canal %d",
    "diag_admin.wakes": "Réveils échoués récents",
    "diag_admin.wakes_none": "Aucun",
    "diag_admin.wake_item": "%s, attente %d",
    "diag_admin.screen": "Écran",
    "diag_admin.screen_ok": "Aucun défaut",
    "diag_admin.screen_faults": "Occupé %d \u00b7 Pilote %d",
    "diag_admin.unknown": "Non communiqué",
    "diag_admin.code_only": "code\u00a0%d",
    "diag_admin.name_code": "%s (code\u00a0%d)",
}
