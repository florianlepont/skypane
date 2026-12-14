# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-only
"""French strings for the release policy page: the promote confirmation, the
resume and critical confirmations and the result toasts. The source-side
Message of each id is declared in companion/release_policy.py and
companion/pages/release_policy_card.py.

Copy follows sentence case, the typographic apostrophe (U+2019, never a
straight quote) and a non-breaking space (U+00A0) before ":" ";" "?" "!".
"""

MESSAGES = {
    "release_policy.owner_note": "Note pour les propriétaires",
    "release_policy.no_note": "La version n’a pas de note.",
    "release_policy.note_help":
        "Reprise telle quelle du message de la version, quelle que soit sa langue. "
        "Elle n’est pas modifiable ici.",

    "release_policy.promote_title": "Promouvoir %s ?",
    "release_policy.promote_sentence":
        "Les cadres en mise à jour automatique l’installent à leur prochain réveil "
        "autorisé ; les autres demandent d’abord l’accord de leur propriétaire.",
    "release_policy.count_auto": "Installation automatique : %d",
    "release_policy.count_ask": "Demande préalable : %d",
    "release_policy.promote_button": "Promouvoir",
    "release_policy.promote_later":
        "Vous pouvez mettre la version en pause ou annuler la promotion à tout moment.",
    "release_policy.critical_stays":
        "Elle s’installe même sur les cadres qui demandent d’abord, mais jamais sur "
        "batterie faible ni pendant les heures calmes.",
    "release_policy.marked_critical": "Marquée critique",

    "release_policy.resume_title": "Reprendre %s ?",
    "release_policy.resume_sentence":
        "Les cadres pourront de nouveau se voir proposer cette version.",
    "release_policy.resume_breaker":
        "Elle s’est mise en pause après des échecs. La reprise efface ces échecs et les "
        "essais de chaque cadre sur cette version, qui repart de zéro.",
    "release_policy.resume": "Reprendre",

    "release_policy.critical_title": "Marquer %s comme critique ?",
    "release_policy.critical_button": "Marquer comme critique",

    "release_policy.chip_promoted": "Promue",
    "release_policy.chip_paused": "En pause",
    "release_policy.chip_critical": "Critique",

    "release_policy.rollout_live": "Déploiement en cours",
    "release_policy.rollout_done": "Déploiement terminé",
    "release_policy.rollout_paused": "Déploiement en pause",
    "release_policy.rollout_stopped": "Déploiement arrêté",
    "release_policy.rollout_up": "%s cadres à jour",
    "release_policy.rollout_no_frames": "Aucun cadre de ce type pour le moment.",
    "release_policy.rollout_aria":
        "Avancement du déploiement\u00a0: %d à jour, %d en erreur, %d en attente",
    "release_policy.pill_up": "%d à jour",
    "release_policy.pill_waiting": "%d en attente",
    "release_policy.pill_error": "%d en erreur",

    "release_policy.empty_title": "Aucune version promue",
    "release_policy.empty_detail":
        "Les cadres en mode automatique ne reçoivent rien tant que vous n’en promouvez pas une.",
    "release_policy.promote_label": "Version à déployer",
    "release_policy.promote_named": "Promouvoir %s",
    "release_policy.choose_other": "Choisir une autre version",
    "release_policy.promote_selected": "Promouvoir la version choisie",
    "release_policy.newest": "Dernière",
    "release_policy.key_release": "Version",
    "release_policy.key_released": "Sortie",
    "release_policy.key_running": "Cadres qui l’utilisent",
    "release_policy.value_running": "%d sur %d",
    "release_policy.key_effect": "Effet",
    "release_policy.frames_running": "Cadres qui l’utilisent\u00a0: %d sur %d",
    "release_policy.no_candidates": "Aucune version ne peut être promue pour le moment.",
    "release_policy.critical_label": "Version critique",
    "release_policy.critical_detail":
        "S’installe même sur les cadres qui demandent d’abord, jamais sur batterie faible "
        "ni pendant les heures calmes.",

    "release_policy.policy_label": "Politique de version",
    "release_policy.row_promoted": "Promue",
    "release_policy.row_breaker": "Disjoncteur",
    "release_policy.breaker_value": "%d\u00a0h · %d/%d propriétaires en échec",
    "release_policy.pause": "Mettre en pause",
    "release_policy.clear": "Arrêter la promotion",
    "release_policy.resume_clear": "Reprendre et effacer les échecs",
    "release_policy.paused_title": "%s est en pause",
    "release_policy.paused_detail":
        "Plus aucune offre, même pour les cadres qui l’avaient déjà reçue.",
    "release_policy.trip_title": "Mise en pause automatique",
    "release_policy.trip_detail":
        "%d propriétaires différents ont eu un cadre en échec dans les %d\u00a0h "
        "suivant la promotion.",
    "release_policy.paused_label": "Versions en pause",
    "release_policy.paused_by_admin": "Mise en pause par un administrateur",
    "release_policy.paused_by_breaker":
        "Mise en pause automatique après des échecs chez %d propriétaires",

    "release_policy.action_recommend": "Version promue",
    "release_policy.action_recommend_clear": "Promotion arrêtée",
    "release_policy.action_pause": "Version mise en pause",
    "release_policy.action_resume": "Version reprise",
    "release_policy.action_critical": "Version marquée critique",
    "release_policy.action_retry": "Cadre relancé",

    "release_policy.flash_recommended": "Version promue",
    "release_policy.flash_recommended_detail": "{version} est maintenant promue.",
    "release_policy.effect":
        "Cadres en retard sur la dernière version. Installation automatique\u00a0: %d \u00b7 sollicités d’abord\u00a0: %d.",
    "release_policy.effect_none": "Aucun cadre de ce type n’est en retard sur la dernière version.",
    "release_policy.history_label": "Historique des promotions",
    "release_policy.history_by": "Promue par %s",
    "release_policy.history_current": "en cours",
    "release_policy.history_replaced": "remplacée par %s",
    "release_policy.history_stopped": "arrêtée",
    "release_policy.history_critical": "Critique",
    "release_policy.flash_cleared": "Promotion arrêtée",
    "release_policy.flash_cleared_detail":
        "Aucune version n’est promue. Les cadres ne se mettent pas à jour automatiquement.",
    "release_policy.flash_paused": "Version mise en pause",
    "release_policy.flash_paused_detail": "{version} n’est plus proposée à aucun cadre.",
    "release_policy.flash_resumed": "Version reprise",
    "release_policy.flash_resumed_detail": "{version} peut de nouveau être proposée.",
    "release_policy.flash_critical": "Version marquée critique",
    "release_policy.flash_critical_detail":
        "{version} s’installe même sur les cadres qui demandent d’abord, jamais sur "
        "batterie faible ni pendant les heures calmes.",
    "release_policy.flash_not_critical": "La version n’est plus critique",
    "release_policy.flash_not_critical_detail":
        "{version} est proposée comme toute version promue.",
    "release_policy.flash_invalid": "Cette demande n’est pas valide",
    "release_policy.flash_invalid_detail": "Rien n’a été modifié.",
    "release_policy.flash_unknown": "Version introuvable",
    "release_policy.flash_unknown_detail":
        "Cette version n’est pas publiée pour ce type de matériel. Rien n’a été modifié.",
    "release_policy.flash_bench": "Version de banc d’essai",
    "release_policy.flash_bench_detail":
        "Une version de banc d’essai ne peut pas être promue. Rien n’a été modifié.",
    "release_policy.flash_below_floor": "Version trop ancienne",
    "release_policy.flash_below_floor_detail":
        "Cette version est antérieure à la plus ancienne que les cadres acceptent. "
        "Rien n’a été modifié.",
    "release_policy.flash_image_missing": "Fichier de la version manquant",
    "release_policy.flash_image_missing_detail":
        "Le fichier image de cette version est absent du serveur. Rien n’a été modifié.",
    "release_policy.flash_is_paused": "La version est en pause",
    "release_policy.flash_is_paused_detail":
        "Reprenez-la avant de la promouvoir. Rien n’a été modifié.",
    "release_policy.flash_already_paused": "Déjà en pause",
    "release_policy.flash_already_paused_detail": "Rien n’a été modifié.",
    "release_policy.flash_not_paused": "Pas en pause",
    "release_policy.flash_not_paused_detail": "Rien n’a été modifié.",
    "release_policy.flash_not_promoted": "Pas la version promue",
    "release_policy.flash_not_promoted_detail":
        "Seule la version promue peut être marquée critique. Rien n’a été modifié.",
    "release_policy.flash_failed": "Échec du changement de version",
    "release_policy.flash_failed_detail":
        "Rien n’a été modifié. Réessayez ; la page Activité en garde la trace.",

    "release_policy.this_frame": "Ce cadre",
    "release_policy.row_installed": "Version installée",
    "release_policy.row_last": "Dernière installation",
    "release_policy.row_attempts": "Essais",
    "release_policy.not_reported": "Non communiquée",
    "release_policy.result_none": "Aucune",
    "release_policy.result_installed": "Installée",
    "release_policy.result_failed": "Échec",
    "release_policy.result_rollback": "Retour arrière",
    "release_policy.did_not_install": "%s ne s’est pas installée.",
    "release_policy.was_rolled_back": "%s a été annulée.",
    "release_policy.stays_on": "Ce cadre reste sur %s.",
    "release_policy.attempts_on": "sur %s",
    "release_policy.fleet_group": "Pour tous les cadres",
    "release_policy.fleet_link": "Politique de version de la flotte",
    "release_policy.fleet_link_detail":
        "Promouvoir, mettre en pause et suivre le déploiement.",
    "release_policy.errors_label": "Cadres en erreur",
    "release_policy.retry": "Réessayer",
    "release_policy.retry_named": "Réessayer %s",
    "release_policy.error_detail": "%s · %d/%d essais",
    "release_policy.error_detail_bare": "%d/%d essais",
    "release_policy.flash_reset": "Essais rétablis",
    "release_policy.flash_reset_detail":
        "Ce cadre retrouve ses essais sur {version}. Les autres cadres ne changent pas.",
    "release_policy.flash_no_attempts": "Rien à relancer",
    "release_policy.flash_no_attempts_detail":
        "Ce cadre a encore des essais sur cette version. Rien n’a été modifié.",
    "release_policy.flash_unknown_frame": "Cadre introuvable",
    "release_policy.flash_unknown_frame_detail":
        "Aucun cadre de ce type ne correspond. Rien n’a été modifié.",
}
