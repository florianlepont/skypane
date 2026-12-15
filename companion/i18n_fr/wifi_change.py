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
    "wifi_change.refused_title": "Mot de passe incorrect",
    "wifi_change.refused_detail": "À %s. Le cadre est resté sur l’ancien Wi-Fi.",
    "wifi_change.refused_pill": "Refusé",
    "wifi_change.retry": "Réessayer la configuration",
    "wifi_change.ack": "J’ai compris",
    "wifi_change.joined_title": "Wi-Fi connecté",
    "wifi_change.joined_detail": "À %s. Le cadre utilise maintenant le nouveau réseau.",
    "wifi_change.joined_pill": "Connecté",
    "wifi_change.console_refused":
        "Mot de passe incorrect à %s. Le cadre est resté sur l’ancien Wi-Fi.",
    "wifi_change.console_reason": "Raison Wi-Fi\u00a0: %s",
    "wifi_change.console_joined": "Nouveau Wi-Fi à %s. Le cadre l’utilise maintenant.",
    "wifi_change.console_retry": "Réessayer",
    "wifi_change.console_ack_detail": "Retire l’alerte et le bandeau du cadre.",
}
