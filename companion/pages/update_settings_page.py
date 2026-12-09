# SPDX-License-Identifier: AGPL-3.0-only
"""The Updates part of a frame's Frame settings page: the version a frame
runs with how its last installation ended (one row), the Install automatically switch and
the card for an update that waits for the owner or installs at the next wake,
which the owner can still cancel until it is installed.

Pure markup over `firmware_frames.frame_update_for` facts: plain values with
no device address, token or administrator detail. Every action is a plain
form, so the page works with scripts blocked. There is no way to postpone an
update: with automatic updates off, the promoted release stays offered on
Frame settings until the owner installs it or switches automatic updates on.
"""
from companion import i18n, layout
from companion.ui import components as ui_components, console_only, groups as ui_groups
from companion.ui.base import escape_html, icon_html

# The retired page address, which now redirects to Frame settings.
UPDATE_SETTINGS_ROUTE = "/update-settings"
MODE_ROUTE = "/update-settings/mode"
ACCEPT_ROUTE = "/update-settings/accept"
CANCEL_ROUTE = "/update-settings/cancel"

MODE_FIELD = "mode"
MODE_AUTO = "auto"
MODE_ASK = "ask"
VERSION_FIELD = "version"
# Set by the administrator's Versions view so the switch returns there.
VIEW_FIELD = "view"
VIEW_VERSIONS = "versions"

FLASH_MODE_AUTO = "update_mode_auto"
FLASH_MODE_ASK = "update_mode_ask"
FLASH_MODE_FAILED = "update_mode_failed"
FLASH_ACCEPTED = "update_accepted"
FLASH_UNAVAILABLE = "update_unavailable"
FLASH_CANCELLED = "update_cancelled"
FLASH_CANCEL_UNAVAILABLE = "update_cancel_unavailable"

_ROW_INSTALLED = i18n.msg("update_settings.row_installed", "Installed version")
_NOT_REPORTED = i18n.msg("update_settings.not_reported", "Not reported yet")
_RESULT_INSTALLED = i18n.msg("update_settings.result_installed", "Succeeded")
_RESULT_FAILED = i18n.msg("update_settings.result_failed", "Failed")
_RESULT_ROLLBACK = i18n.msg("update_settings.result_rollback", "Rolled back")
# "%s" are a version (its own monospace element) and a local date and time.
_DETAIL_INSTALLED = i18n.msg("update_settings.detail_last_install", "Last install on %s")
_DETAIL_FAILED = i18n.msg(
    "update_settings.detail_failed", "The update to %s did not complete on %s.")
_DETAIL_ROLLBACK = i18n.msg(
    "update_settings.detail_rollback", "The update to %s was rolled back on %s.")
_TOAST_FAILED = i18n.msg(
    "update_settings.toast_failed", "The last update did not complete")
_TOAST_ROLLBACK = i18n.msg(
    "update_settings.toast_rollback", "The last update was rolled back")
_STAYS_ON = i18n.msg(
    "update_settings.stays_on", "Your frame stays on %s and keeps working.")
_STAYS_PREVIOUS = i18n.msg(
    "update_settings.stays_previous",
    "Your frame keeps its previous version and keeps working.")

_GROUP_UPDATES = i18n.msg("update_settings.group_updates", "Updates")
_MODE_LABEL = i18n.msg("update_settings.mode_label", "Install automatically")
_MODE_ON = i18n.msg(
    "update_settings.mode_on",
    "Installs the recommended version at the next allowed wake.")
_MODE_OFF = i18n.msg(
    "update_settings.mode_off",
    "Off: the update stays offered on this page. You install it whenever you want.")

_CARD_AVAILABLE = i18n.msg("update_settings.card_available", "Update available")
_CARD_IMPORTANT = i18n.msg("update_settings.card_important", "Important update")
_CARD_PENDING = i18n.msg("update_settings.card_pending", "Update on its way")
_AVAILABLE_NOTE = i18n.msg(
    "update_settings.available_note",
    "Once you install it, your frame updates at its next wake, outside quiet hours "
    "and with enough battery.")
_PENDING_SENTENCE = i18n.msg(
    "update_settings.pending_sentence",
    "Your frame will install it at the next wake, outside quiet hours and with enough battery.")
_PENDING_HELD_SENTENCE = i18n.msg(
    "update_settings.pending_held_sentence",
    "Your frame will install it when quiet hours end, with enough battery.")
_IMPORTANT_NOTE = i18n.msg(
    "update_settings.important_note",
    "It installs without your approval at the next wake, outside quiet hours and "
    "with enough battery.")
_NOTES_TITLE = i18n.msg("update_settings.notes_title", "What's new")
_INSTALL = i18n.msg("update_settings.install", "Install")
_INSTALL_ARIA = i18n.msg("update_settings.install_aria", "Install %s")
_CANCEL = i18n.msg("update_settings.cancel", "Cancel")
_CANCEL_ARIA = i18n.msg("update_settings.cancel_aria", "Cancel the installation of %s")

FLASH_MODE_AUTO_TEXT = i18n.msg(
    "update_settings.flash_mode_auto", "Automatic updates are on.")
FLASH_MODE_ASK_TEXT = i18n.msg(
    "update_settings.flash_mode_ask",
    "Automatic updates are off. Updates wait for you in Frame settings.")
FLASH_MODE_FAILED_TEXT = i18n.msg(
    "update_settings.flash_mode_failed", "Couldn't change that setting — nothing was changed.")
FLASH_ACCEPTED_TEXT = i18n.msg(
    "update_settings.flash_accepted",
    "Update accepted. It installs at the next allowed wake.")
FLASH_UNAVAILABLE_TEXT = i18n.msg(
    "update_settings.flash_unavailable", "That update is no longer available.")
FLASH_CANCELLED_TEXT = i18n.msg(
    "update_settings.flash_cancelled",
    "Installation cancelled. The update stays offered here.")
FLASH_CANCEL_UNAVAILABLE_TEXT = i18n.msg(
    "update_settings.flash_cancel_unavailable",
    "Nothing to cancel — that update is no longer waiting to install.")

# On a group: its rows' detail sentences read as hints (caption size, muted ink).
HINTS_CLASS = "group-block--hints"
# On the installed-version row: its value holds the version and the badge.
INSTALLED_CLASS = "update-installed"
_MODE_LABEL_ID = "update-mode-label"
_RESULT_PILLS = {
    "installed": (_RESULT_INSTALLED, "ok", "dot--ok"),
    "failed": (_RESULT_FAILED, "warn", "dot--warn"),
    "rollback": (_RESULT_ROLLBACK, "warn", "dot--warn"),
}
_RESULT_DETAILS = {"failed": _DETAIL_FAILED, "rollback": _DETAIL_ROLLBACK}
_TROUBLE_TITLES = {"failed": _TOAST_FAILED, "rollback": _TOAST_ROLLBACK}


def frame_path(device_id, route):
    """`route` under the frame's own address, so a form or link acts on that
    frame whoever opens it."""
    return "/devices/%s%s" % (device_id, route)


def _mono(version):
    return '<span class="mono">%s</span>' % escape_html(version)


def _fill(template, *pieces_html):
    """`template` with each "%s" replaced by an already-safe piece; the text
    around the placeholders is escaped here."""
    parts = i18n.t(template).split("%s")
    html = escape_html(parts[0])
    for piece_html, literal in zip(pieces_html, parts[1:]):
        html += piece_html + escape_html(literal)
    return html


def _csrf_and_hidden(**fields):
    return "".join(
        '<input type="hidden" name="%s" value="%s">' % (escape_html(name), escape_html(value))
        for name, value in fields.items()) + layout.csrf_field()


def _installed_row(facts):
    """The installed version and how the last installation ended, as one row:
    the title, a muted line saying when the last installation happened (or, for
    one that did not complete, which version it was for), and on the right the
    version in monospace beside the outcome badge. A frame that never
    installed shows the version alone."""
    running = facts.get("running_version")
    value_html = _mono(running) if running else escape_html(i18n.t(_NOT_REPORTED))
    result = facts.get("last_result")
    if not result:
        return ui_groups.row(
            i18n.t(_ROW_INSTALLED), value_html=value_html, extra_class=INSTALLED_CLASS)
    word, tone, dot = _RESULT_PILLS[result["kind"]]
    at_html = layout.absolute_time_html(result.get("at"))
    if result["kind"] == "installed":
        detail_html = _fill(_DETAIL_INSTALLED, at_html)
    else:
        detail_html = _fill(_RESULT_DETAILS[result["kind"]], _mono(result["version"]), at_html)
    return ui_groups.row(
        i18n.t(_ROW_INSTALLED), detail_html=detail_html, extra_class=INSTALLED_CLASS,
        value_html=value_html + ui_components.pill_html(i18n.t(word), tone, dot_class=dot))


def trouble_html(facts):
    """The docked notice that the last installation did not complete, saying
    the frame stays on its version; "" when it succeeded or never ran."""
    result = facts.get("last_result")
    if not result or result["kind"] not in _TROUBLE_TITLES:
        return ""
    running = facts.get("running_version")
    detail = i18n.t(_STAYS_ON) % running if running else i18n.t(_STAYS_PREVIOUS)
    return ui_components.toast_html(
        i18n.t(_TROUBLE_TITLES[result["kind"]]), detail,
        tone=layout.TOAST_TONE_ERROR, docked=True)


def mode_row_html(facts, action, view="", console_brief=False):
    """The Install automatically switch as a row: a form that posts the
    opposite mode to `action`. An unrecognised stored mode reads as off.
    `view` names the page the person returns to (the administrator's Versions
    view), "" for Frame settings. `console_brief` adds the Console's one-sentence off
    description."""
    on = facts.get("mode") == MODE_AUTO
    hidden = {MODE_FIELD: MODE_ASK if on else MODE_AUTO}
    if view:
        hidden[VIEW_FIELD] = view
    switch = ui_components.switch_button_html(
        on, ' aria-labelledby="%s"' % _MODE_LABEL_ID)
    form = (
        '<form method="post" action="%s" class="quick-action__form">%s%s</form>' % (
            escape_html(action), _csrf_and_hidden(**hidden), switch))
    detail = escape_html(i18n.t(_MODE_ON if on else _MODE_OFF))
    if console_brief and not on:
        # The Console drops the second sentence of the off description.
        detail = '<span class="update-mode__full">%s</span>%s' % (detail, console_only.wrap_html(
            "span", "update-mode__brief", escape_html(i18n.t(console_only.BRIEF_UPDATES_OFF))))
    return ui_groups.row(
        label_html='<span id="%s">%s</span>' % (
            _MODE_LABEL_ID, escape_html(i18n.t(_MODE_LABEL))),
        detail_html=detail, trailing_html=form)


def mode_group_html(facts, action, view=""):
    """The Updates group of the administrator's Versions view: the Install
    automatically switch alone."""
    return ui_groups.group(
        mode_row_html(facts, action, view, console_brief=True), i18n.t(_GROUP_UPDATES), "update-updates",
        extra_class=HINTS_CLASS)


def updates_group_html(facts, mode_action):
    """The Updates group of Frame settings: the installed version with its last
    installation, and the Install automatically switch."""
    return ui_groups.group(
        _installed_row(facts) + mode_row_html(facts, mode_action),
        i18n.t(_GROUP_UPDATES), "update-updates", extra_class=HINTS_CLASS)


def _note_html(note):
    """One note as a list item; a blank line inside it starts a new paragraph."""
    paragraphs = [part.strip() for part in note.split("\n\n") if part.strip()]
    if len(paragraphs) < 2:
        return "<li>%s</li>" % escape_html(" ".join(note.split()))
    return "<li>%s</li>" % "".join(
        "<p>%s</p>" % escape_html(" ".join(part.split())) for part in paragraphs)


def _notes_html(facts):
    """The release's notes behind one closed "What's new" disclosure (a plain
    `<details>`, which opens with scripts blocked): no note text shows until it
    is opened, however few there are. The administrator's one-line summary is
    not shown here."""
    notes = facts.get("notes") or []
    if not notes:
        return ""
    return (
        '<details class="update-notes"><summary class="update-notes__summary">'
        "<span>%s</span>%s</summary><ul class=\"update-notes__list\">%s</ul></details>"
    ) % (escape_html(i18n.t(_NOTES_TITLE)),
         icon_html("icon-chevron-right", 16, "update-notes__chevron"),
         "".join(_note_html(note) for note in notes))


def _card(tone, icon_id, title, version, body_html, action_html=""):
    """The card: a tinted icon badge beside the title with the version as a
    pill under it, then `body_html` (notes, hint) and the action."""
    pill = ui_components.pill_html(
        version, "warn" if tone == "important" else "info", extra_class="mono")
    action = '<div class="update-actions">%s</div>' % action_html if action_html else ""
    return (
        '<section class="update-cta update-card update-card--%s" '
        'aria-labelledby="update-cta-title">'
        '<div class="update-card__head"><span class="update-card__badge" aria-hidden="true">%s</span>'
        '<div class="update-card__heading"><h2 class="update-card__title" id="update-cta-title">%s</h2>'
        '<p class="update-card__version">%s</p></div></div>%s%s</section>'
    ) % (tone, icon_html(icon_id, 22), escape_html(i18n.t(title)), pill, body_html, action)


def _hint_html(text_html):
    return '<p class="update-card__hint text-hint">%s</p>' % text_html


def _install_form(version, action):
    hidden = {VERSION_FIELD: version}
    button = ui_components.button_html(
        i18n.t(_INSTALL), "primary", button_type="submit",
        attrs=' aria-label="%s"' % escape_html(i18n.t(_INSTALL_ARIA) % version))
    return '<form method="post" action="%s">%s%s</form>' % (
        escape_html(action), _csrf_and_hidden(**hidden), button)


def _cancel_form(version, action):
    """Cancel an accepted update before it installs: a plain form that names
    the version the person saw, so a stale page changes nothing."""
    button = ui_components.button_html(
        i18n.t(_CANCEL), "secondary", button_type="submit",
        attrs=' aria-label="%s"' % escape_html(i18n.t(_CANCEL_ARIA) % version))
    return '<form method="post" action="%s">%s%s</form>' % (
        escape_html(action), _csrf_and_hidden(**{VERSION_FIELD: version}), button)


def is_cancellable(facts):
    """True while the owner's own acceptance, not the mode or an important
    update, is what makes the release install: automatic updates off, this
    release accepted and not installed yet."""
    return (
        facts.get("owner_state") == "pending" and facts.get("mode") != MODE_AUTO
        and not facts.get("critical") and bool(facts.get("target_version"))
        and facts.get("accepted_version") == facts.get("target_version"))


def card_html(facts, accept_action, cancel_action):
    """The one card of an update that concerns the owner, "" for none: the
    promoted release offered with Install (automatic updates off), an update
    that installs at the next wake (automatic updates on, or accepted; an
    accepted one carries Cancel), or an important update that installs without
    asking. It never offers a way to postpone."""
    state = facts.get("owner_state")
    version = facts.get("target_version")
    if not version or state not in ("available", "pending", "critical"):
        return ""
    body = _notes_html(facts)
    if state == "available":
        return _card(
            "neutral", "icon-upload", _CARD_AVAILABLE, version,
            body + _hint_html(escape_html(i18n.t(_AVAILABLE_NOTE))),
            _install_form(version, accept_action))
    if state == "critical":
        return _card(
            "important", "icon-warning", _CARD_IMPORTANT, version,
            body + _hint_html(escape_html(i18n.t(_IMPORTANT_NOTE))))
    template = _PENDING_HELD_SENTENCE if facts.get("held") else _PENDING_SENTENCE
    return _card(
        "neutral", "icon-info", _CARD_PENDING, version,
        body + _hint_html(escape_html(i18n.t(template))),
        _cancel_form(version, cancel_action) if is_cancellable(facts) else "")
