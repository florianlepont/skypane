# SPDX-License-Identifier: AGPL-3.0-only
"""The Image refresh tile: one list of named choices, 15 minutes by default,
and the sentences that say what a choice costs.

The choices are the periods the server accepts
(`server.redraw_policy.REDRAW_INTERVAL_CHOICES_S`). There is no "off": the
default period is the absence of the saved value, so choosing it removes the
key.
"""
from companion import i18n
import companion.ui.base as ui_base
from companion.ui import console_only
from companion.ui.base import escape_html, icon_html
from companion.settings.form import (
    DIRTY_SECTION_ATTR, _field_error_attrs, _field_error_html)
from server import redraw_policy

REDRAW_FIELD_NAME = "redraw_interval_s"
REDRAW_SELECT_ID = "redraw-period"
REDRAW_HINT_ID = "redraw-period-hint"
REDRAW_LABEL_ID = "redraw-period-label"
REDRAW_VALUE_ID = "redraw-period-value"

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
    900: i18n.msg("display.redraw_period_15_min", "15 min"),
    1800: i18n.msg("display.redraw_period_30_min", "30 min"),
    3600: i18n.msg("display.redraw_period_1_h", "1 h"),
    7200: i18n.msg("display.redraw_period_2_h", "2 h"),
    10800: i18n.msg("display.redraw_period_3_h", "3 h"),
    21600: i18n.msg("display.redraw_period_6_h", "6 h"),
    43200: i18n.msg("display.redraw_period_12_h", "12 h"),
}
_MINUTES_PER_HOUR = 60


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


def posted_choice(value):
    """The period a posted string names, or raises `ValueError` for anything
    that is not a listed choice."""
    try:
        period_s = int(value)
    except (TypeError, ValueError):
        raise ValueError("not a redraw period") from None
    if str(period_s) != value or period_s not in redraw_policy.REDRAW_INTERVAL_CHOICES_S:
        raise ValueError("not a redraw period")
    return period_s


def _shown_value(current_period_s, submitted):
    """The posted value of the choice to mark selected: the person's own
    submission when it names a listed choice (a rejected save repopulates),
    else the saved period, else the default."""
    if submitted is not None and REDRAW_FIELD_NAME in submitted:
        try:
            chosen = posted_choice(str(submitted[REDRAW_FIELD_NAME]))
        except ValueError:
            chosen = current_period_s
    else:
        chosen = current_period_s
    return str(redraw_policy.effective_period_s(chosen))


def _choices():
    """Every choice as (posted value, visible label), in the order the stepper
    walks them."""
    return [
        (str(period_s), choice_label(period_s))
        for period_s in redraw_policy.REDRAW_INTERVAL_CHOICES_S]


def _options_html(selected):
    """The list that posts. Each option also names the number and the unit the
    stepper draws (the field shows the number, the unit follows it)."""
    parts = []
    for value, label in _choices():
        number, unit = choice_number_and_unit(int(value))
        parts.append(
            '<option value="%s" data-number="%s" data-unit="%s"%s>%s</option>' % (
                escape_html(value), number, escape_html(i18n.t(unit)),
                " selected" if value == selected else "", escape_html(label)))
    return "".join(parts)


def _step_button_html(delta, label, disabled):
    return (
        '<button type="button" class="fleet-step" data-choice-step="%d" '
        'aria-label="%s"%s>%s</button>' % (
            delta, escape_html(i18n.t(label)), " disabled" if disabled else "",
            "\u2212" if delta < 0 else "+"))


def _stepper_html(selected, error_attrs):
    """The script-only way to pick a choice: a "−" button, a read-only field
    that names the choice, a "+" button. The field is a spinbutton over the
    choices' positions (its text is the position's label); the list below it
    stays the control that posts. The server draws the resting state, so a
    page with script shows it at once; value-controls.js moves it."""
    values = [value for value, _label in _choices()]
    labels = dict(_choices())
    position = values.index(selected)
    number, unit = choice_number_and_unit(int(selected))
    return (
        '<span class="fleet-stepper fleet-stepper--choice %s" role="group" '
        'data-choice-control>%s'
        '<input type="text" id="%s" class="fleet-minutes fleet-choice" readonly '
        'role="spinbutton" data-choice-input value="%s" aria-valuemin="0" '
        'aria-valuemax="%d" aria-valuenow="%d" aria-valuetext="%s" '
        'aria-labelledby="%s"%s>'
        '<span class="fleet-unit" aria-hidden="true" data-choice-unit>%s</span>%s'
        '<span class="visually-hidden" role="status" aria-live="polite" '
        'data-choice-live></span></span>') % (
        ui_base.JS_GATE_CLASS,
        _step_button_html(-1, REDRAW_SHORTER_LABEL, position == 0),
        REDRAW_VALUE_ID, number, len(values) - 1, position,
        escape_html(labels[selected]), REDRAW_LABEL_ID, error_attrs,
        escape_html(i18n.t(unit)),
        _step_button_html(1, REDRAW_LONGER_LABEL, position == len(values) - 1))


def image_refresh_tile_html(current_period_s, hint, errors=None, submitted=None):
    """The Image refresh tile, a sibling of the Wake interval tile: an icon, the
    heading that names the list, the sentence that says what the setting does,
    and on the other side the list and the sentence under it. `hint` is the
    already-written cost sentence (`""` for none)."""
    hint_id = REDRAW_HINT_ID if hint else None
    hint_html = (
        '<span class="fleet-tile__hint" id="%s">%s</span>' % (
            REDRAW_HINT_ID, escape_html(hint)) if hint else "")
    selected = _shown_value(current_period_s, submitted)
    error_attrs = _field_error_attrs(
        errors, REDRAW_FIELD_NAME, REDRAW_SELECT_ID, hint_id=hint_id)
    return (
        '<div class="fleet-tile fleet-tile--wide fleet-tile--control" data-state="off" %s="%s">'
        '<span class="fleet-tile__text">'
        '<span class="fleet-tile__head"><span class="fleet-tile__icon">%s</span>'
        '<label class="fleet-tile__label" id="%s" for="%s">%s</label></span>'
        '<span class="fleet-tile__meta">%s</span>%s</span>'
        '<span class="fleet-tile__ui">%s'
        '<select id="%s" class="fleet-choice-select" name="%s" data-choice-select%s>%s</select>'
        '%s%s</span>'
        "</div>"
    ) % (
        DIRTY_SECTION_ATTR, escape_html(i18n.t(REDRAW_LABEL)),
        icon_html("icon-picture", 20),
        REDRAW_LABEL_ID, REDRAW_SELECT_ID, escape_html(i18n.t(REDRAW_LABEL)),
        escape_html(i18n.t(REDRAW_CAPTION)),
        console_only.brief_html(console_only.BRIEF_IMAGE_REFRESH),
        _stepper_html(selected, error_attrs),
        REDRAW_SELECT_ID, REDRAW_FIELD_NAME, error_attrs, _options_html(selected),
        hint_html, _field_error_html(errors, REDRAW_FIELD_NAME, REDRAW_SELECT_ID))
