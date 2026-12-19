# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-only
"""French strings for the Prepare a frame page. The source-side Message for
each id is declared in companion/pages/prepare_page.py; this module only
carries the French.
"""

MESSAGES = {
    "admin_prepare.title": "Préparer un cadre",
    "admin_prepare.purpose":
        "Écrivez une version publiée sur un nouveau cadre par USB, puis "
        "enregistrez-le.",
    "admin_prepare.type_label": "Type de matériel",
    "admin_prepare.release_label": "Version",
    "admin_prepare.no_release":
        "Aucune version ne peut être installée pour l’instant.",
    "admin_prepare.connect": "Connecter le cadre",
    "admin_prepare.prepare": "Préparer ce cadre",
    "admin_prepare.details": "Détails pour le support",
    "admin_prepare.noscript":
        "La préparation d’un cadre demande JavaScript et un navigateur de "
        "bureau compatible avec Web Serial, comme Chrome ou Edge. Les étapes "
        "sont listées ci-dessous, mais elles ne sont pas utilisables dans ce "
        "navigateur en l’état.",
    "admin_prepare.step_type": "Configuration",
    "admin_prepare.step_port": "Branchement",
    "admin_prepare.step_check": "Installation",
    "admin_prepare.step_type_help":
        "Choisissez le type de matériel du cadre et la version à y écrire.",
    "admin_prepare.step_type_help_profile":
        "Choisissez le type de matériel, la version à écrire et le profil du cadre.",
    "admin_prepare.profile_placeholder": "Choisir…",
    "admin_prepare.summary_type_profile": "%s, %s, version %s",
    "admin_prepare.profile_refused": "Choisissez le profil du cadre, puis réessayez.",
    "admin_prepare.port_done": "branché en USB",
    "admin_prepare.continue": "Continuer",
    "admin_prepare.recommended": "Recommandée",
    "admin_prepare.fact_chip": "Puce",
    "admin_prepare.fact_type": "Type de matériel",
    "admin_prepare.fact_address": "Adresse",
    "admin_prepare.type_option": "%s \u2013 batterie de %s mAh",
    "admin_prepare.port_help":
        "Branchez le cadre à cet ordinateur avec un câble USB et appuyez sur "
        "son bouton Reset, puis choisissez son port USB. Rien n’est écrit à "
        "cette étape.",
    "admin_prepare.check_help":
        "L’adresse est lue sur la puce. La préparation écrit la version sur "
        "le cadre et l’enregistre.",
    "admin_prepare.address_missing_title":
        "L’adresse des cadres n’est pas définie",
    "admin_prepare.address_missing":
        "L’adresse que les cadres appellent n’est pas définie sur le "
        "serveur, ou n’est pas valide\u00a0: aucun cadre ne peut encore être "
        "préparé. La personne qui gère le serveur la définit "
        "(SKYPANE_DEVICE_BASE_URL) et redémarre l’application.",
    "admin_prepare.done_title": "Cadre prêt",
    "admin_prepare.done_pack": "Batterie",
    "admin_prepare.label_link": "Imprimer l’étiquette",
    "admin_prepare.contact_label": "Premier contact",
    "admin_prepare.contact_not_yet": "En attente",
    "admin_prepare.open_in_fleet": "Ouvrir dans la flotte",
    "admin_prepare.type_short_ee02": "Cadre 13,3\u00a0pouces (EE02)",
    "admin_prepare.type_short_ee04": "Cadre 7,3\u00a0pouces (EE04)",
    "admin_prepare.loading": "Chargement des fichiers de la version…",
    "admin_prepare.ready_to_connect":
        "Branchez le cadre, appuyez sur son bouton Reset, puis choisissez le "
        "port USB.",
    "admin_prepare.connecting": "Connexion au cadre…",
    "admin_prepare.checking": "Vérification de ce cadre auprès du serveur…",
    "admin_prepare.stage_erase": "Effacement\u00a0: %s",
    "admin_prepare.stage_write": "Écriture\u00a0: %s",
    "admin_prepare.stage_write_again": "Nouvelle écriture\u00a0: %s",
    "admin_prepare.stage_verify": "Vérification\u00a0: %s",
    "admin_prepare.stage_register": "Enregistrement du cadre sur le serveur",
    "admin_prepare.stage_restart": "Redémarrage du cadre",
    "admin_prepare.region_bootloader": "programme de démarrage",
    "admin_prepare.region_partition_table": "table des partitions",
    "admin_prepare.region_ota_data": "données de démarrage",
    "admin_prepare.region_app": "application",
    "admin_prepare.region_nvs": "zone des réglages",
    "admin_prepare.region_secret": "secret",
    "admin_prepare.region_other": "zone",
    "admin_prepare.row_connect": "Connexion",
    "admin_prepare.row_verify": "Vérification",
    "admin_prepare.row_register": "Enregistrement",
    "admin_prepare.row_restart": "Redémarrage",
    "admin_prepare.d_done": "Terminé",
    "admin_prepare.d_progress": "En cours",
    "admin_prepare.d_writing": "Écriture",
    "admin_prepare.d_erasing": "Effacement",
    "admin_prepare.d_again": "Nouvelle écriture",
    "admin_prepare.d_waiting": "En attente",
    "admin_prepare.d_failed": "Échec",
    "admin_prepare.size_kb": "%s\u00a0ko",
    "admin_prepare.sub_write":
        "Gardez cet onglet au premier plan et le câble branché.",
    "admin_prepare.sub_retry":
        "Un contrôle a trouvé une différence dans cette zone. Elle est "
        "écrite une fois de plus (essai %s sur 2). La barre ne recule pas.",
    "admin_prepare.sub_verify":
        "La puce calcule sa propre empreinte de chaque zone et la page la "
        "compare.",
    "admin_prepare.sub_register":
        "Tout ce qui a été écrit correspond. Le serveur enregistre le cadre.",
    "admin_prepare.sub_restart":
        "Le cadre redémarre pour lancer la version écrite.",
    "admin_prepare.sub_failed_bar":
        "La barre s’est arrêtée là où elle était. Rien n’est caché ni remis à zéro.",
    "admin_prepare.done":
        "Cadre préparé. Il attend son premier contact.",
    "admin_prepare.failed_download":
        "Les fichiers de la version n’ont pas pu être chargés. Rechargez la "
        "page et réessayez.",
    "admin_prepare.failed_signature":
        "Cette version n’est pas signée avec la clé de publication de "
        "SkyPane : elle n’a pas été utilisée. Rien n’a été écrit. Choisissez "
        "une autre version.",
    "admin_prepare.failed_plan":
        "La disposition de la mémoire flash de cette version ne peut pas être "
        "écrite sans risque. Rien n’a été écrit. Choisissez une autre version.",
    "admin_prepare.failed_connect":
        "Impossible de se connecter au cadre. Vérifiez le câble, appuyez sur "
        "Reset sur le cadre, puis choisissez de nouveau le port USB.",
    "admin_prepare.failed_check":
        "Le serveur n’a pas pu vérifier ce cadre. Rien n’a été écrit.",
    "admin_prepare.failed_write":
        "L’écriture sur le cadre a échoué. Rien n’a été enregistré. "
        "Débranchez le cadre, rebranchez-le et réessayez.",
    "admin_prepare.failed_write_region":
        "L’écriture sur le cadre a échoué (%s). Rien n’a été enregistré. "
        "Débranchez le cadre, rebranchez-le et réessayez.",
    "admin_prepare.failed_verify":
        "La mémoire du cadre ne correspond pas au fichier écrit (%s). Rien "
        "n’a été enregistré. Réessayez.",
    "admin_prepare.failed_commit":
        "Le cadre a été écrit mais n’a pas pu être enregistré. "
        "Réessayez : il recevra un nouveau secret.",
    "admin_prepare.refused_registered":
        "Ce cadre est déjà enregistré. Rien n’a été écrit.",
    "admin_prepare.refused_pending":
        "Ce cadre attend déjà son association. Rien n’a été écrit.",
    "admin_prepare.refused_retired":
        "Ce cadre a été retiré. Rien n’a été écrit.",
    "admin_prepare.refused_live":
        "C’est le cadre en service. Il n’a pas été modifié et continue de "
        "fonctionner.",
    "admin_prepare.refused_wrong_chip":
        "La carte branchée n’est pas un ESP32-S3, la puce des cadres. Rien "
        "n’a été écrit.",
    "admin_prepare.refused_wrong_flash":
        "La mémoire flash de la carte branchée est plus petite que celle dont "
        "ce type de matériel a besoin. Rien n’a été écrit.",
    "admin_prepare.refused_unknown_type":
        "Ce type de matériel ne peut pas être préparé. Rien n’a été écrit.",
    "admin_prepare.address_not_set":
        "L’adresse que les cadres appellent n’est pas définie sur le "
        "serveur : aucun cadre ne peut encore être préparé. Rien n’a été "
        "écrit.",
    "admin_prepare.retry": "Réessayer",
    "admin_prepare.back": "Retour",
    "admin_prepare.another": "Préparer le cadre suivant",
    "admin_prepare.failed_title": "Non préparé",
    "admin_prepare.unsupported_title":
        "Ce navigateur ne peut pas atteindre un port USB.",
    "admin_prepare.unsupported_browser":
        "Ce navigateur ne peut pas installer un cadre\u00a0: il n’a pas Web "
        "Serial, qui permet à la page de parler au port USB. Utilisez Chrome "
        "ou Edge sur ordinateur. Les autres navigateurs n’ont pas été testés.",
    "admin_prepare.failed_check_unavailable":
        "Le serveur ne peut pas consulter son registre pour l’instant. Rien "
        "n’a été écrit. Réessayez dans un instant.",
    "admin_prepare.failed_throttled":
        "Trop de tentatives refusées depuis cette session. Rien n’a été "
        "écrit. Attendez %s s avant de réessayer.",
    "admin_prepare.failed_throttled_soon":
        "Trop de tentatives refusées depuis cette session. Rien n’a été "
        "écrit. Attendez un peu avant de réessayer.",
    "admin_prepare.number_sample": "10\u202f000",
    "admin_prepare.pack_value": "%s\u00a0mAh",
    "admin_prepare.summary_type": "%s, version %s",
    "admin_prepare.summary_check": "version %s écrite et vérifiée",
    "admin_prepare.contact_enrolled":
        "Enregistré\u00a0: le cadre s’est présenté au serveur",
    "admin_prepare.contact_seen": "Vu",
    "admin_prepare.contact_seen_firmware": "Vu, logiciel %s",
    "admin_prepare.contact_paired": "Associé à son propriétaire",
    "admin_prepare.action_frame_prepare": "Cadre préparé",
    "admin_prepare.step_selftest": "Autotest",
    "admin_prepare.step_selftest_help":
        "Au redémarrage, le cadre vérifie son Wi-Fi, sa batterie et son écran, "
        "et cette page affiche le résultat.",
    "admin_prepare.check_battery": "Batterie",
    "admin_prepare.check_display": "Écran",
    "admin_prepare.selftest_run_again": "Relancer l’autotest",
    "admin_prepare.selftest_continue_anyway": "Continuer quand même",
    "admin_prepare.selftest_skip": "Passer",
    "admin_prepare.selftest_done": "Terminé",
    "admin_prepare.selftest_confirm_help":
        "Confirmez chaque contrôle échoué pour continuer.",
    "admin_prepare.selftest_waiting":
        "Attente du redémarrage du cadre et de son autotest…",
    "admin_prepare.selftest_waiting_sub":
        "Gardez le câble branché. Cela prend quelques secondes.",
    "admin_prepare.selftest_running": "Autotest en cours…",
    "admin_prepare.selftest_passed": "Autotest réussi",
    "admin_prepare.selftest_failed": "Autotest échoué",
    "admin_prepare.selftest_skipped": "Autotest ignoré",
    "admin_prepare.selftest_failed_text":
        "Un contrôle n’a pas réussi. Le cadre reste enregistré\u00a0; rien "
        "n’a été annulé. Relancez l’autotest, ou continuez quand même si "
        "c’est voulu (par exemple pas de batterie volontairement).",
    "admin_prepare.selftest_not_reported":
        "Aucun résultat d’autotest n’a été reçu. Le cadre a peut-être "
        "redémarré, n’est peut-être pas entièrement connecté, ou sa version "
        "ne rapporte peut-être pas d’autotest. Il a quand même été préparé et "
        "enregistré.",
    "admin_prepare.selftest_device_lost":
        "Le cadre s’est tu avant la fin de l’autotest. Appuyez sur son bouton "
        "Reset pour le relancer, ou passez cette étape.",
    "admin_prepare.selftest_wrong_frame":
        "Le cadre branché n’est pas celui qui vient d’être préparé\u00a0: "
        "rien n’a été écrit. Rebranchez ce cadre, ou passez l’autotest.",
    "admin_prepare.selftest_no_port":
        "Le port USB du cadre n’a pas pu être ouvert. Vérifiez le câble, puis "
        "relancez l’autotest ou passez-le.",
    "admin_prepare.selftest_rewrite_failed":
        "L’écriture sur le cadre a échoué\u00a0: l’autotest n’a pas pu être "
        "relancé. Le cadre reste enregistré. Relancez l’autotest, ou "
        "passez-le.",
    "admin_prepare.res_network_ok": "%s réseaux, meilleur signal %s\u00a0dBm",
    "admin_prepare.res_network_one": "1 réseau, meilleur signal %s\u00a0dBm",
    "admin_prepare.res_network_fail": "Aucun réseau détecté",
    "admin_prepare.res_battery_ok": "%s\u00a0mV \u00b7 %s",
    "admin_prepare.verdict_voltage_plausible": "tension plausible",
    "admin_prepare.res_battery_fail": "Pas de batterie ou lecture invalide",
    "admin_prepare.res_display_ok": "Répond",
    "admin_prepare.res_display_fail": "Ne répond pas",
    "admin_prepare.res_display_init": "Ne répond pas (démarrage impossible)",
    "admin_prepare.res_display_timeout":
        "Ne répond pas (pas de réponse à temps)",
    "admin_prepare.res_display_busy": "Ne répond pas (reste occupé)",
    "admin_prepare.res_pending": "Vérification…",
    "admin_prepare.res_waiting": "En attente…",
    "admin_prepare.res_none": "Pas de résultat",
    "admin_prepare.ck_ok": "Réussi",
    "admin_prepare.ck_fail": "Échec",
    "admin_prepare.ck_wait": "En attente",
    "admin_prepare.ck_run": "Vérification",
    "admin_prepare.ck_none": "Pas de résultat",
    "admin_prepare.selftest_confirm_btn": "Confirmer\u00a0: %s",
    "admin_prepare.selftest_confirmed": "Confirmé",
    "admin_prepare.reset_link": "Réinitialiser ce cadre…",
    "admin_prepare.action_frame_reset": "Cadre réinitialisé",
    "admin_prepare.action_frame_selftest": "Autotest du cadre",
}
