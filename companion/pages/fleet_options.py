# SPDX-License-Identifier: AGPL-3.0-only
"""The Tools section of a frame's Console page: the rows that act on the frame
as a whole (reset its settings, delete its history, factory reset over USB) and
the confirmation dialogs they open.

Markup only. Each row is a key, a short description and one secondary button
that opens a confirmation dialog; the dialogs post to the routes of
`companion.console.lifecycle`, except the factory reset, whose red button is a
link to the USB reset page with the frame's type and address in the URL
fragment (never sent to the server, read by the page's script).

Security invariants:
- Every value written into the markup is escaped; the frame's address goes
  into the fragment only after it matches the shape of a MAC address.
- The page is rendered for an administrator only (the Fleet page is).
"""
import re
from urllib.parse import quote

from companion import i18n
from companion.pages import fleet_page
from companion.ui import console_only, modal as ui_modal
from companion.ui.base import escape_html as _esc, escaped_message as _t, icon_html

_MAC_RE = re.compile(r"[0-9a-f]{2}(:[0-9a-f]{2}){5}\Z")

HEADING = i18n.msg("frame_options.heading", "Tools")

_RESET_KEY = i18n.msg("frame_options.reset_settings", "Reset settings")
_RESET_DESC = i18n.msg(
    "frame_options.reset_settings_description",
    "Puts the connection frequency, the image refresh and the LED back to their defaults.")
_RESET_BUTTON = i18n.msg("frame_options.reset_settings_button", "Reset…")
_RESET_TITLE = i18n.msg("frame_options.reset_settings_title", "Reset the settings of “%s”?")
_RESET_WARN = i18n.msg(
    "frame_options.reset_settings_warning",
    "The settings go back to their default values.")
_RESET_KEPT = i18n.msg(
    "frame_options.reset_settings_kept",
    "The owner, the Wi-Fi, the history and the collection are kept.")
_RESET_CONFIRM = i18n.msg("frame_options.reset_settings_confirm", "Reset")

_DELETE_KEY = i18n.msg("frame_options.delete_history", "Delete history")
_DELETE_DESC = i18n.msg(
    "frame_options.delete_history_description",
    "Erases the flights seen, the battery and the airline collection.")
_DELETE_BUTTON = i18n.msg("frame_options.delete_history_button", "Delete…")
_DELETE_TITLE = i18n.msg("frame_options.delete_history_title", "Delete the history of “%s”?")
_DELETE_WARN = i18n.msg(
    "frame_options.delete_history_warning",
    "The flights seen, the battery measurements and the airline collection are "
    "erased for good.")
_DELETE_KEPT = i18n.msg(
    "frame_options.delete_history_kept",
    "The settings, the owner and the Wi-Fi are kept.")
_DELETE_CONFIRM = i18n.msg("frame_options.delete_history_confirm", "Delete history")

_FACTORY_KEY = i18n.msg("frame_options.factory_reset", "Factory reset")
_FACTORY_DESC = i18n.msg(
    "frame_options.factory_reset_description",
    "Erases everything and makes the frame blank, over USB.")
_FACTORY_BUTTON = i18n.msg("frame_options.factory_reset_button", "Factory reset…")
_FACTORY_TITLE = i18n.msg("frame_options.factory_reset_title", "Factory reset “%s”?")
_FACTORY_WARN_ERASED = i18n.msg(
    "frame_options.factory_reset_erased",
    "The owner, the Wi-Fi, the settings, the history and the gallery are erased.")
_FACTORY_WARN_BLANK = i18n.msg(
    "frame_options.factory_reset_blank",
    "The frame becomes blank. You will need to plug it in over USB and set it up again.")
_FACTORY_CONFIRM = i18n.msg("frame_options.factory_reset_confirm", "Continue with the USB cable")

_UNPAIR_KEY = i18n.msg("frame_options.unpair", "Unpair")
_UNPAIR_DESC = i18n.msg(
    "frame_options.unpair_description",
    "The frame shows nothing more and frees its owner.")
_UNPAIR_BUTTON = i18n.msg("frame_options.unpair_button", "Unpair…")
_UNPAIR_TITLE = i18n.msg("frame_options.unpair_title", "Unpair “%s”?")
_UNPAIR_STOPS = i18n.msg(
    "frame_options.unpair_stops",
    "It stops updating and shows a “retired” screen.")
_UNPAIR_KEPT = i18n.msg(
    "frame_options.unpair_kept",
    "Its data is kept and you can re-activate it later.")
_UNPAIR_CONFIRM = i18n.msg("frame_options.unpair_confirm", "Unpair frame")

_LABEL_KEY = i18n.msg("frame_options.label", "Label")
_LABEL_DESC = i18n.msg(
    "frame_options.label_description", "Prints the frame's identity label again.")
_LABEL_BUTTON = i18n.msg("frame_options.label_button", "Print…")
_LABEL_ARIA = i18n.msg("frame_options.label_aria", "Print the label of %s")

_CANCEL = i18n.msg("frame_options.cancel", "Cancel")

LABEL_SUFFIX = "/label"
RESET_SETTINGS_SUFFIX = "/reset-settings"
DELETE_HISTORY_SUFFIX = "/delete-history"
RETIRE_SUFFIX = "/retire"
RESET_PAGE = "/fleet/reset"
ACTION_PREFIX = "/fleet/frames/"


def _slug(prefix, frame_id):
    return "%s-%s" % (prefix, frame_id.lower().replace("_", "-"))


def display_name(row):
    """The frame's name as the Fleet list shows it."""
    return fleet_page.display_name(row)


def _button(dialog_id, label, aria, danger=False):
    return ui_modal.trigger_html(
        dialog_id, _t(label),
        "fleet-option__button" + (" fleet-option__button--danger" if danger else ""),
        aria)


def _row_html(key, description, button_html):
    """A tool's row: its name, the "i" button that holds its description, its button."""
    return (
        '<li class="row fleet-option"><div class="row__main"><span class="row__text">'
        '<span class="row__label">%s</span>%s</span></div>'
        '%s</li>' % (_t(key), console_only.info_tip_html(i18n.t(key), i18n.t(description)),
                     button_html))


def _effect(text, ok):
    icon = icon_html("icon-check" if ok else "icon-warning", size=20)
    return '<li class="modal__effect modal__effect--%s">%s<span>%s</span></li>' % (
        "ok" if ok else "warn", icon, _esc(text))


def _effects_html(*items):
    """The bordered box of what a dialog changes: (message, ok) pairs, a tick
    for what is kept and a warning mark for what is lost."""
    return '<ul class="modal__effects">%s</ul>' % "".join(
        _effect(i18n.t(message), ok) for message, ok in items)


def _dismiss_href(row):
    return "/fleet?frame=%s" % row.frame_id


def factory_reset_href(row):
    """The USB reset page with the frame's hardware type and address in the
    fragment, so the page opens with the frame chosen. Without a well-formed
    address the page opens plain and the administrator reads it from the chip."""
    if not (row.hardware_type and _MAC_RE.fullmatch(row.mac or "")):
        return RESET_PAGE
    return "%s#type=%s&address=%s" % (
        RESET_PAGE, quote(row.hardware_type, safe=""), quote(row.mac, safe=""))


def _label_button_html(row, csrf):
    """The Label row's button: a form that posts to the label entry point and
    opens the label page in a new tab (the entry point redirects to it)."""
    return (
        '<form method="post" action="%s" target="_blank" class="fleet-option__form">%s'
        '<button class="fleet-option__button" aria-label="%s">%s</button>'
        '</form>' % (
            _esc(ACTION_PREFIX + row.frame_id + LABEL_SUFFIX), csrf,
            _esc(i18n.t(_LABEL_ARIA) % display_name(row)), _t(_LABEL_BUTTON)))


def rows_html(row, csrf, contacted=True):
    """The rows of the Tools section for one frame, from the harmless to the severe: print
    the label, reset the settings, unpair (the data is kept), delete the history (gone for
    good, and left out while the frame never `contacted` the server, as it has none),
    factory reset (everything)."""
    name = display_name(row)
    rows = [
        _row_html(_LABEL_KEY, _LABEL_DESC, _label_button_html(row, csrf)),
        _row_html(_RESET_KEY, _RESET_DESC, _button(
            _slug("dlg-reset-settings", row.frame_id), _RESET_BUTTON,
            "%s: %s" % (i18n.t(_RESET_KEY), name))),
        _row_html(_UNPAIR_KEY, _UNPAIR_DESC, _button(
            _slug("dlg-unpair", row.frame_id), _UNPAIR_BUTTON,
            "%s: %s" % (i18n.t(_UNPAIR_KEY), name), danger=True)),
        _row_html(_DELETE_KEY, _DELETE_DESC, _button(
            _slug("dlg-delete-history", row.frame_id), _DELETE_BUTTON,
            "%s: %s" % (i18n.t(_DELETE_KEY), name), danger=True)) if contacted else "",
        _row_html(_FACTORY_KEY, _FACTORY_DESC, _button(
            _slug("dlg-factory-reset", row.frame_id), _FACTORY_BUTTON,
            "%s: %s" % (i18n.t(_FACTORY_KEY), name), danger=True)),
    ]
    return "".join(rows)


def pending_rows_html(row):
    """The rows of the Tools section of a frame waiting to be paired: its label,
    when the frame has one (a link to the label page, which opens in a new tab),
    and the USB factory reset. The frame has no settings or history to reset."""
    from companion.pages import prepare_page
    name = display_name(row)
    rows = ""
    if row.label_id:
        link = (
            '<a class="fleet-option__button" href="%s%s" target="_blank" rel="noopener" '
            'aria-label="%s">%s</a>' % (
                prepare_page.LABEL_ROUTE_PREFIX, _esc(row.label_id),
                _esc(i18n.t(_LABEL_ARIA) % name), _t(_LABEL_BUTTON)))
        rows += _row_html(_LABEL_KEY, _LABEL_DESC, link)
    return rows + _row_html(_FACTORY_KEY, _FACTORY_DESC, _button(
        _slug("dlg-factory-reset", row.frame_id), _FACTORY_BUTTON,
        "%s: %s" % (i18n.t(_FACTORY_KEY), name), danger=True))


def _factory_dialog(row):
    return ui_modal.dialog_html(
        _slug("dlg-factory-reset", row.frame_id), i18n.t(_FACTORY_TITLE) % display_name(row),
        RESET_PAGE, "", _effects_html((_FACTORY_WARN_ERASED, False), (_FACTORY_WARN_BLANK, False)),
        i18n.t(_FACTORY_CONFIRM), i18n.t(_CANCEL), _dismiss_href(row),
        secondary_dismiss=True, destructive=True, confirm_only=True,
        submit_href=factory_reset_href(row))


def _action_dialog(row, slug_prefix, suffix, title, effects, confirm, destructive, csrf):
    return ui_modal.dialog_html(
        _slug(slug_prefix, row.frame_id), i18n.t(title) % display_name(row),
        ACTION_PREFIX + row.frame_id + suffix, csrf, _effects_html(*effects),
        i18n.t(confirm), i18n.t(_CANCEL), _dismiss_href(row),
        secondary_dismiss=True, destructive=destructive, confirm_only=destructive)


def dialogs_html(row, csrf, contacted=True):
    """The confirmation dialogs of one frame. `csrf` is the page's
    anti-forgery field; a frame that never `contacted` the server has no Delete
    history row, so no dialog for it either."""
    reset = _action_dialog(
        row, "dlg-reset-settings", RESET_SETTINGS_SUFFIX, _RESET_TITLE,
        ((_RESET_WARN, False), (_RESET_KEPT, True)), _RESET_CONFIRM, False, csrf)
    delete = _action_dialog(
        row, "dlg-delete-history", DELETE_HISTORY_SUFFIX, _DELETE_TITLE,
        ((_DELETE_WARN, False), (_DELETE_KEPT, True)), _DELETE_CONFIRM, True, csrf
    ) if contacted else ""
    factory = _factory_dialog(row)
    unpair = _action_dialog(
        row, "dlg-unpair", RETIRE_SUFFIX, _UNPAIR_TITLE,
        ((_UNPAIR_STOPS, False), (_UNPAIR_KEPT, True)), _UNPAIR_CONFIRM, True, csrf)
    return reset + delete + factory + unpair


def pending_dialogs_html(row):
    """The confirmation dialog of a pending frame's Tools section."""
    return _factory_dialog(row)
