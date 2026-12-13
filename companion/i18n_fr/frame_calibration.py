# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-only
"""French strings for the screen window of a frame in the Console: the row, the dialog,
its refusals and the audit line. The source-side Message for each id is declared in
companion/pages/frame_calibration.py, companion/console/calibration.py and
companion/pages/audit_page.py; the read-only Screen window row of the personal Frame
settings page (`frame_settings.*`) is declared in companion/pages/frame_settings_page.py.
"""

MESSAGES = {
    "frame_calibration.window": "Fenêtre d’affichage",
    "frame_calibration.calibrated":
        "Calibrée : pixels cachés à gauche %d, en haut %d, à droite %d, en bas %d.",
    "frame_calibration.type_window":
        "Non calibrée : utilise la fenêtre visible de son type de cadre.",
    "frame_calibration.whole_screen":
        "Ce type de cadre dessine sur tout l’écran : il n’y a pas de fenêtre à calibrer.",
    "frame_calibration.change": "Modifier…",
    "frame_calibration.change_aria": "Modifier la fenêtre d’affichage de %s",
    "frame_calibration.title": "Fenêtre d’affichage de « %s »",
    "frame_calibration.left": "Gauche",
    "frame_calibration.top": "Haut",
    "frame_calibration.right": "Droite",
    "frame_calibration.bottom": "Bas",
    "frame_calibration.helper":
        "Pixels cachés de chaque côté, de 0 à 200, lus sur l’écran de calibrage.",
    "frame_calibration.save": "Enregistrer",
    "frame_calibration.back_to_type": "Revenir à la fenêtre du type",
    "frame_calibration.cancel": "Annuler",
    "frame_calibration.refusal_range":
        "%s : saisissez un nombre entier de 0 à 200.",
    "frame_calibration.refusal_too_small":
        "La fenêtre visible serait plus petite que la moitié de l’écran : "
        "cachez moins de pixels.",
    "frame_calibration.refusal_outside":
        "La fenêtre visible ne tiendrait pas sur l’écran.",
    "frame_calibration.saved_title": "Fenêtre d’affichage enregistrée",
    "frame_calibration.saved":
        "Fenêtre d’affichage de {frame} enregistrée. Le cadre l’utilise dès son "
        "prochain écran.",
    "frame_calibration.cleared_title": "Retour à la fenêtre du type",
    "frame_calibration.cleared": "{frame} utilise de nouveau la fenêtre de son type.",
    "frame_calibration.whole_screen_title": "Rien à calibrer",
    "frame_calibration.refused_title": "Fenêtre d’affichage inchangée",
    "frame_calibration.refused_request":
        "La demande n’a pas été comprise. Rien n’a été modifié.",
    "frame_calibration.action": "Calibrage du cadre",
    "frame_calibration.audit_before": "Avant",
    "frame_calibration.audit_after": "Après",
    "frame_calibration.audit_type_window": "Fenêtre du type",
    "frame_calibration.audit_values": "Gauche %d, haut %d, droite %d, bas %d",
    "frame_calibration.screen": "Écran de calibrage",
    "frame_calibration.screen_off":
        "Non affiché. Il montre des règles pour lire les pixels cachés de chaque côté.",
    "frame_calibration.screen_requested":
        "Demandé : le cadre l’affiche à son prochain réveil.",
    "frame_calibration.screen_showing": "Sur le cadre, se termine %s.",
    "frame_calibration.active_note":
        "Terminer remet l’écran normal : le cadre l’affiche en moins d’une minute.",
    "frame_calibration.held_note":
        "Un cadre éteint, en heures calmes ou à la batterie vide n’obtient jamais "
        "l’écran de calibrage.",
    "frame_calibration.show": "Afficher…",
    "frame_calibration.show_aria": "Afficher l’écran de calibrage sur %s",
    "frame_calibration.show_confirm": "Afficher",
    "frame_calibration.finish": "Terminer",
    "frame_calibration.finish_aria": "Terminer l’écran de calibrage sur %s",
    "frame_calibration.show_title": "Afficher l’écran de calibrage sur « %s » ?",
    "frame_calibration.cost":
        "Le cadre se redessine une fois pour l’afficher et une fois pour revenir à son écran.",
    "frame_calibration.kept":
        "Ses réglages, son historique, son logiciel et son enregistrement ne changent pas.",
    "frame_calibration.limit":
        "Il s’arrête de lui-même 30 minutes après son affichage.",
    "frame_calibration.started_title": "Écran de calibrage demandé",
    "frame_calibration.started":
        "{frame} affiche l’écran de calibrage à son prochain réveil.",
    "frame_calibration.refused_screen_title": "Écran de calibrage non affiché",
    "frame_calibration.refused_off":
        "Le cadre est éteint\u00a0: allumez-le pour afficher l’écran de calibrage.",
    "frame_calibration.refused_quiet":
        "Le cadre est en heures calmes\u00a0: réessayez après.",
    "frame_calibration.refused_battery":
        "La batterie du cadre est vide\u00a0: rechargez-la d’abord.",
    "frame_calibration.preview":
        "Un écran d’exemple dans cette fenêtre (%d × %d pixels)",
    "frame_calibration.preview_alt": "Un écran d’exemple dessiné dans la fenêtre",
    "frame_settings.window": "Fenêtre d’affichage",
    "frame_settings.window_calibrated": "Calibrée pour ce cadre",
    "frame_settings.window_type": "Utilise la fenêtre de son type de cadre",
    "frame_calibration.finished_title": "Écran de calibrage terminé",
    "frame_calibration.finished":
        "{frame} revient à son écran normal en moins d’une minute.",
    "frame_calibration.photo": "Lire depuis une photo",
    "frame_calibration.photo_hint":
        "Prenez la photo bien de face, tout l’écran visible. Elle reste sur cet appareil et "
        "n’est jamais envoyée.",
    "frame_calibration.photo_choose": "Choisir une photo…",
    "frame_calibration.photo_proposed":
        "Lecture proposée d’après la photo, une aide seulement\u00a0: vérifiez chaque nombre sur "
        "les règles avant d’enregistrer.",
    "frame_calibration.photo_check_side":
        "Vérifiez celui-ci sur les règles\u00a0: la photo était difficile à lire de ce côté.",
    "frame_calibration.photo_marks":
        "Les quatre repères carrés n’ont pas été trouvés\u00a0: affichez l’écran de calibrage "
        "et photographiez tout l’écran.",
    "frame_calibration.photo_tilted":
        "La photo est trop de biais\u00a0: prenez-la bien de face.",
    "frame_calibration.photo_unreadable":
        "Les règles n’ont pas pu être lues\u00a0: saisissez les nombres que vous y voyez.",
    "frame_calibration.photo_format":
        "Ce format de photo ne peut pas être lu ici\u00a0: choisissez une photo JPEG ou PNG, ou "
        "réglez l’appareil photo en JPEG.",
    "frame_calibration.photo_failed":
        "La photo n’a pas pu être ouverte\u00a0: essayez-en une autre, ou saisissez les "
        "nombres.",
}
