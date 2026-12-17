# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-only
"""French strings for the frame lifecycle result toasts and the Audit log
page. The source-side Message for each id is declared in
companion/console/lifecycle.py and companion/pages/audit_page.py; this module
only carries the French.
"""

MESSAGES = {
    "admin_lifecycle.flash_reassigned": "Cadre réattribué",
    "admin_lifecycle.flash_reassigned_detail": "{frame} appartient maintenant à {email}.",
    "admin_lifecycle.flash_settings_reset": "Paramètres réinitialisés",
    "admin_lifecycle.flash_settings_reset_detail":
        "{frame} est revenu à la fréquence de connexion, au rafraîchissement de "
        "l’image et à la LED par défaut.",
    "admin_lifecycle.flash_history_deleted": "Historique supprimé",
    "admin_lifecycle.flash_history_deleted_detail":
        "Les vols vus, les mesures de batterie et la collection de compagnies "
        "de {frame} sont effacés.",
    "admin_lifecycle.flash_retired": "Cadre dissocié",
    "admin_lifecycle.flash_retired_detail":
        "{frame} affichera un écran « retiré » à sa prochaine mise à jour. "
        "Ses données sont conservées.",
    "admin_lifecycle.flash_reactivated": "Cadre réactivé",
    "admin_lifecycle.flash_reactivated_detail":
        "Sur le cadre, appuyez sur Reset pour afficher tout de suite son code "
        "d’association. Sinon, il apparaît à sa prochaine mise à jour, dans "
        "24\u00a0h au plus.",
    "admin_lifecycle.flash_frame_busy": "Cadre occupé",
    "admin_lifecycle.flash_frame_busy_detail":
        "Une mise à jour de ce cadre est en cours. Réessayez dans une minute.",
    "admin_lifecycle.flash_frame_not_found": "Cadre introuvable",
    "admin_lifecycle.flash_frame_not_found_detail":
        "Il a peut-être déjà été modifié. Rien n’a été changé.",
    "admin_lifecycle.flash_owner_unavailable": "Choisissez un propriétaire actif",
    "admin_lifecycle.flash_owner_unavailable_detail":
        "Cette personne est désactivée ou n’existe pas. Rien n’a été changé.",
    "admin_lifecycle.flash_same_owner": "Déjà propriétaire",
    "admin_lifecycle.flash_same_owner_detail":
        "Cette personne possède déjà ce cadre. Rien n’a été changé.",
    "admin_lifecycle.flash_action_failed": "Échec de l’action",
    "admin_lifecycle.flash_action_failed_detail":
        "Le cadre n’a pas pu être modifié. Ses données ont été conservées. "
        "Consultez le journal d’audit.",
    "admin_lifecycle.flash_archive_failed": "Historique non archivé",
    "admin_lifecycle.flash_archive_failed_detail":
        "Rien n’a été modifié\u00a0: l’historique de batterie du cadre n’a pas pu "
        "être archivé. Consultez l’activité.",
    "admin_lifecycle.when": "Quand",
    "admin_lifecycle.who": "Qui",
    "admin_lifecycle.action": "Action",
    "admin_lifecycle.target": "Cible",
    "admin_lifecycle.target_id": "Identifiant interne",
    "admin_lifecycle.outcome": "Résultat",
    "admin_lifecycle.from": "Depuis",
    "admin_lifecycle.system": "Système",
    "admin_lifecycle.frame_actor": "Cadre",
    "admin_lifecycle.outcome_success": "Réussi",
    "admin_lifecycle.outcome_refused": "Refusé",
    "admin_lifecycle.outcome_failed": "Échoué",
    "admin_lifecycle.action_other": "Autre action",
    "admin_lifecycle.action_frame_register": "Cadre enregistré",
    "admin_lifecycle.action_pairing_issue": "Code d’association émis",
    "admin_lifecycle.action_pairing_claim": "Code d’association utilisé",
    "admin_lifecycle.action_device_reassign": "Cadre réattribué",
    "admin_lifecycle.action_device_retire": "Cadre retiré",
    "admin_lifecycle.action_device_reset_settings": "Paramètres du cadre réinitialisés",
    "admin_lifecycle.action_device_delete_history": "Historique du cadre supprimé",
    "admin_lifecycle.action_device_rename": "Cadre renommé",
    "admin_lifecycle.action_device_reactivate": "Cadre réactivé",
    "admin_lifecycle.action_device_co_manager_add": "Cogestionnaire ajouté",
    "admin_lifecycle.action_device_co_manager_remove": "Cogestionnaire retiré",
    "admin_lifecycle.audit_person": "Personne",
    "admin_lifecycle.audit_reason": "Raison",
    "admin_lifecycle.exact_date": "Date exacte",
    "admin_lifecycle.author": "Auteur",
    "admin_lifecycle.audit_unknown_user": "Utilisateur inconnu",
    "admin_lifecycle.audit_reason_other": "Autre raison",
    "admin_lifecycle.audit_reason_add_owner": "Ajouté par le propriétaire du cadre",
    "admin_lifecycle.audit_reason_add_admin": "Ajouté par un administrateur",
    "admin_lifecycle.audit_reason_remove_self": "A quitté le cadre",
    "admin_lifecycle.audit_reason_remove_owner": "Retiré par le propriétaire du cadre",
    "admin_lifecycle.audit_reason_remove_admin": "Retiré par un administrateur",
    "admin_lifecycle.audit_reason_remove_reassign": "Cadre réattribué à un nouveau propriétaire",
    "admin_lifecycle.audit_reason_remove_retire": "Cadre retiré",
    "admin_lifecycle.audit_reason_remove_reset": "Cadre réinitialisé",
    "admin_lifecycle.audit_reason_remove_delete": "Cadre supprimé",
    "admin_lifecycle.audit_reason_remove_owner_disabled": "Le propriétaire du cadre a été désactivé",
    "admin_lifecycle.action_airline_resolve": "Compagnie nommée",
    "admin_lifecycle.action_airline_rename_manual": "Compagnie renommée",
    "admin_lifecycle.action_airline_artwork_delete": "Illustration de compagnie supprimée",
    "admin_lifecycle.action_airline_default_type": "Type d’appareil par défaut modifié",
    "admin_lifecycle.action_device_history_archive": "Historique archivé",
    "admin_lifecycle.action_device_wifi_change_request": "Changement de Wi-Fi demandé",
    "admin_lifecycle.action_device_wifi_change_cancel": "Changement de Wi-Fi annulé",
    "admin_lifecycle.action_device_wifi_change_ack": "Wi-Fi refusé vu",
    "admin_lifecycle.action_device_history_export": "Historique de batterie téléchargé",
    "admin_lifecycle.action_device_health_export": "Santé téléchargée (CSV)",
    "admin_lifecycle.action_device_feedback_export": "Retours téléchargés (CSV)",
    "admin_lifecycle.action_device_battery_clean_since":
        "Date de début propre enregistrée",
    "admin_lifecycle.action_user_invite": "Utilisateur invité",
    "admin_lifecycle.action_user_invitation": "Lien d’invitation",
    "admin_lifecycle.action_user_role": "Rôle modifié",
    "admin_lifecycle.action_user_disable": "Utilisateur désactivé",
    "admin_lifecycle.action_user_enable": "Utilisateur activé",
    "admin_lifecycle.action_user_unlink": "Identité dissociée",
    "admin_lifecycle.action_user_delete": "Utilisateur supprimé",
    "admin_lifecycle.action_user_names": "Nom modifié",
    "admin_lifecycle.audit_reason_remove_user_deleted": "La personne a été supprimée",
    "admin_lifecycle.action_location_add": "Lieu ajouté",
    "admin_lifecycle.action_location_update": "Lieu modifié",
    "admin_lifecycle.action_location_delete": "Lieu supprimé",
    "admin_lifecycle.action_release_install": "Installation de version programmée",
    "admin_lifecycle.action_release_cancel": "Installation de version annulée",
    "admin_lifecycle.chip_all": "Tous",
    "admin_lifecycle.chip_pairing": "Association",
    "admin_lifecycle.chip_frames": "Cadres",
    "admin_lifecycle.chip_users": "Utilisateurs",
    "admin_lifecycle.chip_locations": "Lieux",
    "admin_lifecycle.chip_releases": "Versions",
    "admin_lifecycle.chip_failed": "Échecs",
    "admin_lifecycle.filter_events": "Filtrer les événements",
    "admin_lifecycle.n_events": "%d événements",
    "admin_lifecycle.one_event": "1 événement",
    "admin_lifecycle.n_events_of": "%d événements sur %d",
    "admin_lifecycle.one_event_of": "1 événement sur %d",
    "admin_lifecycle.search_events": "Rechercher dans l’activité",
    "admin_lifecycle.search_events_placeholder": "Utilisateur, cadre, action…",
    "admin_lifecycle.day_today": "Aujourd’hui",
    "admin_lifecycle.day_yesterday": "Hier",
    "admin_lifecycle.no_event_matches_search": "Aucun événement pour «\u00a0%s\u00a0»",
    "admin_lifecycle.no_event_matches_search_body":
        "Essayez un autre nom, une autre adresse ou un autre mot, ou effacez la recherche.",
    "admin_lifecycle.clear_search": "Effacer la recherche",
    "admin_lifecycle.nothing_recorded_yet": "Rien d’enregistré pour l’instant",
    "admin_lifecycle.actions_such_as_pairing_role_changes_and_releases":
        "Les actions comme l’association, les changements de rôle et les versions "
        "apparaîtront ici.",
    "admin_lifecycle.no_events_match_this_filter": "Aucun événement pour ce filtre",
    "admin_lifecycle.choose_all_to_see_every_event": "Choisissez Tous pour tout voir.",
    "admin_lifecycle.older": "Plus anciens",
    "admin_lifecycle.newer": "Plus récents",
    "admin_lifecycle.audit_pages": "Pages du journal d’audit",
}
