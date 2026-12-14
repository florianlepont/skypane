# SPDX-License-Identifier: AGPL-3.0-only
"""The rows of the Diagnostics block on a frame's page in the Fleet console.

The block is for administrators only: `items_html` returns nothing for a plain
user, and the Fleet frame page is itself an administrator route. It shows what
the frame reported about its own health (`companion.diag_view`): the cause of
its last crash, the lowest free memory, the last Wi-Fi disconnect, the recent
failed wakes and the panel fault counters, or says that the frame does not
send diagnostics, that every report was refused, or that the history could not
be read. Every value is a number, a closed-vocabulary token or a code name,
and still passes through `escape_html`; all wording is in the French
catalogue `companion/i18n_fr/diag_admin.py`.
"""
from companion import diag_view, i18n, prefs, user_view
from companion.ui import console_only, groups as ui_groups
from companion.ui import time as ui_time
from companion.ui.base import escape_html
from server import diag_codes

_SEP = " \u00b7 "

# The closest existing icon of each row, shown before its label in the Console.
_ICON_LAST_REPORT = "icon-nav-history"
_ICON_RESTART = "icon-refresh"
_ICON_MEMORY = "icon-server"
_ICON_WIFI = "icon-radio"
_ICON_WAKES = "icon-warning"
_ICON_SCREEN = "icon-device"
_ICON_DIAGNOSTICS = "icon-info"

_ROW_DIAGNOSTICS = i18n.msg("diag_admin.row_diagnostics", "Diagnostics")
_NOT_REPORTED = i18n.msg(
    "diag_admin.not_reported", "Not reported by this firmware")
_NOT_REPORTED_HINT = i18n.msg(
    "diag_admin.not_reported_hint", "This frame does not send diagnostics yet.")
_REFUSED_ONE = i18n.msg("diag_admin.refused_one", "1 report refused")
_REFUSED_MANY = i18n.msg("diag_admin.refused_many", "%d reports refused")
_REFUSED_LAST = i18n.msg("diag_admin.refused_last", "Last refused %s")
_UNAVAILABLE = i18n.msg("diag_admin.unavailable", "Not available right now")

_ROW_LAST_REPORT = i18n.msg("diag_admin.last_report", "Last report")
_ROW_RESTART = i18n.msg("diag_admin.last_restart", "Last restart")
_RESTART_NORMAL = i18n.msg("diag_admin.restart_normal", "Normal start")
_RESTART_UNEXPECTED = i18n.msg(
    "diag_admin.restart_unexpected", "Unexpected restart")
_RESTART_CRASH = i18n.msg("diag_admin.restart_crash", "Crash at step %s")
_RESTARTS_ONE = i18n.msg("diag_admin.restarts_one", "%d restart")
_RESTARTS_MANY = i18n.msg("diag_admin.restarts_many", "%d restarts")
_ROW_MEMORY = i18n.msg("diag_admin.memory", "Lowest free memory")
_MEMORY_INTERNAL = i18n.msg("diag_admin.memory_internal", "Internal %s")
_MEMORY_EXTERNAL = i18n.msg("diag_admin.memory_external", "External %s")
_ROW_WIFI = i18n.msg("diag_admin.wifi", "Wi-Fi connection")
_WIFI_NONE = i18n.msg("diag_admin.wifi_none", "No disconnect recorded")
_WIFI_CHANNEL = i18n.msg("diag_admin.wifi_channel", "Channel %d")
_ROW_WAKES = i18n.msg("diag_admin.wakes", "Recent failed wakes")
_WAKES_NONE = i18n.msg("diag_admin.wakes_none", "None")
_WAKE_ITEM = i18n.msg("diag_admin.wake_item", "%s, backoff %d")
_ROW_SCREEN = i18n.msg("diag_admin.screen", "Screen")
_SCREEN_OK = i18n.msg("diag_admin.screen_ok", "No faults")
_SCREEN_FAULTS = i18n.msg("diag_admin.screen_faults", "Busy %d \u00b7 Driver %d")
_UNKNOWN = i18n.msg("diag_admin.unknown", "Not reported")
_CODE_ONLY = i18n.msg("diag_admin.code_only", "code %d")
_NAME_CODE = i18n.msg("diag_admin.name_code", "%s (code %d)")


def _code_text(name, code):
    """A code with its name once: "name (code N)", or "code N" for a code the
    tables do not list (its name is then its own number)."""
    if name and name != str(code):
        return i18n.t(_NAME_CODE) % (name, code)
    return i18n.t(_CODE_ONLY) % code


def _row(label, icon_id, value="", detail="", extra_class=""):
    return ui_groups.row(
        i18n.t(label), value_html=escape_html(value), detail=detail,
        lead_html=console_only.row_icon_html(icon_id), extra_class=extra_class)


def _restart_row(diag):
    if diag.crash_stage is not None:
        value = i18n.t(_RESTART_CRASH) % diag.crash_stage
    elif diag_codes.is_unexpected_reset(diag.reset_reason):
        value = i18n.t(_RESTART_UNEXPECTED)
    else:
        value = i18n.t(_RESTART_NORMAL)
    parts = []
    if diag.reset_reason is not None:
        parts.append(_code_text(diag.reset_reason_name, diag.reset_reason))
    if diag.reset_count is not None:
        parts.append(i18n.t(
            _RESTARTS_ONE if diag.reset_count == 1 else _RESTARTS_MANY
        ) % diag.reset_count)
    return _row(_ROW_RESTART, _ICON_RESTART, value, _SEP.join(parts))


def _memory_row(diag, lang):
    parts = []
    if diag.heap_min is not None:
        parts.append(i18n.t(_MEMORY_INTERNAL) % diag_view.format_bytes(
            diag.heap_min, lang))
    if diag.psram_min is not None:
        parts.append(i18n.t(_MEMORY_EXTERNAL) % diag_view.format_bytes(
            diag.psram_min, lang))
    return _row(_ROW_MEMORY, _ICON_MEMORY, _SEP.join(parts) or i18n.t(_UNKNOWN))


def _wifi_row(diag):
    if diag.wifi_reason is None:
        value = i18n.t(_WIFI_NONE)
    else:
        value = _code_text(diag.wifi_reason_name, diag.wifi_reason)
    detail = ""
    if diag.wifi_channel is not None:
        detail = i18n.t(_WIFI_CHANNEL) % diag.wifi_channel
    return _row(_ROW_WIFI, _ICON_WIFI, value, detail)


def _wakes_row(diag):
    if not diag.failed_wakes:
        return _row(_ROW_WAKES, _ICON_WAKES, i18n.t(_WAKES_NONE))
    detail = _SEP.join(
        i18n.t(_WAKE_ITEM) % (wake.step, wake.backoff)
        for wake in diag.failed_wakes)
    return _row(_ROW_WAKES, _ICON_WAKES, str(len(diag.failed_wakes)), detail)


def _screen_row(diag):
    if diag.panel_busy is None and diag.panel_driver is None:
        value = i18n.t(_UNKNOWN)
    elif not (diag.panel_busy or diag.panel_driver):
        value = i18n.t(_SCREEN_OK)
    else:
        value = i18n.t(_SCREEN_FAULTS) % (
            diag.panel_busy or 0, diag.panel_driver or 0)
    return _row(_ROW_SCREEN, _ICON_SCREEN, value)


def _reported_rows(diag, now):
    lang = prefs.current_lang()
    stamp = ui_time.relative_time_html(
        diag.last_report_ts, now, with_title=True)
    return (
        ui_groups.row(
            i18n.t(_ROW_LAST_REPORT), value_html=stamp,
            lead_html=console_only.row_icon_html(_ICON_LAST_REPORT))
        + _restart_row(diag) + _memory_row(diag, lang) + _wifi_row(diag)
        + _wakes_row(diag) + _screen_row(diag))


def _refused_row(diag, now):
    message = _REFUSED_ONE if diag.refused_count == 1 else _REFUSED_MANY
    count = i18n.t(message)
    if diag.refused_count != 1:
        count = count % diag.refused_count
    when = ui_time.relative_time_html(diag.refused_last_ts, now)
    return ui_groups.row(
        i18n.t(_ROW_DIAGNOSTICS), value_html=escape_html(count),
        lead_html=console_only.row_icon_html(_ICON_DIAGNOSTICS),
        detail_html=escape_html(i18n.t(_REFUSED_LAST)).replace("%s", when, 1))


def items_html(diag, now):
    """The `<li>` rows of the Diagnostics block for `diag` (an
    `AdminDiag`) as of `now`; an empty string for a plain user, who never
    sees a raw diagnostic value."""
    if not user_view.platform_visible():
        return ""
    if diag.state == diag_view.REPORTED:
        return _reported_rows(diag, now)
    if diag.state == diag_view.REFUSED:
        return _refused_row(diag, now)
    if diag.state == diag_view.UNAVAILABLE:
        return _row(_ROW_DIAGNOSTICS, _ICON_DIAGNOSTICS, i18n.t(_UNAVAILABLE))
    # Marked so a phone can leave out a block that has nothing to report.
    return _row(
        _ROW_DIAGNOSTICS, _ICON_DIAGNOSTICS, i18n.t(_NOT_REPORTED),
        i18n.t(_NOT_REPORTED_HINT), extra_class="diag-row--none")


def frame_items_html(state_dir, now):
    """The rows for the frame whose state directory is `state_dir`: read its
    diagnostics (nothing is read for a plain user) and build the rows."""
    if not user_view.platform_visible():
        return ""
    return items_html(diag_view.read_admin_diag(state_dir, now), now)
