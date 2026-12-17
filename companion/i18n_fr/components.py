# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-only
"""French strings for the Components reference page. The source-side Message
for each id is declared in companion/pages/components_page.py."""

MESSAGES = {
    "components.title": "Composants",
    "components.purpose":
        "Tous les composants d’interface partagés, dans tous leurs états. "
        "La page suit le thème et la langue choisis : changez-les dans le menu "
        "Plus pour voir les autres.",
    "components.link": "Composants d’interface",
    "components.index_label": "Familles de composants",
    "components.to_index": "Retour à l’index",
    "components.helpers_label": "Fonctions",
    "components.close": "Fermer",
    "components.open_dialog": "Ouvrir la boîte de dialogue",
    "components.sample_choice_title": "Modifications non enregistrées",
    "components.sample_choice_text": "Vous avez des modifications non enregistrées. Que souhaitez-vous faire\u00a0?",
    "components.sample_choice_primary": "Enregistrer et continuer",
    "components.sample_choice_secondary": "Abandonner",
    "components.sample_choice_quiet": "Rester ici",
    "components.open_choice": "Ouvrir la question à trois choix",
    "components.open_confirm": "Ouvrir la confirmation",

    "components.state_default": "Par défaut",
    "components.state_disabled": "Désactivé",
    "components.state_long_text": "Texte long",
    "components.state_error": "Erreur",
    "components.state_empty": "Vide",
    "components.state_on": "Activé",
    "components.state_off": "Désactivé",
    "components.state_open": "Ouvert",
    "components.state_closed": "Fermé",
    "components.state_link": "Lien",
    "components.state_icon": "Icône",
    "components.state_icon_link": "Lien icône",
    "components.state_title_action": "Titre avec action en icône",
    "components.sample_rename": "Renommer le cadre",
    "components.state_quick_on": "Interrupteur rapide, activé",
    "components.state_quick_off": "Interrupteur rapide, désactivé",
    "components.state_form_switch": "Interrupteur de formulaire",
    "components.state_buttons": "Boutons qui envoient",
    "components.state_links": "Liens vers des pages",
    "components.state_chips": "Filtres",
    "components.state_chip_links": "Filtres en liens",
    "components.state_chips_scroll": "Filtres sur une ligne qui défile",
    "components.state_filter_controls":
        "Contrôles de filtre\u00a0: recherche, tri, infos et filtres",
    "components.sample_info": "À propos de cette liste",
    "components.sample_info_body": "Le bouton d’infos ouvre une courte explication de la liste.",
    "components.sample_apply": "Appliquer",
    "components.state_number": "Nombre",
    "components.state_search": "Recherche",
    "components.state_search_value": "Recherche avec une valeur",
    "components.state_row_menu": "Menu d’actions de ligne",
    "components.state_rows": "Groupe de lignes",
    "components.state_panel": "Panneau",
    "components.state_section_label": "Titre de section",
    "components.state_section_intro": "Introduction de section",
    "components.state_tiles": "Tuiles par état",
    "components.state_page_section": "Section de page, par état",
    "components.state_fleet_tiles": "Tuiles de cadre, par état",
    "components.state_fleet_tile_link": "Tuile de cadre qui mène à ses détails",
    "components.state_fleet_tiles_compact": "Tuiles compactes, comme sur la page Système",
    "components.state_status_rows": "Lignes d’état",
    "components.state_link_card": "Carte lien",
    "components.state_link_card_plain": "Carte lien, titre seul",
    "components.sample_link_card_subtitle": "Flotte, utilisateurs, audit",
    "components.state_table": "Tableau",
    "components.state_table_long": "Tableau, texte long",
    "components.state_table_empty": "Tableau, vide",
    "components.state_pill": "Pastille",
    "components.state_pill_tones": "Pastille, tons d’état",
    "components.sample_pill_info": "Mise à jour disponible",
    "components.sample_pill_warn": "Échec de l’installation",
    "components.state_dots": "Pastilles d’état",
    "components.state_dots_quiet": "Pastilles d’état sans signal en direct",
    "components.sample_dot_held": "Au repos",
    "components.sample_dot_waiting": "En attente d’association",
    "components.state_charging": "Pastille de charge",
    "components.state_toasts": "Notifications par ton",
    "components.state_toast_actions": "Notifications avec une action",
    "components.state_toast_offline": "Liste non mise à jour (sans connexion)",
    "components.state_banner_error": "Bandeau, erreur",
    "components.state_banner_warn": "Bandeau, avertissement",
    "components.state_frame_notice": "Repère de cadre étranger",
    "components.state_empty_compact": "Compact, dans une carte",
    "components.state_empty_search": "Recherche sans résultat",
    "components.state_dialogs": "Boîtes de dialogue (à ouvrir)",
    "components.state_compact_dialog": "Boîte de dialogue courte (à ouvrir)",
    "components.state_save_bar": "Barre d’enregistrement",
    "components.state_save_bar_revealed": "Barre d’une page de formulaire : masquée tant qu’un champ ne change pas (saisir dans le champ)",
    "components.state_save_bar_inline": "Barre d’enregistrement intégrée à une carte (téléphones)",
    "components.state_header_full": "Avec objectif et action",

    "components.variant_primary": "Principal",
    "components.variant_secondary": "Secondaire",
    "components.variant_ghost": "Discret",
    "components.variant_danger": "Destructif",

    "components.family_headers": "En-tête de page",
    "components.family_headers_desc":
        "Le titre, la ligne d’objectif et l’action principale de la page.",
    "components.family_buttons": "Boutons",
    "components.family_buttons_desc":
        "Un seul bouton en quatre variantes : principal pour l’action principale de la page, "
        "secondaire pour tout le reste, discret pour une action légère, danger pour une action destructive.",
    "components.family_switches": "Interrupteurs",
    "components.family_switches_desc":
        "Un seul interrupteur : un bouton qui bascule aussitôt, et le même dessin sur une case de formulaire.",
    "components.family_segmented": "Contrôles segmentés et filtres",
    "components.family_segmented_desc":
        "Une piste, une pastille sélectionnée. Boutons radio d’un formulaire, boutons qui envoient, "
        "liens entre pages et filtres la partagent tous.",
    "components.family_inputs": "Champs et recherche",
    "components.family_inputs_desc":
        "Un champ avec son libellé occupe toute la largeur de sa carte ; la recherche est un champ avec son bouton d’effacement.",
    "components.family_menus": "Menus et tri",
    "components.family_menus_desc": "Le menu de tri et le menu d’actions d’une ligne.",
    "components.family_cards": "Cartes, groupes et tuiles",
    "components.family_cards_desc": "Les surfaces dont les pages sont faites.",
    "components.family_lists": "Listes et tableaux",
    "components.family_lists_desc":
        "Des lignes d’entité avec une pastille d’état, et le tableau de données.",
    "components.family_badges": "Badges et état",
    "components.family_badges_desc": "Pastilles, points d’état et pastille de charge.",
    "components.family_messages": "Notifications et bandeaux",
    "components.family_messages_desc":
        "Affichés ici dans la page ; une vraie notification flotte puis s’efface.",
    "components.family_empty": "États vides",
    "components.family_empty_desc": "Ce qu’une liste affiche quand il n’y a rien à lister.",
    "components.family_dialogs": "Boîtes de dialogue et barre d’enregistrement",
    "components.family_dialogs_desc":
        "Ouvrez une boîte de dialogue pour la voir ; la barre d’enregistrement est montrée dans la page.",

    "components.family_motion": "Ouverture de page et barres d’onglets",
    "components.family_motion_desc":
        "Chaque page s’ouvre de la même façon et chaque barre d’onglets bouge de la même façon. "
        "Tout est coupé quand l’utilisateur réduit les animations.",
    "components.state_opening": "Ouverture de page",
    "components.state_tab_strip": "Barre d’onglets avec sa pastille glissante",
    "components.state_tab_content": "Ce qu’anime un changement d’onglet",
    "components.sample_opening_note":
        "L’en-tête entre en premier, puis les filtres et les premiers blocs, à un court intervalle "
        "l’un de l’autre : un fondu et une légère montée. Les listes, les tableaux et la carte "
        "ne s’animent jamais ligne par ligne.",
    "components.sample_tab_content_note":
        "Un changement qui charge une autre page rejoue l’ouverture. Un changement qui modifie la "
        "liste sur place la fait apparaître en fondu une fois. « Charger plus » fait entrer "
        "ses premiers nouveaux éléments de la même façon.",
    "components.family_names": "Noms des pages",
    "components.family_names_desc":
        "Un nom par page. Le titre, le titre du document, le menu latéral et les titres de "
        "section utilisent le nom complet\u00a0; la barre d’onglets du téléphone affiche un mot de ce "
        "nom, jamais un autre mot.",
    "components.state_names": "Libellé d’onglet et nom de la page",
    "components.state_search_status":
        "Recherche de lieu\u00a0: en cours, rien trouvé, échec",
    "components.sample_col_tab": "Barre d’onglets",
    "components.sample_col_page": "Nom de la page",
    "components.sample_searching": "Recherche en cours…",
    "components.sample_no_place": "Aucun lieu trouvé",
    "components.sample_search_unavailable": "Recherche indisponible pour le moment",

    "components.sample_save": "Enregistrer les modifications",
    "components.sample_cancel": "Annuler",
    "components.sample_delete": "Supprimer le cadre",
    "components.sample_long_label":
        "Un libellé volontairement très long qui doit tenir sur un téléphone sans être coupé",
    "components.sample_name": "Nom du cadre",
    "components.sample_help": "40 caractères au maximum.",
    "components.sample_error": "Saisissez un nom de 1 à 40 caractères.",
    "components.sample_value": "Cadre de la cuisine",
    "components.sample_long_value":
        "Le cadre de la cuisine à côté de la fenêtre, face à la piste trois",
    "components.sample_search": "Rechercher des vols",
    "components.sample_placeholder": "Indicatif, compagnie ou type",
    "components.sample_card_title": "Réglages du cadre",
    "components.sample_row": "Fréquence de connexion au serveur",
    "components.sample_row_detail":
        "Quand le cadre se connecte au serveur pour récupérer l’image",
    "components.sample_row_value": "5 min",
    "components.sample_tile": "Batterie",
    "components.sample_empty_heading": "Aucun vol pour l’instant",
    "components.sample_empty_body":
        "Les vols apparaissent ici après le prochain cycle de vérification.",
    "components.sample_filter_empty": "Aucun vol ne correspond",
    "components.sample_filter_empty_body":
        "Effacez la recherche pour voir les 42 vols.",
    "components.sample_toast_title": "Cadre renommé",
    "components.sample_toast_detail": "Le nouveau nom s’affiche partout.",
    "components.sample_toast_action": "Annuler",
    "components.sample_dialog_title": "Renommer le cadre",
    "components.sample_confirm_title": "Supprimer ce cadre ?",
    "components.sample_confirm_body": "Cette action est irréversible.",
    "components.sample_confirm_detail": "Rien d’autre n’est modifié.",
    "components.sample_sort": "Trier",
    "components.sample_sort_newest": "Plus récents d’abord",
    "components.sample_sort_oldest": "Plus anciens d’abord",
    "components.sample_sort_airline": "Compagnie",
    "components.sample_all": "Tous",
    "components.sample_departures": "Départs",
    "components.sample_arrivals": "Arrivées",
    "components.sample_pairing": "Association",
    "components.sample_releases": "Versions",
    "components.sample_entity": "Cadre d’Orly",
    "components.sample_entity_meta": "proprietaire@exemple.test",
    "components.sample_entity_long":
        "Un cadre au nom très long qui doit passer à la ligne dans sa propre rangée",
    "components.sample_online": "En ligne",
    "components.sample_stale": "Sans nouvelles depuis un moment",
    "components.sample_offline": "Hors ligne",
    "components.sample_col_airline": "Compagnie",
    "components.sample_col_flights": "Vols",
    "components.sample_col_last": "Dernier passage",
    "components.sample_menu_rename": "Renommer",
    "components.sample_menu_remove": "Retirer",
    "components.sample_menu_label": "Actions de la ligne",
    "components.sample_wake": "Fréquence de connexion (secondes)",
    "components.sample_number_hint": "Par défaut",
    "components.sample_quiet": "Activer les heures calmes",
    "components.sample_switch_label": "Écran",
    "components.sample_switch_on": "Écran allumé",
    "components.sample_switch_off": "Écran éteint",
    "components.sample_theme": "Thème",
    "components.sample_kind_flight": "Vol",
    "components.sample_kind_aircraft": "Appareil",
    "components.sample_kind_airline": "Compagnie",
    "components.sample_kind_airline_long": "Compagnie et famille d’appareils",
    "components.sample_pill": "Réussi",
    "components.sample_tile_neutral": "Neutre",
    "components.sample_tile_ok": "En bonne santé",
    "components.sample_tile_warn": "À surveiller",
    "components.sample_tile_error": "En panne",
    "components.sample_banner": "Le cadre n’a pas donné de nouvelles depuis une heure",
    "components.sample_status_verdict": "Fonctionne normalement",
    "components.sample_status_detail": "Dernier rapport il y a deux minutes",
    "components.sample_status_label": "Dernier contact",
    "components.sample_section_heading": "Affichage",
    "components.sample_section_description": "Ce que le cadre affiche et quand.",
    "components.sample_header_title": "Historique des vols",
    "components.sample_header_purpose":
        "Tous les avions que le cadre a montrés, du plus récent au plus ancien.",
    "components.sample_unsaved": "2 modifications non enregistrées",
    "components.console_title": "Composants de la console",
    "components.console_purpose":
        "Les composants de la console d’administration dans son propre style, tels qu’ils "
        "apparaissent à partir de 960\u00a0pixels de large\u00a0; sur un téléphone, les mêmes "
        "composants prennent des lignes et des commandes de 44\u00a0pixels. La page des composants "
        "d’interface à côté garde le style partagé.",
    "components.console_link": "Composants de la console",
    "components.console_item_current": "Élément courant",
    "components.console_item_other": "Autre élément",
    "components.console_group_state": "État",
    "components.console_group_access": "Accès",
    "components.console_group_frames": "Cadres",
    "components.console_row_last_report": "Dernier rapport",
    "components.console_row_memory": "Mémoire",
    "components.console_row_wifi": "Signal Wi-Fi",
    "components.console_value_last_report": "il y a 2\u00a0minutes",
    "components.console_value_memory": "196\u00a0Ko libres",
    "components.console_value_wifi": "Fort",
    "components.console_row_action": "Ajouter un cogestionnaire",
    "components.console_frame_kitchen": "Cadre de la cuisine",
    "components.console_frame_study": "Cadre du bureau",
    "components.console_frame_detail": "En ligne · propriétaire d’exemple",
    "components.console_frame_seen": "il y a 2\u00a0min",
    "components.console_frame_online": "En ligne",
    "components.console_frame_late": "En retard",
    "components.console_col_person": "Personne",
    "components.console_col_role": "Rôle",
    "components.console_col_frames": "Cadres",
    "components.console_col_seen": "Dernière connexion",
    "components.console_table_caption": "Personnes d’exemple",
    "components.console_role_admin": "Administrateur",
    "components.console_role_user": "Utilisateur",
    "components.console_tile_server": "Serveur",
    "components.console_tile_sources": "Sources de données",
    "components.console_tile_server_value": "En marche",
    "components.console_tile_sources_value": "Une source en retard",
    "components.console_tile_detail": "Le détail du bloc s’ouvre sous sa ligne.",
    "components.console_caption_picture": "Image",
    "components.console_caption_empty": "Pas encore d’image",
    "components.console_caption_inherited": "Image héritée",
    "components.console_caption_slot": "Ajouter une image",
    "components.console_toast_title": "Cadre renommé",
    "components.console_toast_detail": "Le nouveau nom s’affiche partout.",
    "components.console_family_sidebar": "Élément de la barre latérale",
    "components.console_family_sidebar_desc":
        "Un élément de 30\u00a0px\u00a0: l’élément courant est une teinte unie avec un texte demi-gras.",
    "components.console_family_rows": "Lignes clé-valeur",
    "components.console_family_rows_desc":
        "Une petite icône décorative, le libellé et sa valeur, sans filet entre les lignes\u00a0; "
        "une ligne d’action n’a pas d’icône.",
    "components.console_family_lists": "Lignes de liste",
    "components.console_family_lists_desc":
        "Une ligne de 36\u00a0px\u00a0: pastille d’état, nom, légende et dernière apparition.",
    "components.console_family_table": "Tableau",
    "components.console_family_table_desc": "Un en-tête simple et des lignes de 34\u00a0px, sans carte.",
    "components.console_family_details": "Lignes dépliables",
    "components.console_family_details_desc":
        "Une ligne native par bloc\u00a0: fermée, ou ouverte quand le bloc demande de l’attention.",
    "components.console_family_back": "Lien de retour",
    "components.console_family_back_desc":
        "Affiché ici pour l’exemple\u00a0; sur l’écran d’un cadre, il apparaît de 960 à 1199\u00a0pixels.",
    "components.console_family_editor": "Images de l’éditeur",
    "components.console_family_editor_desc":
        "Une vignette de 44 sur 26\u00a0pixels, un cadre vide en pointillés, une image héritée "
        "atténuée et un emplacement d’ajout en pointillés.",
    "components.console_caption_airlines": "Compagnies · 43",
    "components.console_chip_all": "Tous",
    "components.console_chip_seen": "Vus",
    "components.console_chip_todo": "À illustrer",
    "components.console_chip_unseen": "Pas encore vus",
    "components.console_chip_unidentified": "Non identifiés",
    "components.console_chips_legend": "Filtres d’exemple",
    "components.console_family_filters": "Filtres et « Plus de filtres »",
    "components.console_family_filters_desc":
        "Des filtres avec un compteur ; ceux après le troisième quittent la rangée pour un menu "
        "« Plus de filtres » dont le bouton prend le nom du filtre choisi.",
    "components.console_family_text_actions": "Actions en lien texte",
    "components.console_family_text_actions_desc":
        "Du texte gras sans cadre, souligné au survol : « Tout déplier » à droite de la légende "
        "d’un tableau et « Afficher les autres » en dessous.",
    "components.console_family_toast": "Notification",
    "components.console_family_toast_desc":
        "À plat\u00a0: sans ombre, avec un filet fin et un petit arrondi.",
    "components.console_family_attention": "Ligne à surveiller",
    "components.console_family_attention_desc":
        "Un cadre du groupe À surveiller : un point rouge ou orange et sa première "
        "raison, puis \u00b7 +N quand il en a d’autres.",
    "components.console_family_counts": "Lignes de comptes du diagnostic",
    "components.console_family_counts_desc":
        "Les comptes sur une période : orange pour un avertissement, rouge pour une "
        "erreur, atténué pour une valeur que le cadre n’a pas communiquée. Le nombre "
        "reste toujours affiché.",
    "components.console_family_feedback_rows": "Lignes de retours",
    "components.console_family_feedback_rows_desc":
        "Un message par ligne sous son jour : l’expéditeur, puis l’état (Non lu, Lu, "
        "Traité), le cadre et l’ancienneté. Le texte n’apparaît jamais dans la liste.",
    "components.console_family_feedback_entry": "Entrée de barre latérale avec un compte",
    "components.console_family_feedback_entry_desc":
        "Un simple chiffre au bord droit tant que des messages sont non lus ; un "
        "texte masqué le dit.",
    "components.console_family_download": "Menu de téléchargement",
    "components.console_family_download_desc":
        "Le menu \u22ee d’un en-tête de liste ; un élément de téléchargement porte "
        "l’icône de téléchargement.",
    "components.console_frame_hall": "Cadre de l’entrée",
    "components.console_frame_attention": "À surveiller",
    "components.console_group_attention": "À surveiller · %d",
    "components.console_group_counts": "7 derniers jours",
    "components.console_day_today": "Aujourd’hui",
    "components.console_sender_one": "Personne Exemple",
    "components.console_sender_two": "Autre Personne",
    "components.console_sender_three": "Troisième Personne",
    "components.console_more_actions": "Plus d’actions",
    "components.console_download_item": "Télécharger les retours (CSV)",
}
