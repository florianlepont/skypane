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
    "admin_prepare.connect": "Choisir le port USB",
    "admin_prepare.address_label": "Adresse lue sur la puce",
    "admin_prepare.prepare": "Préparer ce cadre",
    "admin_prepare.details": "Détails techniques",
    "admin_prepare.noscript":
        "La préparation d’un cadre demande JavaScript dans ce navigateur.",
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
    "admin_prepare.action_frame_prepare": "Cadre préparé",
    "admin_prepare.action_frame_reset": "Cadre réinitialisé",
}
