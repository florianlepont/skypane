# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-only
"""French strings for the Updates part of a frame's Frame settings page. The
source-side Message of each id is declared in companion/pages/update_settings_page.py.

Copy follows sentence case, the typographic apostrophe (U+2019, never a
straight quote) and a non-breaking space (U+00A0) before ":" ";" "?" "!".
"""

MESSAGES = {
    "update_settings.row_installed": "Version installée",
    "update_settings.not_reported": "Pas encore signalée",
    "update_settings.row_last": "Dernière installation",
    "update_settings.result_none": "Aucune",
    "update_settings.result_installed": "Réussie",
    "update_settings.result_failed": "Échec",
    "update_settings.result_rollback": "Retour arrière",
    "update_settings.detail_installed": "Mise à jour vers %s le %s",
    "update_settings.detail_failed": "La mise à jour vers %s n’a pas abouti le %s.",
    "update_settings.detail_rollback": "La mise à jour vers %s a été annulée le %s.",
    "update_settings.toast_failed": "La dernière mise à jour n’a pas abouti",
    "update_settings.toast_rollback": "La dernière mise à jour a été annulée",
    "update_settings.stays_on":
        "Votre cadre reste sur %s et continue de fonctionner.",
    "update_settings.stays_previous":
        "Votre cadre garde sa version précédente et continue de fonctionner.",

    "update_settings.group_updates": "Mises à jour",
    "update_settings.mode_label": "Installer automatiquement",
    "update_settings.mode_on":
        "Activé : votre cadre installe la version recommandée à son prochain réveil "
        "autorisé, hors heures calmes et si la batterie est suffisante.",
    "update_settings.mode_off":
        "Désactivé : la mise à jour reste proposée sur cette page. Vous l’installez "
        "quand vous voulez.",

    "update_settings.card_available": "Mise à jour disponible",
    "update_settings.card_important": "Mise à jour importante",
    "update_settings.card_pending": "Mise à jour en route",
    "update_settings.available_note":
        "Une fois installée, votre cadre se met à jour à son prochain réveil, hors "
        "heures calmes et si la batterie est suffisante.",
    "update_settings.pending_sentence":
        "Votre cadre l’installera au prochain réveil, hors heures calmes et si la "
        "batterie est suffisante.",
    "update_settings.pending_held_sentence":
        "Votre cadre l’installera à la fin des heures calmes, si la batterie est "
        "suffisante.",
    "update_settings.notes_title": "Nouveautés",
    "update_settings.important_note":
        "Elle s’installe sans votre accord au prochain réveil, hors heures calmes "
        "et si la batterie est suffisante.",
    "update_settings.install": "Installer",
    "update_settings.install_aria": "Installer %s",
    "update_settings.cancel": "Annuler",
    "update_settings.cancel_aria": "Annuler l’installation de %s",

    "update_settings.flash_mode_auto": "Les mises à jour automatiques sont activées.",
    "update_settings.flash_mode_ask":
        "Les mises à jour automatiques sont désactivées. Les mises à jour vous "
        "attendent dans les réglages du cadre.",
    "update_settings.flash_mode_failed":
        "Impossible de changer ce réglage — rien n’a été modifié.",
    "update_settings.flash_accepted":
        "Mise à jour acceptée. Elle s’installe au prochain réveil autorisé.",
    "update_settings.flash_unavailable": "Cette mise à jour n’est plus disponible.",
    "update_settings.flash_cancelled":
        "Installation annulée. La mise à jour reste proposée ici.",
    "update_settings.flash_cancel_unavailable":
        "Rien à annuler — cette mise à jour n’attend plus d’être installée.",
}
