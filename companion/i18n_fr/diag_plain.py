# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-only
"""French sentences and tips of the plain-language state on Home. The
source-side Message for each id is declared in companion/diag_plain.py; this
module only carries the French. The tone is calm, with no alarm word and no
number; the frame is a "cadre".
"""

MESSAGES = {
    "diag_plain.sentence_restarted":
        "Votre cadre a redémarré de façon inattendue ces derniers jours.",
    "diag_plain.tip_restarted":
        "Il se rétablit généralement tout seul.",
    "diag_plain.sentence_power":
        "L’alimentation de votre cadre a faibli et il a redémarré ces "
        "derniers jours.",
    "diag_plain.tip_power":
        "Vérifiez que sa batterie est chargée ou que son câble est bien "
        "branché.",
    "diag_plain.sentence_wifi":
        "Votre cadre a eu du mal à rejoindre votre réseau Wi-Fi ces "
        "derniers jours.",
    "diag_plain.tip_wifi":
        "Vérifiez que votre box est allumée et que le mot de passe du Wi-Fi "
        "n’a pas changé.",
    "diag_plain.sentence_screen":
        "L’écran de votre cadre a signalé un problème lors d’une "
        "actualisation.",
    "diag_plain.tip_screen":
        "Il se rétablit généralement tout seul.",
}
