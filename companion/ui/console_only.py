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
    "console.brief_wake_interval",
    "When the frame connects to the server to fetch the image")
BRIEF_IMAGE_REFRESH = i18n.msg("console.brief_image_refresh", "How often the image is redrawn")
BRIEF_LED = i18n.msg("console.brief_led", "Lights at every check")
BRIEF_UPDATES_OFF = i18n.msg(
    "console.brief_updates_off", "Off: the update stays offered on this page.")

# The name an info button reads out: "About Wake interval".
INFO_TIP_LABEL = i18n.msg("console.info_tip", "About %s")
# Hidden everywhere like the elements above, but shown by the phone sheet too: a Console
# setting or tool keeps its description behind this button at every width.
INFO_TIP_ATTRS = "data-console-tip hidden"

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


def info_tip_html(label, text):
    """The one-line description `text` of the Console setting or tool named `label`, in a
    bubble under its name. The name itself opens it (a hover with a mouse, a tap): the
    summary is laid invisibly over the name's line. Both are plain, translated text. A
    `<details>`, so it works without script; Escape and a tap elsewhere close it (modal.js)."""
    return (
        '<details class="console-tip" %s><summary class="console-tip__button" aria-label="%s">'
        '</summary><span class="console-tip__text">%s</span></details>' % (
            INFO_TIP_ATTRS, escape(i18n.t(INFO_TIP_LABEL) % label), escape(text)))


def shown_value_html(text):
    """The chosen value of a setting's native list, drawn as text at the right of its row on a
    phone, where the list itself is laid invisibly over the whole row so that any tap on the row
    opens it. Hidden from assistive technology: the list already names its choice.
    `value-controls.js` keeps it in step with the list."""
    return wrap_html("span", "fleet-tile__shown", escape(text), ' aria-hidden="true" data-shown-value')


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


def helper_html(message):
    """The muted line under a dialog's field, shown in place of nothing on a phone."""
    return wrap_html("div", "modal__helper", escape(i18n.t(message)))
