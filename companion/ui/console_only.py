# SPDX-License-Identifier: AGPL-3.0-only
"""Markup for elements that exist only on the Console desktop.

Each element is hidden by the `hidden` attribute everywhere, so a phone and a personal page
render as if it were absent (no box, nothing in the accessibility tree). Only the Console
stylesheet displays them, from 960px, under its scope class; an author `display` rule beats
the user-agent `[hidden]` rule, which is what makes that work. `data-console-only` marks them
for the phone comparison instrument, which leaves these subtrees out of its walk. Nothing
here reads a request value: every label is a fixed message or an escaped argument.
"""
from companion import i18n
from companion.ui.base import escape_html as escape
from companion.ui.base import icon_html

CONSOLE_ONLY_ATTRS = "data-console-only hidden"
ROW_ICON_SIZE = 14
BACK_ICON_SIZE = 16
_TAGS = ("span", "div")
_FLEET = i18n.msg("nav.fleet", "Fleet")

# The one-line descriptions of the three frame settings, shown instead of the longer sentences.
BRIEF_WAKE_INTERVAL = i18n.msg(
    "console.brief_wake_interval", "How often the frame checks for flights")
BRIEF_IMAGE_REFRESH = i18n.msg("console.brief_image_refresh", "How often the image is redrawn")
BRIEF_LED = i18n.msg("console.brief_led", "Lights at every check")
BRIEF_UPDATES_OFF = i18n.msg(
    "console.brief_updates_off", "Off: the update stays offered on this page.")

# The one line under the field of a short dialog.
HELPER_RENAME = i18n.msg(
    "console.helper_rename", "This name appears in your list of frames.")
HELPER_INVITE = i18n.msg(
    "console.helper_invite", "You get a link to send them. It is shown only once.")

# The Versions page leads with one row that states the software.
VERSIONS_STATE_HEADING = i18n.msg("console.versions_state", "State")
VERSIONS_SOFTWARE_LABEL = i18n.msg("console.versions_software", "Software")


def wrap_html(tag, css_class, inner_html, attrs=""):
    """`inner_html` in a hidden Console-only `<span>` or `<div>` of class `css_class`;
    `attrs` is extra, already-safe attribute markup (a heading role, for one)."""
    if tag not in _TAGS:
        raise ValueError("wrap_html builds a span or a div, not %r" % (tag,))
    return '<%s class="%s" %s%s>%s</%s>' % (
        tag, escape(css_class), CONSOLE_ONLY_ATTRS, attrs, inner_html, tag)


def brief_html(message):
    """The short, one-line description of a setting, shown in the middle column of its row in
    place of the longer sentence (which a phone and a personal page keep)."""
    return wrap_html("span", "fleet-tile__brief", escape(i18n.t(message)))


def row_icon_html(icon_id):
    """A decorative 14px icon before a key-value row's label, or "" when `icon_id` is not a
    sprite symbol. The row's label stays its accessible name."""
    symbol = icon_html(icon_id, ROW_ICON_SIZE)
    if not symbol:
        return ""
    return '<span class="console-row-icon" aria-hidden="true" %s>%s</span>' % (
        CONSOLE_ONLY_ATTRS, symbol)


def back_link_html():
    """The "Fleet" link at the top of a frame screen between 960 and 1199px, where the list
    and the frame are two screens. It leads to the list."""
    from companion.console import routes as console_routes
    return '<a class="console-back" href="%s" %s>%s<span>%s</span></a>' % (
        console_routes.FLEET_ROUTE, CONSOLE_ONLY_ATTRS, icon_html("icon-chevron-left", BACK_ICON_SIZE),
        escape(i18n.t(_FLEET)))


def _step_html(label, index, current_index):
    """One step of the progress: done before the current one, `aria-current` on it."""
    if index < current_index:
        attrs = ' data-step="done"'
    elif index == current_index:
        attrs = ' aria-current="step"'
    else:
        attrs = ""
    return '<li class="console-wizard__step"%s>%s</li>' % (attrs, escape(label))


def wizard_progress_html(step_labels, current_index, count_text):
    """The progress of a wizard: the count in words ("Step 3 of 4"), then the steps in order
    with those before `current_index` done and that one current. The count and the
    `aria-current` mark are the cues that do not rely on colour. Presentational only: nothing
    here moves between steps."""
    if not 0 <= current_index < len(step_labels):
        raise ValueError("the current step %r is not one of the %d steps" % (
            current_index, len(step_labels)))
    steps = "".join(_step_html(label, i, current_index) for i, label in enumerate(step_labels))
    return wrap_html(
        "div", "console-wizard__progress",
        '<p class="console-wizard__count">%s</p><ol class="console-wizard__steps">%s</ol>' % (
            escape(count_text), steps))


def helper_html(message):
    """The muted line under a dialog's field, shown in place of nothing on a phone."""
    return wrap_html("div", "modal__helper", escape(i18n.t(message)))
