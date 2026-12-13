# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-only
"""French strings for the calibration step of the guided preparation. The source-side
Message for each id is declared in companion/pages/prepare_page.py (the step's title) and
companion/pages/prepare_calibration_step.py; the sentences of a held frame and of a
refused count are the frame page's own (`frame_calibration.*`).
"""

MESSAGES = {
    "prepare_calibration.step": "Calibrage de l’écran",
    "prepare_calibration.help":
        "Affiche des règles sur le cadre pour lire combien de pixels son passe-partout "
        "cache de chaque côté, puis les enregistre pour ce cadre.",
    "prepare_calibration.waiting":
        "En attente du premier contact du cadre. Il affiche l’écran de calibrage dès "
        "qu’il se connecte.",
    "prepare_calibration.requested":
        "Le cadre s’est connecté : il affiche l’écran de calibrage à son prochain "
        "réveil, dans la minute.",
    "prepare_calibration.showing":
        "L’écran de calibrage est sur le cadre. De chaque côté, saisissez le nombre du "
        "premier trait entièrement visible.",
    "prepare_calibration.ended":
        "L’écran de calibrage s’est arrêté. Relancez pour l’afficher de nouveau.",
    "prepare_calibration.later":
        "Vous pouvez passer et calibrer ce cadre plus tard depuis sa page dans la "
        "Console.",
    "prepare_calibration.save": "Enregistrer la fenêtre",
    "prepare_calibration.skip": "Passer",
    "prepare_calibration.run_again": "Relancer",
    "prepare_calibration.saved":
        "Calibrée : gauche %d, haut %d, droite %d, bas %d",
    "prepare_calibration.skipped":
        "Non calibrée : utilise la fenêtre de son type",
    "prepare_calibration.not_needed":
        "Inutile : ce type de cadre dessine sur tout l’écran",
    "prepare_calibration.unavailable":
        "Le calibrage est injoignable. Passez, ou réessayez.",
    "prepare_calibration.unknown_frame":
        "Ce cadre est introuvable. Passez cette étape.",
    "prepare_calibration.throttled":
        "Trop de tentatives refusées. Patientez un peu, puis réessayez, ou passez.",
}
