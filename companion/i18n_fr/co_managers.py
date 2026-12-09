# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-only
"""French strings for frame co-management: the Access group of Frame settings, the Leave and
Remove this frame dialogs and the flash toasts.

The source-side Message for each id is declared in
companion/pages/co_managers_card.py; this module only carries the French.
"""

MESSAGES = {
    "co_managers.cancel": "Annuler",
    "co_managers.leave_title": "Quitter ce cadre ?",
    "co_managers.pill_owner": "Propriétaire",
    "co_managers.pill_you": "Vous",
    "co_managers.pill_disabled": "Désactivé",
    "co_managers.empty_heading": "Aucun cogestionnaire pour l’instant",
    "co_managers.empty_body_owner":
        "Ajoutez quelqu’un par adresse e-mail pour qu’il puisse aussi gérer ce cadre.",
    "co_managers.empty_body_admin":
        "Choisissez une personne invitée pour qu’elle puisse aussi gérer ce cadre.",
    "co_managers.row_title": "Cogestionnaires",
    "co_managers.empty_inline":
        "Aucun pour l’instant. Une personne invitée peut aussi gérer ce cadre.",
    "co_managers.label_email": "Adresse e-mail",
    "co_managers.helper_email": "La personne doit déjà être invitée sur SkyPane.",
    "co_managers.label_person": "Personne invitée",
    "co_managers.choose_person": "Choisir une personne",
    "co_managers.no_candidates":
        "Toutes les personnes invitées sont déjà sur ce cadre.",
    "co_managers.add_button": "Ajouter un cogestionnaire",
    "co_managers.add_short": "Ajouter",
    "co_managers.remove_button": "Retirer",
    "co_managers.remove_aria": "Retirer %s de ce cadre",
    "co_managers.remove_person_title": "Retirer %s\u00a0?",
    "co_managers.remove_person_loses_access": "Cette personne n’aura plus accès à ce cadre.",
    "co_managers.leave": "Quitter ce cadre",
    "co_managers.leave_loses_access":
        "Vous perdez l’accès à ce cadre et à ses réglages.",
    "co_managers.leave_can_be_added_again":
        "Le propriétaire ou un administrateur pourra vous ajouter de nouveau.",
    "co_managers.leave_keep": "Rester sur ce cadre",
    "co_managers.flash_added":
        "Cogestionnaire ajouté — cette personne peut désormais gérer ce cadre.",
    "co_managers.flash_removed":
        "Cogestionnaire retiré — cette personne n’a plus accès à ce cadre.",
    "co_managers.flash_left":
        "Vous avez quitté le cadre — il n’apparaît plus dans votre compte.",
    "co_managers.flash_add_refused":
        "Cette adresse ne peut pas être ajoutée — vérifiez l’orthographe, ou "
        "demandez à un administrateur d’inviter d’abord cette personne.",
    "co_managers.flash_failed":
        "Impossible de mettre à jour les cogestionnaires — réessayez dans un "
        "instant.",
    "co_managers.flash_frame_removed":
        "Cadre retiré — il n’apparaît plus dans votre compte.",
    "co_managers.flash_frame_remove_refused":
        "Rien n’a changé — seul le propriétaire d’un cadre peut le retirer.",
    "co_managers.flash_frame_remove_live":
        "Ce cadre ne peut pas être retiré. Demandez à un administrateur.",
    "co_managers.remove_frame": "Retirer ce cadre",
    "co_managers.remove_frame_title": "Retirer ce cadre\u00a0?",
    "co_managers.remove_frame_keep": "Garder ce cadre",
    "co_managers.remove_frame_leaves_your_account":
        "Ce cadre quitte votre compte et ses cogestionnaires perdent l’accès.",
    "co_managers.remove_frame_can_be_assigned_again":
        "Un administrateur pourra l’attribuer de nouveau à quelqu’un\u00a0; son "
        "historique est conservé.",
    "co_managers.flash_leave_noop":
        "Rien n’a changé — seuls les cogestionnaires peuvent quitter un cadre.",
}
