# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-only
"""French strings for the frame identity label page. The source-side Message
for each id is declared in companion/pages/prepare_label_page.py; this module
only carries the French.
"""

MESSAGES = {
    "admin_prepare_label.title": "Étiquette du cadre",
    "admin_prepare_label.purpose":
        "Imprimez cette étiquette et collez-la sur le cadre.",
    "admin_prepare_label.hint":
        "Utilisez la commande d’impression de votre navigateur. Seule "
        "l’étiquette est imprimée, à la taille de l’étiquette. Elle ne "
        "contient ni secret ni code d’association.",
    "admin_prepare_label.qr_alt":
        "Code QR qui ouvre la page Ajouter un cadre",
    "admin_prepare_label.scan": "Scannez pour ajouter ce cadre",
    "admin_prepare_label.unavailable":
        "L’adresse publique de ce site n’est pas définie sur le serveur\u00a0: "
        "l’étiquette ne peut pas encore être créée.",
}
