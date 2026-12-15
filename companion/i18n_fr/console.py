# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-only
"""French strings for text that only the administrator Console shows: the one-line
descriptions of the frame settings, the dialog helper lines, the Battery and Versions pages.
The source-side Message of each id is declared in the module that renders it.

Copy follows sentence case, the typographic apostrophe (U+2019, never a straight quote) and a
non-breaking space (U+00A0) before ":" ";" "?" "!" and before "%".
"""

MESSAGES = {
    "console.brief_wake_interval":
        "Quand le cadre se connecte au serveur pour récupérer l’image",
    "console.brief_image_refresh": "Redessin de l’image",
    "console.brief_led": "S’allume à chaque vérification",
    "console.info_tip": "À propos : %s",
    "console.brief_updates_off":
        "Désactivé\u00a0: la mise à jour reste proposée sur cette page.",
    "console.helper_rename": "Ce nom apparaît dans votre liste de cadres.",
    "console.helper_invite":
        "Vous recevrez un lien à lui transmettre, affiché une seule fois.",
    "console.versions_state": "État",
    "console.versions_software": "Logiciel",
}
