# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-only
"""French text of the page that discloses what a frame reports. The
source-side Message for each id is declared in
companion/pages/frame_data_page.py; this module only carries the French. The
tone is calm and plain, the frame is a "cadre", and the person who runs the
service is "la personne qui gère SkyPane".
"""

MESSAGES = {
    "frame_data.what_your_frame_reports": "Ce que transmet votre cadre",
    "frame_data.purpose":
        "Ce que votre cadre envoie à SkyPane à chaque réveil, pourquoi, "
        "combien de temps cela est conservé et qui peut le voir.",
    "frame_data.back_to_account": "Retour au compte",

    # --- Groups -----------------------------------------------------
    "frame_data.group_wake": "Envoyé à chaque réveil",
    "frame_data.group_health":
        "Rapport de santé (cadres avec un logiciel récent)",
    "frame_data.feedback_group": "Ce qui est envoyé avec votre message",
    "frame_data.group_never": "Jamais envoyé",
    "frame_data.group_seen": "Qui peut le voir",
    "frame_data.group_copies": "Copies et journaux",
    "frame_data.footer":
        "Cette page décrit ce que fait SkyPane. Ce n’est pas un avis "
        "juridique. Des questions ? Demandez à la personne qui gère "
        "SkyPane.",
    "frame_data.delete":
        "Pour supprimer votre compte et ses données\u00a0: Compte, puis Supprimer mon "
        "compte. Votre connexion, vos noms, vos lieux et les données de vos cadres "
        "sont effacés aussitôt. Les sauvegardes du serveur s’effacent d’elles-mêmes "
        "sous %d jours.",
    "frame_data.contact":
        "Pour voir, effacer ou vous opposer aux données de votre cadre, "
        "écrivez à %s.",

    # --- How long it is kept ---------------------------------------
    "frame_data.kept_hourly":
        "Conservation : %d jours en détail, puis un résumé par heure, "
        "sans date de fin.",
    "frame_data.kept_version":
        "Conservation : %d jours en détail, puis la version de chaque "
        "heure, sans date de fin.",
    "frame_data.kept_timings":
        "Conservation : %d jours en détail, puis des totaux et des "
        "valeurs maximales par heure, sans date de fin.",
    "frame_data.kept_deleted": "Conservation : %d jours, puis suppression.",
    "frame_data.kept_hour_only":
        "Conservation : %d jours ; ensuite, seule l’heure est "
        "conservée.",
    "frame_data.kept_diag":
        "Conservation : %d jours, puis suppression automatique.",
    "frame_data.kept_update":
        "Conservation : dans le suivi des mises à jour du cadre, qui ne "
        "garde que ses entrées les plus récentes, et %d jours dans "
        "l’historique du cadre, puis suppression automatique.",
    "frame_data.not_kept":
        "Utilisé sur le moment ; non conservé dans l’historique du "
        "cadre.",
    "frame_data.kept_count":
        "Un simple compteur, sans contenu, conservé avec l’historique du "
        "cadre.",

    # --- Sent at every wake -----------------------------------------
    "frame_data.battery_label": "Niveau de batterie",
    "frame_data.battery_purpose":
        "Pour afficher le pourcentage de batterie et vous prévenir quand "
        "elle est faible.",
    "frame_data.signal_label": "Puissance du signal Wi-Fi",
    "frame_data.signal_purpose":
        "Pour savoir si le cadre est placé là où le signal est bon.",
    "frame_data.software_label": "Version du logiciel",
    "frame_data.software_purpose":
        "Pour savoir quel logiciel fait tourner le cadre.",
    "frame_data.update_label": "Résultat de la dernière mise à jour",
    "frame_data.update_purpose":
        "Pour savoir si une mise à jour a réussi.",
    "frame_data.start_label": "Pourquoi le cadre a démarré en dernier",
    "frame_data.start_purpose":
        "Pour distinguer un réveil normal d’un redémarrage.",
    "frame_data.timings_label": "Durée de chaque étape du réveil précédent",
    "frame_data.timings_purpose":
        "Pour faire durer la batterie plus longtemps.",
    "frame_data.result_label": "Numéro de réveil et résultat",
    "frame_data.result_purpose":
        "Pour repérer les réveils qui ne sont jamais arrivés et voir comment "
        "le précédent s’est terminé.",
    "frame_data.kind_label": "Type de cadre et format d’image",
    "frame_data.kind_purpose":
        "Pour envoyer une image adaptée à l’écran.",
    "frame_data.time_label": "Heure de chaque rapport",
    "frame_data.time_purpose": "Pour situer chaque valeur dans le temps.",

    # --- Health report ----------------------------------------------
    "frame_data.restart_label": "Dernier redémarrage",
    "frame_data.restart_purpose":
        "L’étape en cours, le type de redémarrage et leur nombre, pour "
        "trouver la cause quand un cadre ne répond plus.",
    "frame_data.memory_label": "Mémoire libre minimale",
    "frame_data.memory_purpose":
        "Le niveau le plus bas atteint, pour repérer un problème de mémoire "
        "qui s’aggrave lentement.",
    "frame_data.wifi_label": "Pourquoi son Wi-Fi s’est coupé en dernier",
    "frame_data.wifi_purpose":
        "Le code de la raison et le canal Wi-Fi utilisé, pour distinguer un "
        "mauvais mot de passe d’un signal faible, et si un nouveau réseau a "
        "été refusé ou rejoint.",
    "frame_data.failed_label": "Derniers réveils échoués",
    "frame_data.failed_purpose":
        "L’étape qui a échoué et le nombre d’échecs de suite, pour expliquer "
        "ensuite une période de silence.",
    "frame_data.screen_label": "Défauts de l’écran",
    "frame_data.screen_purpose":
        "Deux compteurs, pour repérer un écran qui faiblit.",
    "frame_data.refused_label": "Rapports refusés par le serveur",
    "frame_data.refused_purpose":
        "Pour repérer une panne du signalement lui-même.",

    # --- Never sent -------------------------------------------------
    "frame_data.never_wifi_name": "Le nom de votre réseau Wi-Fi",
    "frame_data.never_router": "L’identifiant de votre box",
    "frame_data.never_password": "Votre mot de passe Wi-Fi",
    "frame_data.never_address": "L’adresse de votre cadre sur votre réseau",
    "frame_data.never_location": "L’endroit où vous habitez",
    "frame_data.never_text": "Du texte libre venant du cadre lui-même",
    "frame_data.never_guard_label": "Tout le reste est refusé",
    "frame_data.never_guard_detail":
        "Un rapport ne peut contenir que des nombres et de courts mots "
        "fixes. Le serveur rejette en entier un rapport qui contient autre "
        "chose.",

    # --- What is sent with your message ------------------------------
    "frame_data.feedback_message_label": "Votre message",
    "frame_data.feedback_paragraph":
        "Votre message est transmis à l’équipe SkyPane avec un court état de "
        "votre cadre : niveau de batterie, dernier contact, version du "
        "logiciel et problèmes récents. Le nom de votre Wi-Fi, les détails du "
        "réseau et votre position ne sont jamais joints. Les messages sont "
        "conservés %d mois. Seules les personnes qui gèrent SkyPane peuvent "
        "les lire.",
    "frame_data.feedback_battery": "Niveau de batterie",
    "frame_data.feedback_contact": "Dernier contact",
    "frame_data.feedback_software": "Version du logiciel",
    "frame_data.feedback_problems": "Problèmes récents",
    "frame_data.feedback_never_label": "Jamais joint",
    "frame_data.feedback_never_detail":
        "Le nom de votre Wi-Fi, les détails du réseau et votre position.",
    "frame_data.feedback_delete_label": "Supprimé avec votre compte",
    "frame_data.feedback_delete_detail":
        "Supprimer votre compte supprime les messages que vous avez envoyés. "
        "Les sauvegardes suivent au fil de leur renouvellement.",

    # --- Who can see it ---------------------------------------------
    "frame_data.seen_runner_label": "La personne qui gère SkyPane",
    "frame_data.seen_runner_detail":
        "Voit chaque valeur, en détail, sur une console privée.",
    "frame_data.seen_household_label":
        "Vous et les personnes avec qui vous partagez le cadre",
    "frame_data.seen_household_detail":
        "Vous voyez, comme les personnes qui partagent le cadre, le niveau "
        "de batterie et, quand quelque chose semble anormal, une courte "
        "phrase. Rien de plus.",
    "frame_data.seen_nobody_label": "Personne d’autre",
    "frame_data.seen_nobody_detail":
        "Rien n’est transmis à d’autres sociétés ou services. Les valeurs "
        "restent sur le serveur de SkyPane, loué auprès d’un hébergeur.",

    # --- Copies and logs --------------------------------------------
    "frame_data.copy_backup_label": "Sauvegardes de nuit",
    "frame_data.copy_backup_detail":
        "Elles contiennent ces valeurs tant qu’une copie existe. Les %d "
        "plus récentes restent sur le serveur. Une copie est aussi "
        "récupérée chaque nuit sur un ordinateur privé de la personne qui "
        "gère SkyPane, qui garde les plus anciennes pendant une durée "
        "limitée.",
    "frame_data.copy_archive_label": "Cadres retirés ou donnés",
    "frame_data.copy_archive_detail":
        "Quand un cadre est retiré ou donné à quelqu’un d’autre, une copie "
        "de son historique est conservée pour pouvoir le restaurer. Ces "
        "copies n’ont pas de date de fin.",
    "frame_data.copy_web_label": "Journal du serveur web",
    "frame_data.copy_web_detail":
        "Il note chaque requête avec l’adresse internet d’où elle vient et "
        "les valeurs envoyées dans ses en-têtes, comme le niveau de "
        "batterie et la version du logiciel. Le rapport de santé et les "
        "durées de réveil n’y figurent pas. Seule la personne qui gère "
        "SkyPane peut le lire. Il est renouvelé à une taille fixe et seuls "
        "les fichiers les plus récents sont gardés.",
    "frame_data.copy_app_label": "Journal du serveur",
    "frame_data.copy_app_detail":
        "Il note le niveau de batterie, la version du logiciel, la raison "
        "du redémarrage, la puissance du signal Wi-Fi et le résultat de la "
        "mise à jour de chaque réveil, et rien d’autre du rapport. Seule la "
        "personne qui gère SkyPane peut le lire. Le service de journaux du "
        "système le renouvelle selon sa taille.",
}
