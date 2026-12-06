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
    "admin_prepare.step_type": "Type de matériel et version",
    "admin_prepare.step_port": "Branchez le cadre",
    "admin_prepare.step_check": "Vérifiez et préparez",
    "admin_prepare.step_type_help":
        "Choisissez le type de matériel du cadre et la version à y écrire.",
    "admin_prepare.port_done": "Cadre connecté",
    "admin_prepare.continue": "Continuer",
    "admin_prepare.recommended": "Recommandée",
    "admin_prepare.fact_chip": "Puce",
    "admin_prepare.fact_type": "Type de matériel",
    "admin_prepare.fact_address": "Adresse",
    "admin_prepare.type_option": "%s \u2013 batterie de %s mAh",
    "admin_prepare.pack_hint":
        "Chaque type indique la batterie qui est enregistrée avec le cadre.",
    "admin_prepare.port_help":
        "Branchez le cadre à cet ordinateur avec un câble USB et appuyez sur "
        "son bouton Reset, puis choisissez son port USB. Rien n’est écrit à "
        "cette étape.",
    "admin_prepare.check_help":
        "L’adresse est lue sur la puce. La préparation écrit la version sur "
        "le cadre et l’enregistre.",
    "admin_prepare.note_label": "Note sur la batterie (facultatif)",
    "admin_prepare.note_help":
        "Seulement si la batterie de ce cadre n’est pas la batterie standard.",
    "admin_prepare.no_network":
        "Ce cadre n’a pas encore de réseau. Tant que son propriétaire n’en a "
        "pas défini un depuis un téléphone, il affiche un écran d’erreur et "
        "n’atteint pas le serveur.",
    "admin_prepare.address_missing_title":
        "L’adresse des cadres n’est pas définie",
    "admin_prepare.address_missing":
        "L’adresse que les cadres appellent n’est pas définie sur le "
        "serveur, ou n’est pas valide\u00a0: aucun cadre ne peut encore être "
        "préparé. La personne qui gère le serveur la définit "
        "(SKYPANE_DEVICE_BASE_URL) et redémarre l’application.",
    "admin_prepare.done_title": "Cadre prêt",
    "admin_prepare.done_pack": "Batterie enregistrée",
    "admin_prepare.label_link": "Imprimer l’étiquette",
    "admin_prepare.contact_label": "Premier contact",
    "admin_prepare.contact_not_yet": "Pas encore",
    "admin_prepare.contact_hint":
        "Ce cadre n’a pas encore de réseau. Son propriétaire le définit "
        "depuis un téléphone.",
    "admin_prepare.recent_title": "Cadres préparés récemment",
    "admin_prepare.recent_empty": "Aucun cadre n’a encore été préparé.",
    "admin_prepare.recent_prepared": "Préparé le %s",
    "admin_prepare.recent_reset": "Réinitialisé le %s",
    "admin_prepare.recent_link": "Étiquette",
    "admin_prepare.recent_link_aria": "Ouvrir l’étiquette du cadre %s",
    "admin_prepare.loading": "Chargement des fichiers de la version…",
    "admin_prepare.ready_to_connect":
        "Branchez le cadre, appuyez sur son bouton Reset, puis choisissez le "
        "port USB.",
    "admin_prepare.connecting": "Connexion au cadre…",
    "admin_prepare.checking": "Vérification de ce cadre auprès du serveur…",
    "admin_prepare.ready":
        "Vérifiez l’adresse, puis préparez le cadre.",
    "admin_prepare.writing":
        "Écriture sur le cadre. Gardez cet onglet au premier plan et le câble "
        "branché.",
    "admin_prepare.verifying": "Relecture de tout pour vérification…",
    "admin_prepare.registering": "Enregistrement du cadre…",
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
        "Débranchez le cadre, rebranchez-le et recommencez.",
    "admin_prepare.failed_verify":
        "Le cadre ne se relit pas correctement (%s). Rien n’a été "
        "enregistré. Recommencez.",
    "admin_prepare.failed_commit":
        "Le cadre a été écrit mais n’a pas pu être enregistré. "
        "Recommencez : il recevra un nouveau secret.",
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
        "La taille de la mémoire flash de la carte branchée n’est pas celle "
        "de ce type de matériel. Rien n’a été écrit.",
    "admin_prepare.refused_unknown_type":
        "Ce type de matériel ne peut pas être préparé. Rien n’a été écrit.",
    "admin_prepare.address_not_set":
        "L’adresse que les cadres appellent n’est pas définie sur le "
        "serveur : aucun cadre ne peut encore être préparé. Rien n’a été "
        "écrit.",
    "admin_prepare.retry": "Réessayer",
    "admin_prepare.another": "Préparer le cadre suivant",
    "admin_prepare.start_over": "Recommencer",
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
    "admin_prepare.pack_note": "Note\u00a0: %s",
    "admin_prepare.contact_enrolled":
        "Enregistré\u00a0: le cadre s’est présenté au serveur",
    "admin_prepare.contact_seen": "Vu",
    "admin_prepare.contact_seen_firmware": "Vu, logiciel %s",
    "admin_prepare.contact_paired": "Associé à son propriétaire",
    "admin_prepare.action_frame_prepare": "Cadre préparé",
    "admin_prepare.reset_link": "Réinitialiser ce cadre…",
    "admin_prepare.action_frame_reset": "Cadre réinitialisé",
}
