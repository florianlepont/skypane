# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-only
"""French strings for a frame's "Change Wi-Fi" row, in Frame settings and in
the Console. The source-side Message for each id is declared in
companion/pages/wifi_change_card.py.
"""

MESSAGES = {
    "wifi_change.group": "Wi-Fi",
    "wifi_change.row": "Changer de Wi-Fi",
    "wifi_change.pending_title": "Changement demandé",
    "wifi_change.pending_detail_at":
        "Le cadre affichera son écran de configuration à sa prochaine connexion, "
        "vers %s. Suivez alors les instructions sur le cadre.",
    "wifi_change.pending_detail":
        "Le cadre affichera son écran de configuration à sa prochaine connexion. "
        "Suivez alors les instructions sur le cadre.",
    "wifi_change.pill": "En attente",
    "wifi_change.flash_requested":
        "Demande de reconfiguration envoyée — "
        "Le cadre affichera son écran Wi-Fi à sa prochaine connexion.",
    "wifi_change.cancel": "Annuler la demande",
    "wifi_change.unsupported": "Ce cadre doit d’abord être mis à jour.",
    "wifi_change.console_detail_at":
        "Le cadre ouvre son écran de configuration à sa prochaine connexion (vers %s).",
    "wifi_change.console_detail":
        "Le cadre ouvre son écran de configuration à sa prochaine connexion.",
    "wifi_change.console_pending_at":
        "Demandé par %s à %s · écran de configuration vers %s.",
    "wifi_change.console_pending":
        "Demandé par %s à %s · écran de configuration à la prochaine connexion.",
    "wifi_change.setup_title": "En attente du cadre",
    "wifi_change.setup_detail":
        "L’écran de configuration est ouvert sur le cadre. En attente de sa reconnexion.",
    "wifi_change.back_detail": "Reconnecté à un réseau à %s.",
    "wifi_change.console_aria": "Changer de Wi-Fi\u00a0: %s",
    "wifi_change.console_cancel_aria": "Annuler la demande de changement de Wi-Fi\u00a0: %s",
}
