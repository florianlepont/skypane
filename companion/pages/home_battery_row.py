# SPDX-License-Identifier: AGPL-3.0-only
"""The battery pill of Home's pills row, shown to every signed-in person.

A pill that opens the battery panel: the battery icon, the word and the charge. A low or very
low level adds its word, and a probable charge adds the shared hedged "Probably
charging" pill (never colour alone). With no reading it says so.
"""

import companion.i18n as i18n
import companion.layout as layout
import companion.ui.modal as ui_modal
from companion.layout import escape_html

LABEL = i18n.msg("home.battery_label", "Battery")
LOW_TEXT = i18n.msg("home.battery_low", "Low")
CRITICAL_TEXT = i18n.msg("home.battery_critical", "Very low")
PERCENT_TEXT = i18n.msg("home.battery_row_percent", "%d%%")
NONE_TEXT = i18n.msg("home.battery_row_none", "No reading yet")

# The healthy level has no word: the percentage says it.
LEVEL_WORDS = {"ok": None, "low": LOW_TEXT, "critical": CRITICAL_TEXT}


def pill_html(percent, level, charging, dialog_id):
    """The pill. `percent` is None without a reading; `level` is "ok", "low"
    or "critical"; `charging` marks a probable charge; `dialog_id` is the
    battery panel the pill opens."""
    if percent is None:
        text, tone = "%s · %s" % (i18n.t(LABEL), i18n.t(NONE_TEXT)), "none"
    else:
        word = None if charging else LEVEL_WORDS[level]
        text = "%s %s" % (i18n.t(LABEL), i18n.t(PERCENT_TEXT) % percent)
        if word is not None:
            text += " · %s" % i18n.t(word)
        tone = level
    inner = '%s<span class="home-pill__text">%s</span>%s' % (
        layout.icon_html("icon-battery", 20), escape_html(text),
        layout.battery_charging_pill_html("home-battery-pill__charging")
        if charging and percent is not None else "")
    return ui_modal.trigger_html(
        dialog_id, inner,
        extra_class="home-pill home-pill--link home-battery-pill home-battery-pill--%s" % tone)
