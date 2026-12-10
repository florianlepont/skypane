# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-only
"""French strings for the Reset a frame page. The source-side Message for
each id is declared in companion/pages/reset_page.py; this module only
carries the French.
"""

MESSAGES = {
    "admin_reset.title": "Réglages d’usine",
    "admin_reset.purpose":
        "Donnez un nouveau secret à un cadre déjà préparé, par USB, après "
        "avoir saisi son adresse.",
    "admin_reset.step_check":
        "Vérifiez, saisissez l’adresse et réinitialisez",
    "admin_reset.step_type_help":
        "Choisissez le type de matériel du cadre à réinitialiser et la "
        "version à y écrire.",
    "admin_reset.failed_title": "Non réinitialisé",
    "admin_reset.port_help":
        "Débranchez d’abord le cadre en service : il ne doit pas être sur "
        "le câble. Branchez le cadre à réinitialiser à cet ordinateur avec un "
        "câble USB et appuyez sur son bouton Reset, puis choisissez son port "
        "USB. Rien n’est écrit à cette étape.",
    "admin_reset.check_help":
        "L’adresse est lue sur la puce. Saisissez-la ci-dessous pour confirmer "
        "que c’est bien le cadre à réinitialiser. Rien n’est écrit avant.",
    "admin_reset.expected_label": "Adresse d’où vous venez",
    "admin_reset.warning_title": "Cela efface les réglages du cadre",
    "admin_reset.warning":
        "Le cadre reçoit un nouveau secret et perd ses réglages, y compris "
        "son réseau. Il est aussi retiré du compte de son propriétaire : "
        "celui-ci devra le configurer depuis un téléphone et l’associer à "
        "nouveau.",
    "admin_reset.confirm_label": "Saisissez l’adresse lue sur la puce",
    "admin_reset.confirm_help":
        "Majuscules ou minuscules, avec ou sans deux-points ni tirets.",
    "admin_reset.reset": "Réinitialiser ce cadre",
    "admin_reset.noscript":
        "La réinitialisation d’un cadre demande JavaScript et un navigateur "
        "de bureau compatible avec Web Serial, comme Chrome ou Edge. Les "
        "étapes sont listées ci-dessous, mais elles ne sont pas utilisables "
        "dans ce navigateur en l’état.",
    "admin_reset.done_title": "Cadre réinitialisé",
    "admin_reset.done_hint":
        "Ce cadre n’a pas encore de réseau et n’est plus sur aucun compte. "
        "Son propriétaire le configure depuis un téléphone et l’associe à "
        "nouveau.",
    "admin_reset.ready":
        "Vérifiez l’adresse, saisissez-la, puis réinitialisez le cadre.",
    "admin_reset.registering":
        "Remplacement du secret du cadre sur le serveur…",
    "admin_reset.done":
        "Cadre réinitialisé. Il attend d’être configuré et associé à nouveau.",
    "admin_reset.failed_write":
        "L’écriture sur le cadre a échoué. L’enregistrement du cadre sur le "
        "serveur n’a pas été modifié. Débranchez le cadre, rebranchez-le et "
        "réessayez.",
    "admin_reset.failed_verify":
        "La mémoire du cadre ne correspond pas au fichier écrit (%s). "
        "L’enregistrement du cadre sur le serveur n’a pas été modifié. "
        "Réessayez.",
    "admin_reset.failed_commit":
        "Le cadre a été écrit mais son enregistrement n’a pas pu être mis à "
        "jour. Réessayez : il recevra un nouveau secret.",
    "admin_reset.refused_new":
        "Ce cadre n’est pas enregistré, il n’y a donc rien à réinitialiser. "
        "Rien n’a été écrit. Pour installer un nouveau cadre, utilisez "
        "Préparer un cadre.",
    "admin_reset.refused_type_mismatch":
        "Ce cadre est enregistré sous un autre type de matériel. Rien n’a "
        "été écrit. Choisissez son type de matériel et réessayez.",
    "admin_reset.refused_prefill_mismatch":
        "Ce n’est pas le cadre que vous veniez réinitialiser : son "
        "adresse n’est pas celle d’où vous venez. Rien n’a été écrit.",
}
