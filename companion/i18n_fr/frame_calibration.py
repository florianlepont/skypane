# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-only
"""French strings for the screen window of a frame in the Console: the row, the dialog,
its refusals and the audit line. The source-side Message for each id is declared in
companion/pages/frame_calibration.py, companion/console/calibration.py and
companion/pages/audit_page.py.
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
}
