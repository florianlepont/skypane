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
    "admin_reset.expected_label": "Cadre à réinitialiser",
    "admin_reset.notice_title": "Il repart de zéro",
    "admin_reset.notice_secret": "Un nouveau secret lui est donné.",
    "admin_reset.notice_settings": "Ses réglages sont oubliés, réseau compris.",
    "admin_reset.notice_owner":
        "Il quitte le compte de son propriétaire, qui devra le réassocier "
        "depuis son téléphone.",
    "admin_reset.confirm_label":
        "Tapez l’adresse lue sur la puce pour confirmer",
    "admin_reset.confirm_help":
        "Majuscules ou minuscules, avec ou sans deux-points ni tirets.",
    "admin_reset.confirm_match": "Cette adresse correspond bien au cadre.",
    "admin_reset.reset": "Réinitialiser ce cadre",
    "admin_reset.noscript":
        "La réinitialisation d’un cadre demande JavaScript et un navigateur "
        "de bureau compatible avec Web Serial, comme Chrome ou Edge. Les "
        "étapes sont listées ci-dessous, mais elles ne sont pas utilisables "
        "dans ce navigateur en l’état.",
    "admin_reset.done_title": "Cadre réinitialisé",
    "admin_reset.ready":
        "Vérifiez l’adresse, saisissez-la, puis réinitialisez le cadre.",
    "admin_reset.registering":
        "Remplacement du secret du cadre sur le serveur…",
    "admin_reset.sub_register":
        "Tout ce qui a été écrit correspond. Le serveur remplace le secret du "
        "cadre.",
    "admin_reset.done":
        "Cadre réinitialisé. Il attend d’être configuré et associé à nouveau.",
    "admin_reset.failed_write":
        "L’écriture sur le cadre a échoué. L’enregistrement du cadre sur le "
        "serveur n’a pas été modifié. Débranchez le cadre, rebranchez-le et "
        "réessayez.",
    "admin_reset.failed_write_region":
        "L’écriture sur le cadre a échoué (%s). L’enregistrement du cadre sur "
        "le serveur n’a pas été modifié. Débranchez le cadre, rebranchez-le et "
        "réessayez.",
    "admin_reset.failed_verify":
        "La mémoire du cadre ne correspond pas au fichier écrit (%s). "
        "L’enregistrement du cadre sur le serveur n’a pas été modifié. "
        "Réessayez.",
    "admin_reset.failed_commit":
        "Le cadre a été écrit mais son enregistrement n’a pas pu être mis à "
        "jour. Réessayez : il recevra un nouveau secret.",
    "admin_reset.selftest_not_reported":
        "Aucun résultat d’autotest n’a été reçu. Le cadre a peut-être "
        "redémarré, n’est peut-être pas entièrement connecté, ou sa version "
        "ne rapporte peut-être pas d’autotest. Il a quand même été "
        "réinitialisé.",
    "admin_reset.selftest_wrong_frame":
        "Le cadre branché n’est pas celui qui vient d’être réinitialisé\u00a0: "
        "rien n’a été écrit. Rebranchez ce cadre, ou passez l’autotest.",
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
