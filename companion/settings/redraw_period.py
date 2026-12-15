# SPDX-License-Identifier: AGPL-3.0-only
"""The Image refresh tile: one list of named choices, 15 minutes by default,
and the sentences that say what a choice costs.

The choices are the periods the server accepts
(`server.redraw_policy.REDRAW_INTERVAL_CHOICES_S`). There is no "off": the
default period is the absence of the saved value, so choosing it removes the
key.
"""
import collections
from datetime import datetime, timezone

from companion import i18n
import companion.ui.base as ui_base
from companion.ui import time as ui_time
from companion.ui import console_only
from companion.ui.base import escape_html, icon_html
from companion.settings.form import (
    DIRTY_SECTION_ATTR, SETTINGS_FORM_ID, _field_error_attrs, _field_error_html)
from server import redraw_policy

REDRAW_FIELD_NAME = "redraw_interval_s"
REDRAW_SELECT_ID = "redraw-period"
REDRAW_HINT_ID = "redraw-period-hint"
REDRAW_LABEL_ID = "redraw-period-label"
REDRAW_VALUE_ID = "redraw-period-value"
# Posted by the debug row's button: the person returns to the default period.
REDRAW_BACK_FIELD_NAME = "redraw_back_to_default"

REDRAW_LABEL = i18n.msg("display.redraw_period", "Image refresh")
REDRAW_CAPTION = i18n.msg(
    "display.redraw_period_caption",
    "Choose how long a picture is kept before it is redrawn. "
    "The frame still connects to the server as often as set above.")
REDRAW_SHORTER_LABEL = i18n.msg("display.redraw_period_shorter", "Shorter period")
REDRAW_LONGER_LABEL = i18n.msg("display.redraw_period_longer", "Longer period")
REDRAW_UNIT_MIN = i18n.msg("display.wake_interval_unit_min", "min")
REDRAW_UNIT_HOUR = i18n.msg("display.redraw_period_unit_h", "h")
_CHOICE_LABELS = {
    120: i18n.msg("display.redraw_period_2_min", "2 min"),
    300: i18n.msg("display.redraw_period_5_min", "5 min"),
    900: i18n.msg("display.redraw_period_15_min", "15 min"),
    1800: i18n.msg("display.redraw_period_30_min", "30 min"),
    3600: i18n.msg("display.redraw_period_1_h", "1 h"),
    7200: i18n.msg("display.redraw_period_2_h", "2 h"),
    10800: i18n.msg("display.redraw_period_3_h", "3 h"),
    21600: i18n.msg("display.redraw_period_6_h", "6 h"),
    43200: i18n.msg("display.redraw_period_12_h", "12 h"),
}
_MINUTES_PER_HOUR = 60

# The debug row under the Image refresh row: "#" is the minute count, which
# the script repaints as the stepper moves; "%s" is the deadline.
DEBUG_LABEL = i18n.msg("display.redraw_debug_label", "Debug mode")
DEBUG_TEXT = i18n.msg(
    "display.redraw_debug_text",
    "An image every # min drains the battery and wears the screen much faster. "
    "Back to 15 min automatically on %s.")
DEBUG_BACK_LABEL = i18n.msg("display.redraw_debug_back", "Back to 15 min")
DEBUG_ROW_ATTR = "data-debug-row"

# What a render knows beyond the saved period: the debug deadline stored with
# it, the clock reading (epoch seconds) and whether the viewer is an
# administrator, the only role offered the debug periods.
RedrawView = collections.namedtuple("RedrawView", "debug_until_s now_s admin")
NO_VIEW = RedrawView(None, None, False)


def choice_number_and_unit(period_s):
    """The number the stepper's field shows for one period and the (not yet
    translated) unit that follows the field: whole hours from one hour up."""
    minutes = period_s // _MINUTES_PER_HOUR
    if minutes >= _MINUTES_PER_HOUR:
        return str(minutes // _MINUTES_PER_HOUR), REDRAW_UNIT_HOUR
    return str(minutes), REDRAW_UNIT_MIN


# The cost, said honestly. The first names both delays; the second is for a
# frame whose wake interval is not known; the third for a period the server
# ignores because it is not longer than the wake interval.
REDRAW_COST_TEXT = i18n.msg(
    "display.redraw_period_cost",
    "A new plane appears at most %s later; a settings change at most %s later.")
REDRAW_COST_ONLY_PERIOD_TEXT = i18n.msg(
    "display.redraw_period_cost_only_period",
    "A new plane appears at most %s later.")
REDRAW_NO_EFFECT_TEXT = i18n.msg(
    "display.redraw_period_no_effect",
    "This period is not longer than how often the frame connects to the server, "
    "so nothing changes.")


def choice_label(period_s):
    """The visible name of one period, in the page's language."""
    return i18n.t(_CHOICE_LABELS[period_s])


def offered_periods(admin):
    """The periods the stepper walks for a viewer: the debug periods first,
    for an administrator only."""
    if admin:
        return redraw_policy.ALL_REDRAW_INTERVAL_CHOICES_S
    return redraw_policy.REDRAW_INTERVAL_CHOICES_S


def posted_choice(value, admin=False):
    """The period a posted string names, or raises `ValueError` for anything
    that is not a choice offered to the poster: a debug period from anyone
    but an administrator is refused like any unlisted value."""
    try:
        period_s = int(value)
    except (TypeError, ValueError):
        raise ValueError("not a redraw period") from None
    if str(period_s) != value or period_s not in offered_periods(admin):
        raise ValueError("not a redraw period")
    return period_s


def shown_period_s(current_period_s, submitted=None, view=NO_VIEW):
    """The period to mark selected: the person's own submission when it names
    a choice offered to them (a rejected save repopulates), else the saved
    period while it is in force, else the default. A viewer who is not offered
    the debug periods sees the default in their place."""
    if submitted is not None and REDRAW_FIELD_NAME in submitted:
        try:
            return posted_choice(str(submitted[REDRAW_FIELD_NAME]), view.admin)
        except ValueError:
            pass
    period_s = redraw_policy.effective_period_s(
        current_period_s, view.debug_until_s, view.now_s)
    if redraw_policy.is_debug_period(period_s) and not view.admin:
        return redraw_policy.DEFAULT_REDRAW_INTERVAL_S
    return period_s


def _choices(view=NO_VIEW):
    """Every choice as (posted value, visible label), in the order the stepper
    walks them."""
    return [
        (str(period_s), choice_label(period_s))
        for period_s in offered_periods(view.admin)]


def _options_html(selected, view=NO_VIEW):
    """The list that posts. Each option also names the number and the unit the
    stepper draws (the field shows the number, the unit follows it); a debug
    period is marked so the script can warn."""
    parts = []
    for value, label in _choices(view):
        number, unit = choice_number_and_unit(int(value))
        debug = ' data-debug="1"' if redraw_policy.is_debug_period(int(value)) else ""
        parts.append(
            '<option value="%s" data-number="%s" data-unit="%s"%s%s>%s</option>' % (
                escape_html(value), number, escape_html(i18n.t(unit)), debug,
                " selected" if value == selected else "", escape_html(label)))
    return "".join(parts)


def _step_button_html(delta, label, disabled):
    return (
        '<button type="button" class="fleet-step" data-choice-step="%d" '
        'aria-label="%s"%s>%s</button>' % (
            delta, escape_html(i18n.t(label)), " disabled" if disabled else "",
            "\u2212" if delta < 0 else "+"))


def _stepper_html(selected, error_attrs, view=NO_VIEW):
    """The script-only way to pick a choice: a "−" button, a read-only field
    that names the choice, a "+" button. The field is a spinbutton over the
    choices' positions (its text is the position's label); the list below it
    stays the control that posts. The server draws the resting state, so a
    page with script shows it at once; value-controls.js moves it."""
    values = [value for value, _label in _choices(view)]
    labels = dict(_choices(view))
    position = values.index(selected)
    number, unit = choice_number_and_unit(int(selected))
    return (
        '<span class="fleet-stepper fleet-stepper--choice %s" role="group" '
        'data-choice-control%s>%s'
        '<input type="text" id="%s" class="fleet-minutes fleet-choice" readonly '
        'role="spinbutton" data-choice-input value="%s" aria-valuemin="0" '
        'aria-valuemax="%d" aria-valuenow="%d" aria-valuetext="%s" '
        'aria-labelledby="%s"%s>'
        '<span class="fleet-unit" aria-hidden="true" data-choice-unit>%s</span>%s'
        '<span class="visually-hidden" role="status" aria-live="polite" '
        'data-choice-live></span></span>') % (
        ui_base.JS_GATE_CLASS,
        " data-debug" if redraw_policy.is_debug_period(int(selected)) else "",
        _step_button_html(-1, REDRAW_SHORTER_LABEL, position == 0),
        REDRAW_VALUE_ID, number, len(values) - 1, position,
        escape_html(labels[selected]), REDRAW_LABEL_ID, error_attrs,
        escape_html(i18n.t(unit)),
        _step_button_html(1, REDRAW_LONGER_LABEL, position == len(values) - 1))


def _deadline_text(deadline_s):
    """The deadline as "D Mon HH:MM" in the zone the pages show clocks in."""
    moment = datetime.fromtimestamp(deadline_s, timezone.utc)
    return ui_time.local_clock_text(
        moment, now_parsed=ui_time.FULL_TIMESTAMP_SENTINEL_NOW)


def debug_deadline_s(view, selected_s):
    """The instant the debug row names: the stored deadline while the selected
    period is the saved debug period in force, else the one a save made now
    would store."""
    if view.now_s is None:
        return None
    stored = redraw_policy.normalise_deadline_s(view.debug_until_s)
    if stored is not None and stored > view.now_s:
        return stored
    return redraw_policy.debug_deadline_s(view.now_s)


def debug_row_html(selected_s, view):
    """The "Debug mode" row under the Image refresh row, for an administrator
    only (otherwise ""). It is drawn for every administrator and is visible
    while the selected period is a debug one; the script shows and hides it as
    the stepper moves (the minute count is repainted), and its button posts
    the return to the default period without script."""
    deadline = debug_deadline_s(view, selected_s)
    if not view.admin or deadline is None:
        return ""
    template = i18n.t(DEBUG_TEXT)
    number, _unit = choice_number_and_unit(selected_s)
    shown = template.replace(ui_base.VALUE_CONTROL_TEXT_TOKEN, number) % _deadline_text(deadline)
    is_debug = redraw_policy.is_debug_period(selected_s)
    return (
        '<div class="fleet-tile fleet-tile--wide fleet-tile--control fleet-tile--debug" '
        'data-state="off" %s data-debug-for="%s" data-debug-text="%s"%s role="note">'
        '<span class="fleet-tile__text">'
        '<span class="fleet-tile__head"><span class="fleet-tile__icon">%s</span>'
        '<span class="fleet-tile__label">%s</span></span>'
        '<span class="fleet-tile__meta" data-debug-message>%s</span></span>'
        '<span class="fleet-tile__ui">'
        '<button type="submit" class="btn btn--secondary fleet-debug-back" name="%s" value="1" '
        'form="%s">%s</button></span></div>'
    ) % (
        DEBUG_ROW_ATTR, REDRAW_SELECT_ID,
        escape_html(template % _deadline_text(deadline)),
        "" if is_debug else " hidden",
        icon_html("icon-warning", 20), escape_html(i18n.t(DEBUG_LABEL)),
        escape_html(shown), REDRAW_BACK_FIELD_NAME, SETTINGS_FORM_ID,
        escape_html(i18n.t(DEBUG_BACK_LABEL)))


def image_refresh_tile_html(current_period_s, hint, errors=None, submitted=None, view=NO_VIEW):
    """The Image refresh tile, a sibling of the Wake interval tile: an icon, the
    heading that names the list, the sentence that says what the setting does,
    and on the other side the list and the sentence under it. `hint` is the
    already-written cost sentence (`""` for none)."""
    hint_id = REDRAW_HINT_ID if hint else None
    hint_html = (
        '<span class="fleet-tile__hint" id="%s">%s</span>' % (
            REDRAW_HINT_ID, escape_html(hint)) if hint else "")
    selected = str(shown_period_s(current_period_s, submitted, view))
    error_attrs = _field_error_attrs(
        errors, REDRAW_FIELD_NAME, REDRAW_SELECT_ID, hint_id=hint_id)
    return (
        '<div class="fleet-tile fleet-tile--wide fleet-tile--control" data-state="off" %s="%s">'
        '<span class="fleet-tile__text">'
        '<span class="fleet-tile__head"><span class="fleet-tile__icon">%s</span>'
        '<label class="fleet-tile__label" id="%s" for="%s">%s</label>%s</span>'
        '<span class="fleet-tile__meta">%s</span></span>'
        '<span class="fleet-tile__ui">%s'
        '<select id="%s" class="fleet-choice-select" name="%s" data-choice-select%s>%s</select>'
        '%s%s%s</span>'
        "</div>"
    ) % (
        DIRTY_SECTION_ATTR, escape_html(i18n.t(REDRAW_LABEL)),
        icon_html("icon-picture", 20),
        REDRAW_LABEL_ID, REDRAW_SELECT_ID, escape_html(i18n.t(REDRAW_LABEL)),
        console_only.info_tip_html(
            i18n.t(REDRAW_LABEL), i18n.t(console_only.BRIEF_IMAGE_REFRESH)),
        escape_html(i18n.t(REDRAW_CAPTION)),
        _stepper_html(selected, error_attrs, view),
        REDRAW_SELECT_ID, REDRAW_FIELD_NAME, error_attrs, _options_html(selected, view),
        console_only.shown_value_html(dict(_choices(view)).get(selected, "")), hint_html, _field_error_html(errors, REDRAW_FIELD_NAME, REDRAW_SELECT_ID))
