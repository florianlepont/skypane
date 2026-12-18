# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-only
"""French strings for the admin Fleet page: the frame list, its dialogs and
the result toasts. The source-side Message for each id is declared in
companion/pages/fleet_page.py and companion/console/pairing.py; this module
only carries the French.
"""

MESSAGES = {
    "admin_fleet.block_identity": "Identité",
    "admin_fleet.ids_frame": "ID du cadre",
    "admin_fleet.ids_address": "Adresse MAC",
    "admin_fleet.ids_label": "ID étiquette",
    "admin_fleet.ids_label_none": "Pas encore imprimée",
    "admin_fleet.ids_copy_aria": "Copier : %s",
    "admin_fleet.ids_copied": "Copié",
    "admin_fleet.system_sub":
        "Le serveur derrière chaque cadre. Visible des administrateurs.",
    "admin_fleet.new_frame": "Nouveau cadre",
    "admin_fleet.formerly_owner": "Anciennement %s",
    "admin_fleet.switch_a_frame_on_when_its_pairing_code_appears_choose_add":
        "Allumez un cadre. Quand son code d’association s’affiche à l’écran, "
        "choisissez Ajouter un cadre.",
    "admin_fleet.keep_retired": "Laisser retiré",
    "admin_fleet.re_activate_frame_title": "Réactiver «\u00a0%s\u00a0»\u00a0?",
    "admin_fleet.prepare_a_frame": "Préparer un cadre",
    "admin_fleet.group_attention": "À surveiller",
    "admin_fleet.group_live": "En service",
    "admin_fleet.reason_update_failed": "Mise à jour échouée",
    "admin_fleet.reason_crash_one": "1 plantage en 24\u00a0h",
    "admin_fleet.reason_crash_many": "%d plantages en 24\u00a0h",
    "admin_fleet.reason_failed_wake_one": "1 réveil échoué en 24\u00a0h",
    "admin_fleet.reason_failed_wake_many": "%d réveils échoués en 24\u00a0h",
    "admin_fleet.reason_missed": "%d contacts manqués d’affilée",
    "admin_fleet.reason_no_contact_hour": "Aucun contact depuis 1\u00a0h",
    "admin_fleet.reason_no_contact_hours": "Aucun contact depuis %d\u00a0h",
    "admin_fleet.reason_no_contact_one": "Aucun contact depuis 1 jour",
    "admin_fleet.reason_no_contact_many": "Aucun contact depuis %d jours",
    "admin_fleet.reason_low_battery": "Batterie à %d\u202f%%",
    "admin_fleet.reason_battery_drop": "Batterie\u00a0: −%d points par jour",
    "admin_fleet.tile_never": "Jamais",
    "admin_fleet.group_pending": "En attente d’association",
    "admin_fleet.group_retired": "Retirés",
    "admin_fleet.search_frames": "Rechercher parmi %d cadres",
    "admin_fleet.all_frames_n": "Tous les cadres (%d)",
    "admin_fleet.no_frame_found": "Aucun cadre trouvé",
    "admin_fleet.pair_heading": "Associer",
    "admin_fleet.pair_row": "Associer le cadre",
    "admin_fleet.pair_detail": "Choisir son matériel et son propriétaire.",
    "admin_fleet.reactivate_row": "Réactiver le cadre",
    "admin_fleet.reactivate_detail": "Il affichera son code à son prochain réveil.",
    "admin_fleet.unnamed_frame": "Cadre sans nom",
    "admin_fleet.battery_history_download": "Télécharger l’historique",
    "admin_fleet.waiting_for_pairing": "En attente d’association",
    "admin_fleet.unassigned": "Non attribué",
    "admin_fleet.no_frames_yet": "Aucun cadre pour l’instant",
    "admin_fleet.open_personal_view": "Ouvrir la vue personnelle",
    "admin_fleet.reassign": "Réattribuer",
    "admin_fleet.open_personal_view_aria": "Ouvrir la vue personnelle de %s",
    "admin_fleet.re_activate": "Réactiver",
    "admin_fleet.re_activate_frame": "Réactiver le cadre",
    "admin_fleet.new_owner": "Nouveau propriétaire",
    "admin_fleet.reassign_frame_title": "Réattribuer «\u00a0%s\u00a0»\u00a0?",
    "admin_fleet.cancel": "Annuler",
    "admin_fleet.reassign_co_managers_lose_access":
        "Les cogestionnaires perdent l’accès à ce cadre.",
    "admin_fleet.reassign_aria": "Réattribuer %s à un autre propriétaire",
    "admin_fleet.reactivate_settings_and_history_are_erased":
        "Ses réglages et son historique sont effacés.",
    "admin_fleet.reactivate_it_returns_to_pairing":
        "Il repasse en association et affiche un nouveau code.",
    "admin_fleet.reassign_settings_history_and_gallery_are_kept":
        "Les réglages, l’historique et la galerie sont conservés.",
    "admin_fleet.pair_owner": "Propriétaire",
    "admin_fleet.choose_an_owner_option": "Choisissez un propriétaire",
    "admin_fleet.pair_frame": "Associer le cadre",
    "admin_fleet.admin_suffix": "(administrateur)",
    "admin_fleet.code_not_recognised": "Code non reconnu",
    "admin_fleet.check_the_code_and_try_again": "Vérifiez le code et réessayez.",
    "admin_fleet.too_many_attempts": "Trop de tentatives",
    "admin_fleet.wait_a_few_minutes_before_trying_again":
        "Patientez quelques minutes avant de réessayer.",
    "admin_fleet.enter_the_pairing_code": "Saisissez le code d’association.",
    "admin_fleet.choose_an_owner": "Choisissez un propriétaire.",
    "admin_fleet.that_user_is_no_longer_available":
        "Cet utilisateur n’est plus disponible.",
    "admin_fleet.enter_a_valid_mac_address": "Saisissez une adresse MAC valide.",
    "admin_fleet.enter_the_64_character_hash": "Saisissez le hash de 64 caractères.",
    "admin_fleet.choose_the_hardware_type": "Choisissez le type de matériel.",
    "admin_fleet.flash_frame_paired": "Cadre associé",
    "admin_fleet.flash_frame_paired_detail":
        "{frame} appartient maintenant à {email}. Il affichera sa première "
        "image à la prochaine mise à jour.",
    "admin_fleet.flash_frame_registered": "Cadre enregistré",
    "admin_fleet.flash_frame_registered_detail":
        "Allumez-le. Il affichera un code d’association dans les 5 minutes.",
    "admin_fleet.flash_frame_duplicate":
        "Un cadre avec cette adresse est déjà enregistré.",
    "admin_fleet.retired_on": "Retiré le %s",
    "admin_fleet.belonged_to": "Appartenait à %s",
    "admin_fleet.ids_pairing": "ID d’association",
    "admin_fleet.retired_day": "Retiré le",
    "admin_fleet.other_facts": "Identité",
    "admin_fleet.code_shown_ago": "Code affiché %s",
    "admin_fleet.system_heading": "Système",
    "admin_fleet.block_state": "État",
    "admin_fleet.tabs_label": "Sections du cadre",
    "admin_fleet.tile_connection": "Dernier contact",
    "admin_fleet.tile_last_check_in_line": "%s",
    "admin_fleet.tile_details": "Détails",
    "admin_fleet.tile_firmware": "Logiciel",
    "admin_fleet.pending_hardware": "Matériel",
    "admin_fleet.back_to_frame": "Retour à %s",
    "admin_fleet.block_settings": "Réglages",
    "admin_fleet.block_access": "Accès",
    "admin_fleet.system_unavailable":
        "Aucune information système n’est disponible pour l’instant.",
    "admin_fleet.unknown_frame": "Ce cadre est introuvable.",
    "admin_fleet.select_frame": "Sélectionnez un cadre",
    "admin_fleet.more_actions": "Plus d’actions",
    "admin_fleet.download_health_csv": "Télécharger la santé (CSV)",
    "admin_fleet.select_frame_hint":
        "Choisissez un cadre dans la liste pour voir son état et ses réglages.",
}
