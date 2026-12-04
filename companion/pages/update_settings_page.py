# SPDX-License-Identifier: AGPL-3.0-only
"""The owner's Update page: the version a frame runs, how its last
installation ended, the Install automatically switch and the card for an
update that waits for the owner or installs at the next wake.

Pure markup over `firmware_frames.frame_update_for` facts: plain values with
no device address, token or administrator detail. Every action is a plain
form, so the page works with scripts blocked. There is no way to postpone an
update: with automatic updates off, the promoted release stays offered here
until the owner installs it or switches automatic updates on.
"""
from companion import i18n, layout
from companion.ui import components as ui_components, groups as ui_groups
from companion.ui.base import escape_html, icon_html

UPDATE_SETTINGS_ROUTE = "/update-settings"
MODE_ROUTE = "/update-settings/mode"
ACCEPT_ROUTE = "/update-settings/accept"
ACCOUNT_ROUTE = "/account"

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

TITLE_TEXT = i18n.msg("update_settings.title", "Update")
PURPOSE_TEXT = i18n.msg(
    "update_settings.purpose", "The software your frame runs and how it gets updates.")
_BACK_TEXT = i18n.msg("frame_data.back_to_account", "Back to Account")

_GROUP_SOFTWARE = i18n.msg("update_settings.group_software", "Software")
_ROW_INSTALLED = i18n.msg("update_settings.row_installed", "Installed version")
_NOT_REPORTED = i18n.msg("update_settings.not_reported", "Not reported yet")
_ROW_LAST = i18n.msg("update_settings.row_last", "Last installation")
_RESULT_NONE = i18n.msg("update_settings.result_none", "None")
_RESULT_INSTALLED = i18n.msg("update_settings.result_installed", "Succeeded")
_RESULT_FAILED = i18n.msg("update_settings.result_failed", "Failed")
_RESULT_ROLLBACK = i18n.msg("update_settings.result_rollback", "Rolled back")
# "%s" are a version (its own monospace element) and a local date and time.
_DETAIL_INSTALLED = i18n.msg("update_settings.detail_installed", "Updated to %s on %s")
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
    "On: your frame installs the promoted release at its next allowed wake, outside "
    "quiet hours and with enough battery.")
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
    "%s will install at the next wake, outside quiet hours and with enough battery.")
_PENDING_HELD_SENTENCE = i18n.msg(
    "update_settings.pending_held_sentence",
    "%s will install when quiet hours end, with enough battery.")
_IMPORTANT_NOTE = i18n.msg(
    "update_settings.important_note",
    "It installs without your approval, but never on low battery or during quiet hours.")
_INSTALL = i18n.msg("update_settings.install", "Install")
_INSTALL_ARIA = i18n.msg("update_settings.install_aria", "Install %s")

FLASH_MODE_AUTO_TEXT = i18n.msg(
    "update_settings.flash_mode_auto", "Automatic updates are on.")
FLASH_MODE_ASK_TEXT = i18n.msg(
    "update_settings.flash_mode_ask",
    "Automatic updates are off. Updates wait for you on the Update page.")
FLASH_MODE_FAILED_TEXT = i18n.msg(
    "update_settings.flash_mode_failed", "Couldn't change that setting — nothing was changed.")
FLASH_ACCEPTED_TEXT = i18n.msg(
    "update_settings.flash_accepted",
    "Update accepted. It installs at the next allowed wake.")
FLASH_UNAVAILABLE_TEXT = i18n.msg(
    "update_settings.flash_unavailable", "That update is no longer available.")

_MODE_LABEL_ID = "update-mode-label"
_RESULT_PILLS = {
    "installed": (_RESULT_INSTALLED, "ok", "dot--ok"),
    "failed": (_RESULT_FAILED, "warn", "dot--warn"),
    "rollback": (_RESULT_ROLLBACK, "warn", "dot--warn"),
}
_RESULT_DETAILS = {
    "installed": _DETAIL_INSTALLED, "failed": _DETAIL_FAILED, "rollback": _DETAIL_ROLLBACK}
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
    running = facts.get("running_version")
    value = _mono(running) if running else escape_html(i18n.t(_NOT_REPORTED))
    return ui_groups.row(i18n.t(_ROW_INSTALLED), value_html=value)


def _last_row(facts):
    result = facts.get("last_result")
    if not result:
        return ui_groups.row(i18n.t(_ROW_LAST), value_html=escape_html(i18n.t(_RESULT_NONE)))
    word, tone, dot = _RESULT_PILLS[result["kind"]]
    detail_html = _fill(
        _RESULT_DETAILS[result["kind"]], _mono(result["version"]),
        layout.absolute_time_html(result.get("at")))
    return ui_groups.row(
        i18n.t(_ROW_LAST), detail_html=detail_html,
        value_html=ui_components.pill_html(i18n.t(word), tone, dot_class=dot))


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


def software_group_html(facts):
    """The Software group: the installed version and the last installation."""
    return ui_groups.group(
        _installed_row(facts) + _last_row(facts), i18n.t(_GROUP_SOFTWARE), "update-software")


def mode_group_html(facts, action, view=""):
    """The Updates group: the Install automatically switch, a form that posts
    the opposite mode to `action`. An unrecognised stored mode reads as off.
    `view` names the page the person returns to (the administrator's Versions
    view), "" for this page."""
    on = facts.get("mode") == MODE_AUTO
    hidden = {MODE_FIELD: MODE_ASK if on else MODE_AUTO}
    if view:
        hidden[VIEW_FIELD] = view
    switch = ui_components.switch_button_html(
        on, ' aria-labelledby="%s"' % _MODE_LABEL_ID)
    form = (
        '<form method="post" action="%s" class="quick-action__form">%s%s</form>' % (
            escape_html(action), _csrf_and_hidden(**hidden), switch))
    row = ui_groups.row(
        label_html='<span id="%s">%s</span>' % (
            _MODE_LABEL_ID, escape_html(i18n.t(_MODE_LABEL))),
        detail=i18n.t(_MODE_ON if on else _MODE_OFF), trailing_html=form)
    return ui_groups.group(row, i18n.t(_GROUP_UPDATES), "update-updates")


def _card(tone, icon_id, title, lines_html, action_html=""):
    details = "".join('<p class="update-cta__detail">%s</p>' % line for line in lines_html)
    action = '<div class="update-actions">%s</div>' % action_html if action_html else ""
    return (
        '<section class="update-cta update-cta--%s" aria-labelledby="update-cta-title">'
        '<div class="update-cta__row"><div class="update-cta__text">'
        '<h2 class="update-cta__title" id="update-cta-title">%s<span>%s</span></h2>%s</div>%s'
        "</div></section>") % (tone, icon_html(icon_id, 22), escape_html(i18n.t(title)),
                               details, action)


def _summary_line(facts):
    summary = facts.get("summary")
    return ['<span class="update-cta__note">%s</span>' % escape_html(summary)] if summary else []


def _install_form(version, action, view):
    hidden = {VERSION_FIELD: version}
    if view:
        hidden[VIEW_FIELD] = view
    button = ui_components.button_html(
        i18n.t(_INSTALL), "primary", button_type="submit",
        attrs=' aria-label="%s"' % escape_html(i18n.t(_INSTALL_ARIA) % version))
    return '<form method="post" action="%s">%s%s</form>' % (
        escape_html(action), _csrf_and_hidden(**hidden), button)


def card_html(facts, accept_action, view=""):
    """The one card of an update that concerns the owner, "" for none: the
    promoted release offered with Install (automatic updates off), an update
    that installs at the next wake (automatic updates on, or accepted), or an
    important update that installs without asking. It never offers a way to
    postpone."""
    state = facts.get("owner_state")
    version = facts.get("target_version")
    if not version or state not in ("available", "pending", "critical"):
        return ""
    if state == "available":
        return _card(
            "neutral", "icon-upload", _CARD_AVAILABLE,
            [_mono(version)] + _summary_line(facts) + [escape_html(i18n.t(_AVAILABLE_NOTE))],
            _install_form(version, accept_action, view))
    if state == "critical":
        return _card(
            "error", "icon-warning", _CARD_IMPORTANT,
            [_mono(version)] + _summary_line(facts) + [escape_html(i18n.t(_IMPORTANT_NOTE))])
    template = _PENDING_HELD_SENTENCE if facts.get("held") else _PENDING_SENTENCE
    return _card(
        "neutral", "icon-info", _CARD_PENDING,
        [_fill(template, _mono(version))] + _summary_line(facts))


def _back_link_html():
    return (
        '<p class="credits-back credits-back--top"><a class="text-link" href="%s">%s%s</a></p>' % (
            escape_html(ACCOUNT_ROUTE), icon_html("icon-chevron-left", 20),
            escape_html(i18n.t(_BACK_TEXT))))


def render(facts, device_id):
    """The page body for one frame's `facts` (`firmware_frames.frame_update_for`)."""
    title = i18n.t(TITLE_TEXT)
    title_html = _back_link_html() + '<h1 class="page-title">%s</h1>' % escape_html(title)
    return (
        layout.page_header(title, purpose=i18n.t(PURPOSE_TEXT), title_html=title_html)
        + trouble_html(facts)
        + card_html(facts, frame_path(device_id, ACCEPT_ROUTE))
        + software_group_html(facts)
        + mode_group_html(facts, frame_path(device_id, MODE_ROUTE)))
