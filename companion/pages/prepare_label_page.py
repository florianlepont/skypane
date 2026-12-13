# SPDX-License-Identifier: AGPL-3.0-only
"""The identity label of a prepared frame: markup only.

The label is what an administrator prints and sticks on a frame. It carries
the frame's random label id, its hardware type's name, a QR code to the
pairing page and a short printed address of the page that discloses what a
frame sends, and the frame's MAC address so the sticker tells frames apart
before they are powered. It never carries a secret, a hash, a pairing code, a
frame name or an owner: its inputs are the label id, the type name, the MAC
address and two addresses built from configuration, nothing else. A dashed
frame at the label's edge is the line to cut along.

The QR is drawn from the encoder's module matrix, so the encoded address
appears nowhere in the markup. The page uses no script and no form; printing
is the browser's own print command.
"""
from urllib.parse import urlsplit

from companion import i18n
from companion.ui.base import SITE_TITLE
from companion.ui.base import escape_html as _esc
from companion.ui.base import escaped_message as _t
from server import label_qr

# The page that discloses what a frame sends. It equals
# `FRAME_DATA_ROUTE`, which cannot be imported here (that
# module reaches the console route table through the layout); a test pins it.
FRAME_DATA_ROUTE = "/frame-data"

TITLE = i18n.msg("admin_prepare_label.title", "Frame label")
PURPOSE = i18n.msg(
    "admin_prepare_label.purpose", "Print this label and stick it on the frame.")
_HINT = i18n.msg(
    "admin_prepare_label.hint",
    "Use your browser's print command. Only the label is printed, at label size. "
    "It holds no secret and no pairing code.")
_QR_ALT = i18n.msg(
    "admin_prepare_label.qr_alt", "QR code that opens the Add a frame page")
_SCAN = i18n.msg("admin_prepare_label.scan", "Scan to add this frame")
_UNAVAILABLE = i18n.msg(
    "admin_prepare_label.unavailable",
    "The public address of this site is not set on the server, so the label "
    "cannot be made yet.")


def address_text(origin):
    """The short printed address of the frame-data page: the origin's host
    (and port, when it has one) without its scheme, then the page's path."""
    return urlsplit(origin).netloc + FRAME_DATA_ROUTE


def label_html(label_id, type_name, mac, pairing_url, origin):
    """The label itself. `mac` is the frame's address, printed upper-case with colons;
    `pairing_url` is the address the QR encodes and
    `origin` the configured public origin the printed address is built from;
    every text value is escaped and the QR text appears nowhere."""
    return (
        '<article class="prepare-label" aria-label="%s">'
        '<div class="prepare-label__qr" role="img" aria-label="%s">%s</div>'
        '<div class="prepare-label__text">'
        '<p class="prepare-label__brand">%s</p>'
        '<p class="prepare-label__type">%s</p>'
        '<p class="prepare-label__scan">%s</p>'
        '<p class="prepare-label__mac mono">%s</p></div>'
        '<p class="prepare-label__address">%s</p>'
        '<p class="prepare-label__id mono">%s</p>'
        "</article>"
    ) % (
        _t(TITLE), _t(_QR_ALT), label_qr.qr_svg(pairing_url), _esc(SITE_TITLE),
        _esc(type_name), _t(_SCAN), _esc(mac.upper()), _esc(address_text(origin)), _esc(label_id))


def render_body(label_markup):
    """The page body around a label: the print hint, then the label."""
    return (
        '<section class="prepare-label-sheet">'
        '<p class="text-label prepare-label-hint">%s</p>%s</section>'
    ) % (_t(_HINT), label_markup)


def unavailable_html():
    """The notice shown instead of a label when no public origin is set."""
    return '<p class="text-label prepare-label-notice" role="status">%s</p>' % _t(_UNAVAILABLE)
