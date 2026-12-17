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

Above those rows the block counts what the frame did over a period the
administrator picks on the heading line (`frame_health.summarize`): check-ins
received against expected, crashes, failed wakes, Wi-Fi failures, update
results and redraws. The period comes from the query through
`frame_health.parse_period`, so only one of `frame_health.PERIODS` is ever
written back into the page.
"""
from datetime import datetime

from companion import diag_view, frame_health, i18n, prefs, user_view
from companion.ui import console_only, groups as ui_groups
from companion.ui import time as ui_time
from companion.ui.base import escape_html, icon_html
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
_ICON_UPDATES = "icon-nav-update"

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

# The period choice on the heading line and the counts under it.
SECTION_ANCHOR = "fleet-section-diagnostics"
PERIOD_QUERY = "period"
_PERIOD_LABEL = i18n.msg("diag_admin.period_label", "Period")
_PERIOD_CHOICES = {
    "24h": i18n.msg("diag_admin.period_24h", "Last 24 hours"),
    "7d": i18n.msg("diag_admin.period_7d", "Last 7 days"),
    "all": i18n.msg("diag_admin.period_all", "Since delivery"),
}
_PERIOD_SUBMIT = i18n.msg("diag_admin.period_submit", "Apply")
_SINCE_DAY = i18n.msg("diag_admin.since_day", "Since %s")
_SINCE_CAPPED = i18n.msg(
    "diag_admin.since_capped", "Since delivery \u00b7 last 90 days")
_ROW_CHECKINS = i18n.msg("diag_admin.count_checkins", "Check-ins received")
_ROW_CRASHES = i18n.msg("diag_admin.count_crashes", "Crashes")
_ROW_FAILED_WAKES = i18n.msg("diag_admin.count_failed_wakes", "Failed wakes")
_ROW_WIFI_FAILURES = i18n.msg("diag_admin.count_wifi_failures", "Wi-Fi failures")
_ROW_UPDATES = i18n.msg("diag_admin.count_updates", "Updates")
_ROW_REDRAWS = i18n.msg("diag_admin.count_redraws", "Redraws")
_CHECKINS_VALUE = i18n.msg("diag_admin.checkins_value", "%s of %s")
_PERCENT = i18n.msg("diag_admin.percent", "%d%%")
_QUIET_EXCLUDED = i18n.msg("diag_admin.quiet_excluded", "outside quiet hours")
_LAST_CRASH = i18n.msg("diag_admin.last_crash", "last: step %s")
_UPDATES_OK_ONE = i18n.msg("diag_admin.updates_ok_one", "%s succeeded")
_UPDATES_OK_MANY = i18n.msg("diag_admin.updates_ok_many", "%s succeeded")
_UPDATES_FAILED_ONE = i18n.msg("diag_admin.updates_failed_one", "%s failed")
_UPDATES_FAILED_MANY = i18n.msg("diag_admin.updates_failed_many", "%s failed")
_UPDATES_NONE = i18n.msg("diag_admin.updates_none", "None")
_LAST_FAILED_VERSION = i18n.msg(
    "diag_admin.last_failed_version", "last failed: %s")
_NO_CONTACT = i18n.msg("diag_admin.no_contact", "No contact yet")

# Status of a count row, carried by its icon and its value (the number is
# always shown, so colour is never the only signal).
_WARN = "diag-count--warn"
_ERROR = "diag-count--error"
_MUTED = "diag-count--none"
# Check-ins received below this share of the expected ones are shown amber.
CHECKINS_WARN_RATIO = 0.8
# French groups thousands with a narrow no-break space.
_FR_THOUSANDS = "\u202f"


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


def items_html(diag, now, alone=True):
    """The `<li>` rows of the Diagnostics block for `diag` (an
    `AdminDiag`) as of `now`; an empty string for a plain user, who never
    sees a raw diagnostic value. `alone` is False when count rows come
    before these, so a "Not reported" row no longer leaves the block out."""
    if not user_view.platform_visible():
        return ""
    if diag.state == diag_view.REPORTED:
        return _reported_rows(diag, now)
    if diag.state == diag_view.REFUSED:
        return _refused_row(diag, now)
    if diag.state == diag_view.UNAVAILABLE:
        return _row(_ROW_DIAGNOSTICS, _ICON_DIAGNOSTICS, i18n.t(_UNAVAILABLE))
    # Marked so the page leaves out a block that has nothing to report.
    return _row(
        _ROW_DIAGNOSTICS, _ICON_DIAGNOSTICS, i18n.t(_NOT_REPORTED),
        i18n.t(_NOT_REPORTED_HINT), extra_class="diag-row--none" if alone else "")


def _count_text(number, lang):
    """`number` with the language's thousands separator."""
    grouped = "{:,}".format(number)
    return grouped.replace(",", _FR_THOUSANDS) if lang == "fr" else grouped


def _count_row(label, icon_id, value, detail="", status=""):
    return _row(label, icon_id, value, detail, extra_class=" ".join(
        name for name in ("diag-count", status) if name))


def _plain_count_row(label, icon_id, count, lang, status=_WARN, detail=""):
    """A count that the frame may not have reported: "Not reported" when
    None, else the number, coloured by `status` when not zero."""
    if count is None:
        return _count_row(label, icon_id, i18n.t(_UNKNOWN), status=_MUTED)
    return _count_row(
        label, icon_id, _count_text(count, lang), detail if count else "",
        status if count else "")


def _checkins_row(summary, lang):
    received, expected = summary.checkins_received or 0, summary.checkins_expected or 0
    value = i18n.t(_CHECKINS_VALUE) % (
        _count_text(received, lang), _count_text(expected, lang))
    parts = []
    if expected:
        parts.append(i18n.t(_PERCENT) % round(100 * received / expected))
    if summary.quiet_excluded:
        parts.append(i18n.t(_QUIET_EXCLUDED))
    low = expected and received < CHECKINS_WARN_RATIO * expected
    return _count_row(
        _ROW_CHECKINS, _ICON_LAST_REPORT, value, _SEP.join(parts), _WARN if low else "")


def _updates_row(summary, lang):
    succeeded, failed = summary.updates_ok or 0, summary.updates_failed or 0
    parts = []
    if succeeded:
        parts.append(i18n.t(
            _UPDATES_OK_ONE if succeeded == 1 else _UPDATES_OK_MANY
        ) % _count_text(succeeded, lang))
    if failed:
        parts.append(i18n.t(
            _UPDATES_FAILED_ONE if failed == 1 else _UPDATES_FAILED_MANY
        ) % _count_text(failed, lang))
    detail = ""
    if failed and summary.last_failed_version:
        detail = i18n.t(_LAST_FAILED_VERSION) % summary.last_failed_version
    return _count_row(
        _ROW_UPDATES, _ICON_UPDATES, _SEP.join(parts) or i18n.t(_UPDATES_NONE),
        detail, _ERROR if failed else "")


def counts_items_html(summary):
    """The `<li>` count rows of `summary` (a `frame_health.PeriodSummary`):
    one "No contact yet" row before the first check-in, one neutral row
    when the history cannot be read, else the six counts in their fixed
    order. Battery is not counted here: it has its own page."""
    if summary.state == frame_health.NO_CONTACT:
        return _count_row(_ROW_CHECKINS, _ICON_LAST_REPORT, i18n.t(_NO_CONTACT), status=_MUTED)
    if summary.state != frame_health.OK:
        return _count_row(_ROW_CHECKINS, _ICON_LAST_REPORT, i18n.t(_UNAVAILABLE), status=_MUTED)
    lang = prefs.current_lang()
    crash_detail = ""
    if summary.last_crash_stage:
        crash_detail = i18n.t(_LAST_CRASH) % summary.last_crash_stage
    return (
        _checkins_row(summary, lang)
        + _plain_count_row(
            _ROW_CRASHES, _ICON_WAKES, summary.crashes, lang, _ERROR, crash_detail)
        + _plain_count_row(_ROW_FAILED_WAKES, _ICON_WAKES, summary.failed_wakes, lang)
        + _plain_count_row(
            _ROW_WIFI_FAILURES, _ICON_WIFI, summary.wifi_failures, lang,
            detail=summary.wifi_top_reason or "")
        + _updates_row(summary, lang)
        + _plain_count_row(_ROW_REDRAWS, _ICON_SCREEN, summary.redraws, lang, status=""))


def period_caption_html(summary, period):
    """The muted line under the period choice: the first day counted for
    Since delivery, or that retention cut it to 90 days; nothing for the
    other periods or before the first check-in."""
    if period != "all" or summary.state != frame_health.OK or summary.start is None:
        return ""
    if summary.capped:
        text = i18n.t(_SINCE_CAPPED)
    else:
        local = summary.start.astimezone(ui_time.display_zone())
        day = "%d %s" % (local.day, ui_time.month_abbr(local.month))
        text = i18n.t(_SINCE_DAY) % day
    return '<p class="diag-period__caption">%s</p>' % escape_html(text)


def period_select_html(period, action_path, hidden=()):
    """The period choice of the heading line: a GET form on `action_path`
    (the section anchor kept in its action, so the reloaded page opens on
    the section) holding the `hidden` `(name, value)` fields, a native
    select that submits on change (`data-autosubmit`) and an Apply button
    for a page without scripts. `period` is parsed again, so only a known
    period is ever selected."""
    chosen = frame_health.parse_period(period)
    options = "".join(
        '<option value="%s"%s>%s</option>' % (
            value, " selected" if value == chosen else "",
            escape_html(i18n.t(_PERIOD_CHOICES[value])))
        for value in frame_health.PERIODS)
    fields = "".join(
        '<input type="hidden" name="%s" value="%s">' % (escape_html(name), escape_html(value))
        for name, value in hidden)
    return (
        '<form class="diag-period" method="get" action="%s#%s">%s'
        '<span class="diag-period__pick"><select name="%s" aria-label="%s" data-autosubmit>%s</select>'
        '%s</span><noscript><button type="submit">%s</button></noscript></form>') % (
            escape_html(action_path), SECTION_ANCHOR, fields, PERIOD_QUERY,
            escape_html(i18n.t(_PERIOD_LABEL)), options,
            icon_html("icon-chevron-down", 14, "diag-period__chevron"),
            escape_html(i18n.t(_PERIOD_SUBMIT)))


def _summary_now(now):
    """`now` (an ISO time) as a datetime for the read model."""
    parsed = ui_time.parse_iso(now) if isinstance(now, str) else now
    return parsed if isinstance(parsed, datetime) else datetime.now().astimezone()


def frame_parts(state_dir, now, period=None):
    """`(caption_html, items_html)` of the frame whose state directory is
    `state_dir` over `period`: the counts, then the last-report rows. A
    frame that never checked in and reports nothing keeps the single
    "Not reported" row marked for the page to leave the section out.
    Nothing is read for a plain user."""
    if not user_view.platform_visible():
        return "", ""
    chosen = frame_health.parse_period(period)
    diag = diag_view.read_admin_diag(state_dir, now)
    summary = frame_health.summarize(state_dir, _summary_now(now), chosen)
    if summary.state == frame_health.NO_CONTACT and diag.state == diag_view.NOT_REPORTED:
        return "", items_html(diag, now)
    return period_caption_html(summary, chosen), (
        counts_items_html(summary) + items_html(diag, now, alone=False))


def frame_items_html(state_dir, now, period=None):
    """The rows for the frame whose state directory is `state_dir`, the
    counts over `period` first (nothing is read for a plain user)."""
    return frame_parts(state_dir, now, period)[1]
