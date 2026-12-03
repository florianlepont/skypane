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

    "release_policy.flash_recommended": "Version promue",
    "release_policy.flash_recommended_detail": "{version} est maintenant promue.",
    "release_policy.flash_cleared": "Promotion annulée",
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
}
