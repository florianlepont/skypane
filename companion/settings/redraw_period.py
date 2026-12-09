# SPDX-License-Identifier: AGPL-3.0-only
"""The Image refresh tile: one list of named choices, off by default, and
the sentences that say what a choice costs.

The choices are the periods the server accepts
(`server.redraw_policy.REDRAW_INTERVAL_CHOICES_S`); "Off" is the absence of the
saved value, so choosing it removes the key.
"""
from companion import i18n
from companion.ui import console_only
from companion.ui.base import escape_html, icon_html
from companion.settings.form import (
    DIRTY_SECTION_ATTR, _field_error_attrs, _field_error_html)
from server import redraw_policy

REDRAW_FIELD_NAME = "redraw_interval_s"
REDRAW_SELECT_ID = "redraw-period"
REDRAW_HINT_ID = "redraw-period-hint"
# The posted value of the "Off" choice; every other choice posts its seconds.
REDRAW_OFF_VALUE = "off"

REDRAW_LABEL = i18n.msg("display.redraw_period", "Image refresh")
REDRAW_CAPTION = i18n.msg(
    "display.redraw_period_caption",
    "Choose how long a picture is kept before it is redrawn. "
    "The frame still checks for new data at its wake interval.")
REDRAW_OFF_LABEL = i18n.msg("display.redraw_period_off", "Off")
_CHOICE_LABELS = {
    900: i18n.msg("display.redraw_period_15_min", "15 min"),
    1800: i18n.msg("display.redraw_period_30_min", "30 min"),
    3600: i18n.msg("display.redraw_period_1_h", "1 h"),
    7200: i18n.msg("display.redraw_period_2_h", "2 h"),
    10800: i18n.msg("display.redraw_period_3_h", "3 h"),
    21600: i18n.msg("display.redraw_period_6_h", "6 h"),
    43200: i18n.msg("display.redraw_period_12_h", "12 h"),
}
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
    "This period is not longer than the wake interval, so nothing changes.")


def choice_label(period_s):
    """The visible name of one period, in the page's language."""
    return i18n.t(_CHOICE_LABELS[period_s])


def posted_choice(value):
    """The period a posted string names, `None` for the "Off" choice, or
    raises `ValueError` for anything that is not a listed choice."""
    if value == REDRAW_OFF_VALUE:
        return None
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
    else the saved period, else Off."""
    if submitted is not None and REDRAW_FIELD_NAME in submitted:
        try:
            chosen = posted_choice(str(submitted[REDRAW_FIELD_NAME]))
        except ValueError:
            chosen = current_period_s
    else:
        chosen = current_period_s
    return REDRAW_OFF_VALUE if chosen is None else str(chosen)


def _options_html(selected):
    choices = [(REDRAW_OFF_VALUE, i18n.t(REDRAW_OFF_LABEL))] + [
        (str(period_s), choice_label(period_s))
        for period_s in redraw_policy.REDRAW_INTERVAL_CHOICES_S]
    return "".join(
        '<option value="%s"%s>%s</option>' % (
            escape_html(value), " selected" if value == selected else "", escape_html(label))
        for value, label in choices)


def image_refresh_tile_html(current_period_s, hint, errors=None, submitted=None):
    """The Image refresh tile, a sibling of the Wake interval tile: an icon, the
    heading that names the list, the sentence that says what the setting does,
    and on the other side the list and the sentence under it. `hint` is the
    already-written cost sentence (`""` for none)."""
    hint_id = REDRAW_HINT_ID if hint else None
    hint_html = (
        '<span class="fleet-tile__hint" id="%s">%s</span>' % (
            REDRAW_HINT_ID, escape_html(hint)) if hint else "")
    return (
        '<div class="fleet-tile fleet-tile--wide fleet-tile--control" data-state="off" %s="%s">'
        '<span class="fleet-tile__text">'
        '<span class="fleet-tile__head"><span class="fleet-tile__icon">%s</span>'
        '<label class="fleet-tile__label" for="%s">%s</label></span>'
        '<span class="fleet-tile__meta">%s</span>%s</span>'
        '<span class="fleet-tile__ui">'
        '<select id="%s" name="%s"%s>%s</select>%s%s</span>'
        "</div>"
    ) % (
        DIRTY_SECTION_ATTR, escape_html(i18n.t(REDRAW_LABEL)),
        icon_html("icon-picture", 20),
        REDRAW_SELECT_ID, escape_html(i18n.t(REDRAW_LABEL)),
        escape_html(i18n.t(REDRAW_CAPTION)),
        console_only.brief_html(console_only.BRIEF_IMAGE_REFRESH),
        REDRAW_SELECT_ID, REDRAW_FIELD_NAME,
        _field_error_attrs(errors, REDRAW_FIELD_NAME, REDRAW_SELECT_ID, hint_id=hint_id),
        _options_html(_shown_value(current_period_s, submitted)),
        hint_html, _field_error_html(errors, REDRAW_FIELD_NAME, REDRAW_SELECT_ID))
