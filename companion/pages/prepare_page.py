# SPDX-License-Identifier: AGPL-3.0-only
"""The Prepare a frame page: markup only.

An administrator works through three steps, one at a time: the hardware type
and release, plugging the frame in and choosing its USB port, then checking
the address read from the chip and preparing the frame. Each step has a
numbered badge. The step in progress is open and carries `aria-current="step"`;
a finished step collapses to one line with a check badge and a later step is
not shown (`data-step-state` is `current`, `done` or `later`). The page script
moves the steps; with no script the first step is the one shown and a notice
lists the steps as text. Nothing about the network is typed on this page and
the address every frame will call is server configuration that is never
rendered: a missing or invalid one is shown as an error that disables the
flow. The one field is an optional note about a battery pack that is not the
standard one.

The markup carries no secret, MAC address or hash. The script receives its
addresses and wording as one JSON attribute on the mount element. Every
dynamic value is escaped here.
"""
import datetime
import json
from typing import NamedTuple

from companion import i18n, prefs
from companion.ui import components as ui_components
from companion.ui import groups as ui_groups
from companion.ui import time as ui_time
from companion.ui.base import escape_html as _esc
from companion.ui.base import escaped_message as _t
from companion.ui.base import icon_html

PREPARE_ROUTE = "/fleet/prepare"
# The label page's address prefix; pinned equal to it by a test (importing the
# label route from here would be an import cycle).
LABEL_ROUTE_PREFIX = PREPARE_ROUTE + "/label/"
STATUS_ROUTE_PREFIX = PREPARE_ROUTE + "/status/"
MOUNT_ID = "prepare"
TYPE_ID = "prepare-type"
RELEASE_ID = "prepare-release"
CONNECT_ID = "prepare-connect"
ADDRESS_ID = "prepare-address"
GO_ID = "prepare-go"
RETRY_ID = "prepare-retry"
ANOTHER_ID = "prepare-another"
CONTINUE_ID = "prepare-continue"
START_OVER_ID = "prepare-start-over"
CHIP_ID = "prepare-chip"
FACTS_ID = "prepare-facts"
SUMMARY_ID = "prepare-summary-type"
RECOMMENDED_ID = "prepare-recommended"
DETAILS_ID = "prepare-details"
ALERT_ID = "prepare-alert"
STATUS_ID = "prepare-status"
LOG_ID = "prepare-log"
NOTE_ID = "prepare-note"
TYPE_NAME_ID = "prepare-type-name"
DONE_ID = "prepare-done"
LABEL_LINK_ID = "prepare-label-link"
CONTACT_ID = "prepare-contact"
ADDRESS_ERROR_ID = "prepare-address-error"
NOTE_MAX_CHARS = 80
RECENT_MAX = 20

# The three steps, in order, with the attribute the script moves between them.
STEP_TYPE, STEP_PORT, STEP_CHECK = "type", "port", "check"
STEPS = (STEP_TYPE, STEP_PORT, STEP_CHECK)
STEP_ATTRIBUTE = "data-prepare-step"

TITLE = i18n.msg("admin_prepare.title", "Prepare a frame")
PURPOSE = i18n.msg(
    "admin_prepare.purpose",
    "Write a published release to a new frame over USB, then register it.")
_STEP_TITLES = {
    STEP_TYPE: i18n.msg("admin_prepare.step_type", "Hardware type and release"),
    STEP_PORT: i18n.msg("admin_prepare.step_port", "Plug in the frame"),
    STEP_CHECK: i18n.msg("admin_prepare.step_check", "Check and prepare"),
}
_TYPE_HELP = i18n.msg(
    "admin_prepare.step_type_help",
    "Choose the hardware type of the frame and the release to write to it.")
_PORT_DONE = i18n.msg("admin_prepare.port_done", "Frame connected")
_CONTINUE = i18n.msg("admin_prepare.continue", "Continue")
_RECOMMENDED = i18n.msg("admin_prepare.recommended", "Recommended")
_FACT_CHIP = i18n.msg("admin_prepare.fact_chip", "Chip")
_FACT_TYPE = i18n.msg("admin_prepare.fact_type", "Type")
_FACT_ADDRESS = i18n.msg("admin_prepare.fact_address", "Address")
_TYPE_LABEL = i18n.msg("admin_prepare.type_label", "Hardware type")
_TYPE_OPTION = i18n.msg(
    "admin_prepare.type_option", "%s \u2013 %s mAh battery pack")
_PACK_HINT = i18n.msg(
    "admin_prepare.pack_hint",
    "Each type shows the battery pack that is recorded with the frame.")
_RELEASE_LABEL = i18n.msg("admin_prepare.release_label", "Release")
_NO_RELEASE = i18n.msg(
    "admin_prepare.no_release", "No release can be flashed yet.")
NO_RELEASE_MESSAGE = _NO_RELEASE
_PORT_HELP = i18n.msg(
    "admin_prepare.port_help",
    "Plug the frame into this computer with a USB cable and press its Reset "
    "button, then choose its USB port. Nothing is written in this step.")
_CONNECT = i18n.msg("admin_prepare.connect", "Connect the frame")
_CHECK_HELP = i18n.msg(
    "admin_prepare.check_help",
    "The address is read from the chip. Preparing writes the release to the "
    "frame and registers it.")
_NOTE_LABEL = i18n.msg("admin_prepare.note_label", "Battery pack note (optional)")
_NOTE_HELP = i18n.msg(
    "admin_prepare.note_help",
    "Only if this frame's battery pack is not the standard one.")
_NO_NETWORK = i18n.msg(
    "admin_prepare.no_network",
    "This frame has no network yet. Until its owner sets one up from a phone "
    "it shows an error screen and does not reach the server.")
_PREPARE = i18n.msg("admin_prepare.prepare", "Prepare this frame")
_RETRY = i18n.msg("admin_prepare.retry", "Try again")
_ANOTHER = i18n.msg("admin_prepare.another", "Prepare the next frame")
_START_OVER = i18n.msg("admin_prepare.start_over", "Start over")
_DETAILS = i18n.msg("admin_prepare.details", "Details for support")
_NOSCRIPT = i18n.msg(
    "admin_prepare.noscript",
    "Preparing a frame needs JavaScript and a desktop browser with Web "
    "Serial, such as Chrome or Edge. The steps are listed below, but they "
    "cannot be used in this browser as it is now.")
_ADDRESS_MISSING_TITLE = i18n.msg(
    "admin_prepare.address_missing_title", "The device address is not set")
_ADDRESS_MISSING = i18n.msg(
    "admin_prepare.address_missing",
    "The address that frames call is not set on the server, or is not valid, "
    "so no frame can be prepared yet. The person who runs the server sets it "
    "(SKYPANE_DEVICE_BASE_URL) and restarts the companion.")
_DONE_TITLE = i18n.msg("admin_prepare.done_title", "Frame ready")
_DONE_PACK = i18n.msg("admin_prepare.done_pack", "Battery pack recorded")
_LABEL_LINK = i18n.msg("admin_prepare.label_link", "Print the label")
_CONTACT_LABEL = i18n.msg("admin_prepare.contact_label", "First contact")
_CONTACT_NOT_YET = i18n.msg("admin_prepare.contact_not_yet", "Not yet")
_CONTACT_HINT = i18n.msg(
    "admin_prepare.contact_hint",
    "This frame has no network yet. Its owner sets it up from a phone.")
_RECENT_TITLE = i18n.msg("admin_prepare.recent_title", "Recently prepared frames")
_RECENT_EMPTY = i18n.msg(
    "admin_prepare.recent_empty", "No frame has been prepared yet.")
_RECENT_PREPARED = i18n.msg("admin_prepare.recent_prepared", "Prepared %s")
_RECENT_RESET = i18n.msg("admin_prepare.recent_reset", "Reset %s")
_RECENT_LINK = i18n.msg("admin_prepare.recent_link", "Label")
_RECENT_LINK_ARIA = i18n.msg(
    "admin_prepare.recent_link_aria", "Open the label of frame %s")

# The wording the script shows, by key. The failure texts name the step that
# failed; the verify text takes the name of the region that did not read back.
_SCRIPT_TEXTS = {
    "loading": i18n.msg("admin_prepare.loading", "Loading the release files…"),
    "ready_to_connect": i18n.msg(
        "admin_prepare.ready_to_connect",
        "Plug in the frame, press its Reset button, then choose the USB port."),
    "connecting": i18n.msg("admin_prepare.connecting", "Connecting to the frame…"),
    "checking": i18n.msg(
        "admin_prepare.checking", "Checking this frame with the server…"),
    "ready": i18n.msg(
        "admin_prepare.ready", "Check the address, then prepare the frame."),
    "writing": i18n.msg(
        "admin_prepare.writing",
        "Writing to the frame. Keep this tab in front and the cable plugged in."),
    "verifying": i18n.msg(
        "admin_prepare.verifying", "Reading everything back to check it…"),
    "registering": i18n.msg("admin_prepare.registering", "Registering the frame…"),
    "done": i18n.msg(
        "admin_prepare.done", "Frame prepared. It is waiting for its first contact."),
    "failed_download": i18n.msg(
        "admin_prepare.failed_download",
        "The release files could not be loaded. Reload the page and try again."),
    "failed_signature": i18n.msg(
        "admin_prepare.failed_signature",
        "This release is not signed with the SkyPane release key, so it was not "
        "used. Nothing was written. Choose another release."),
    "failed_plan": i18n.msg(
        "admin_prepare.failed_plan",
        "The flash layout of this release cannot be written safely. Nothing was "
        "written. Choose another release."),
    "failed_connect": i18n.msg(
        "admin_prepare.failed_connect",
        "Could not connect to the frame. Check the cable, press Reset on the "
        "frame, then choose the USB port again."),
    "failed_check": i18n.msg(
        "admin_prepare.failed_check",
        "The server could not check this frame. Nothing was written."),
    "failed_write": i18n.msg(
        "admin_prepare.failed_write",
        "Writing to the frame failed. Nothing was registered. Unplug the frame, "
        "plug it in again and start over."),
    "failed_verify": i18n.msg(
        "admin_prepare.failed_verify",
        "The frame did not read back correctly (%s). Nothing was registered. "
        "Start over."),
    "failed_commit": i18n.msg(
        "admin_prepare.failed_commit",
        "The frame was written but could not be registered. Start over: it "
        "will get a new secret."),
    "refused_registered": i18n.msg(
        "admin_prepare.refused_registered",
        "This frame is already registered. Nothing was written."),
    "refused_pending": i18n.msg(
        "admin_prepare.refused_pending",
        "This frame is already waiting to be paired. Nothing was written."),
    "refused_retired": i18n.msg(
        "admin_prepare.refused_retired",
        "This frame was retired. Nothing was written."),
    "refused_live": i18n.msg(
        "admin_prepare.refused_live",
        "This is the live frame. It was not changed and keeps running."),
    "refused_wrong_chip": i18n.msg(
        "admin_prepare.refused_wrong_chip",
        "The board on this cable is not an ESP32-S3, the chip frames use. "
        "Nothing was written."),
    "refused_wrong_flash": i18n.msg(
        "admin_prepare.refused_wrong_flash",
        "The flash size of the board on this cable is not the one this "
        "hardware type uses. Nothing was written."),
    "refused_unknown_type": i18n.msg(
        "admin_prepare.refused_unknown_type",
        "This hardware type cannot be prepared. Nothing was written."),
    "address_not_set": i18n.msg(
        "admin_prepare.address_not_set",
        "The address that frames call is not set on the server, so no frame "
        "can be prepared yet. Nothing was written."),
    "unsupported_title": i18n.msg(
        "admin_prepare.unsupported_title", "This browser cannot reach a USB port."),
    "failed_title": i18n.msg("admin_prepare.failed_title", "Not prepared"),
    "unsupported_browser": i18n.msg(
        "admin_prepare.unsupported_browser",
        "This browser cannot flash a frame: it has no Web Serial, which is how "
        "the page talks to the USB port. Use desktop Chrome or Edge. Other "
        "browsers have not been tested."),
    "failed_check_unavailable": i18n.msg(
        "admin_prepare.failed_check_unavailable",
        "The server cannot check its registry right now. Nothing was written. "
        "Try again in a moment."),
    "failed_throttled": i18n.msg(
        "admin_prepare.failed_throttled",
        "Too many refused attempts from this session. Nothing was written. "
        "Wait %s s before trying again."),
    "failed_throttled_soon": i18n.msg(
        "admin_prepare.failed_throttled_soon",
        "Too many refused attempts from this session. Nothing was written. "
        "Wait a little before trying again."),
    "number_sample": i18n.msg("admin_prepare.number_sample", "10,000"),
    "pack_value": i18n.msg("admin_prepare.pack_value", "%s mAh"),
    "pack_note": i18n.msg("admin_prepare.pack_note", "Note: %s"),
    "contact_label": _CONTACT_LABEL,
    "contact_enrolled": i18n.msg(
        "admin_prepare.contact_enrolled",
        "Enrolled: the frame has introduced itself to the server"),
    "contact_seen": i18n.msg("admin_prepare.contact_seen", "Seen"),
    "contact_seen_firmware": i18n.msg(
        "admin_prepare.contact_seen_firmware", "Seen, firmware %s"),
    "contact_paired": i18n.msg("admin_prepare.contact_paired", "Paired with its owner"),
    "reset_link": i18n.msg("admin_prepare.reset_link", "Reset this frame\u2026"),
}
SCRIPT_TEXTS = _SCRIPT_TEXTS


def script_config(urls, messages=None):
    """The JSON the script reads from the mount element: the route addresses
    and the wording in the visitor's language. `messages` replaces the
    default wording (another page that drives the same script passes its own
    set)."""
    config = dict(urls)
    config["texts"] = {
        key: i18n.t(message)
        for key, message in (_SCRIPT_TEXTS if messages is None else messages).items()}
    return json.dumps(config, separators=(",", ":"))




class RecentRow(NamedTuple):
    """One prepared frame in the list: its label id, its type's name, when it
    was last prepared (epoch seconds) and whether that was a reset."""

    label_id: str
    type_name: str
    when: int
    reset: bool = False


class PrepareView(NamedTuple):
    """What the page shows. `releases` maps each hardware type to the
    releases that can be flashed, `labels` and `packs` map a type to its name
    and its standard battery pack in mAh, `urls` carries the addresses the
    script calls, `address_set` is whether the device address is configured
    and valid, `recent` is the latest prepared frames (None when the fleet
    database could not be read) and `recommended` maps a type to the version
    its release policy recommends (None or a missing type: none is)."""

    releases: dict
    labels: dict
    packs: dict
    urls: dict
    address_set: bool
    recent: tuple | None
    recommended: dict | None = None


def interactive(view):
    """True when the flow can run: a release can be flashed and the device
    address is set. Only then does the page load its script."""
    return view.address_set and any(view.releases.values())


def mah_text(capacity):
    """A battery capacity as it is written in the visitor's language."""
    text = format(int(capacity), ",")
    return text.replace(",", "\u202f") if prefs.current_lang() == "fr" else text


def _type_text(labels, packs, key):
    pack = packs.get(key)
    if pack is None:
        return labels[key]
    return i18n.t(_TYPE_OPTION) % (labels[key], mah_text(pack))


def _type_options(flashable, labels, packs):
    return "".join(
        '<option value="%s" data-name="%s" data-pack-mah="%s">%s</option>' % (
            _esc(key), _esc(labels[key]), _esc(str(packs.get(key, ""))),
            _esc(_type_text(labels, packs, key)))
        for key in flashable)


def _release_options(flashable, first_type, recommended):
    """One `<option>` per flashable release; the ones of other types start
    hidden and the script shows them when their type is chosen. The release
    a type's policy recommends is marked for the script's "Recommended"
    pill."""
    out = []
    for hardware_type, items in flashable.items():
        for item in items:
            hidden = "" if hardware_type == first_type else " hidden disabled"
            mark = (" data-recommended" if recommended.get(hardware_type) == item["version"]
                    else "")
            out.append('<option value="%s" data-type="%s"%s%s>%s</option>' % (
                _esc(item["version"]), _esc(hardware_type), mark, hidden,
                _esc(item["version"])))
    return "".join(out)


def field_html(field_id, label, control, help_message=None, head_extra=""):
    """A labelled field. `head_extra` is trusted markup placed beside the
    label (a pill)."""
    help_html = '<p class="text-label">%s</p>' % _t(help_message) if help_message else ""
    label_html = '<label for="%s">%s</label>' % (field_id, _t(label))
    if head_extra:
        label_html = '<div class="prepare-field-head">%s%s</div>' % (label_html, head_extra)
    return '<div class="modal__field">%s%s%s</div>' % (label_html, control, help_html)


def picker_html(releases, labels, packs, *, disabled=False, recommended=None):
    """The hardware type and release pickers with the battery pack each type
    records. It reads only its arguments, so another page can reuse it (the
    release choice of a reset). `disabled` turns both selects off;
    `recommended` maps a type to its recommended version."""
    flashable = {key: items for key, items in releases.items() if items}
    if not flashable:
        return '<p class="text-label">%s</p>' % _t(_NO_RELEASE)
    off = " disabled" if disabled else ""
    first_type = next(iter(flashable))
    pill = ui_components.pill_html(
        i18n.t(_RECOMMENDED), "ok", attrs=' id="%s" hidden' % RECOMMENDED_ID)
    return (
        field_html(TYPE_ID, _TYPE_LABEL, '<select id="%s"%s>%s</select>' % (
            TYPE_ID, off, _type_options(flashable, labels, packs)), _PACK_HINT)
        + field_html(RELEASE_ID, _RELEASE_LABEL, '<select id="%s"%s>%s</select>' % (
            RELEASE_ID, off, _release_options(flashable, first_type, recommended or {})),
            head_extra=pill))


def type_step_html(view, help_message=None):
    """Step 1's content: what it asks, the two pickers and Continue."""
    picker = picker_html(
        view.releases, view.labels, view.packs, disabled=not view.address_set,
        recommended=view.recommended)
    go = ui_components.button_html(
        i18n.t(_CONTINUE), "primary", attrs=' id="%s" disabled' % CONTINUE_ID)
    return '<p class="text-label">%s</p>%s<div class="prepare-actions">%s</div>' % (
        _t(help_message or _TYPE_HELP), picker, go)


def step_title(name):
    """The heading message of step `name`."""
    return _STEP_TITLES[name]


def _badge_html():
    return (
        '<span class="prepare-step__badge" aria-hidden="true">'
        '<span class="prepare-step__number">%s</span>%s</span>')


def step_html(name, body, current, title=None, collapsed_html=""):
    """One step: a numbered badge, a heading and its content. The step in
    progress carries `aria-current="step"` and is open; the others are marked
    not yet reached and not shown. `title` replaces the step's heading and
    `collapsed_html` is the trusted markup of the one line the step collapses to
    once it is finished."""
    state = (' aria-current="step" data-reached="true" data-step-state="current"' if current
             else ' data-reached="false" data-step-state="later"')
    badge = _badge_html() % (STEPS.index(name) + 1, icon_html("icon-check", 16))
    return (
        '<li class="pair-step prepare-step" %s="%s"%s>%s'
        '<div class="prepare-step__content"><h2 class="pair-step__title">%s</h2>'
        '<p class="prepare-step__done">%s</p>'
        '<div class="prepare-step__body">%s</div></div></li>'
    ) % (STEP_ATTRIBUTE, name, state, badge, _t(title or _STEP_TITLES[name]), collapsed_html, body)


def port_step_html(help_message=None):
    connect = ui_components.button_html(
        i18n.t(_CONNECT), "primary", attrs=' id="%s" disabled' % CONNECT_ID)
    return (
        '<p class="text-label">%s</p><div class="prepare-actions">%s</div>'
        % (_t(help_message or _PORT_HELP), connect))


def port_done_html():
    """The line step 2 collapses to once the frame is connected."""
    return _t(_PORT_DONE)


def type_done_html():
    """The line step 1 collapses to; the script writes the chosen type and
    release into it."""
    return '<span id="%s"></span>' % SUMMARY_ID


def _fact_row(label, value_html, row_id=""):
    ident = ' id="%s"' % row_id if row_id else ""
    hidden = " hidden" if row_id else ""
    return '<div class="prepare-facts__row"%s%s><dt>%s</dt><dd>%s</dd></div>' % (
        ident, hidden, _t(label), value_html)


def facts_html(view):
    """What was read from the frame, as plain rows: the chip, the hardware
    type and the address. The script shows them once a chip has been read."""
    first = next((key for key, items in view.releases.items() if items), None)
    name = _esc(view.labels[first]) if first is not None else ""
    return (
        '<dl class="prepare-facts" id="%s" hidden>%s%s%s</dl>'
    ) % (
        FACTS_ID,
        _fact_row(_FACT_CHIP, '<span id="%s"></span>' % CHIP_ID),
        _fact_row(_FACT_TYPE, '<span id="%s">%s</span>' % (TYPE_NAME_ID, name)),
        _fact_row(
            _FACT_ADDRESS,
            '<output id="%s" class="prepare-address mono"></output>' % ADDRESS_ID,
            ADDRESS_ID + "-row"))


def _note_field_html():
    control = (
        '<input type="text" id="%s" name="note" maxlength="%d" autocomplete="off" '
        'spellcheck="false" data-1p-ignore data-lpignore="true">' % (NOTE_ID, NOTE_MAX_CHARS))
    return field_html(NOTE_ID, _NOTE_LABEL, control, _NOTE_HELP)


def check_actions_html(go_html):
    """Step 3's buttons: the one that writes (`go_html`), Try again and
    Start over; the script shows each when it applies."""
    retry = ui_components.button_html(
        i18n.t(_RETRY), "secondary", attrs=' id="%s" hidden' % RETRY_ID)
    start_over = ui_components.button_html(
        i18n.t(_START_OVER), "secondary", attrs=' id="%s" hidden' % START_OVER_ID)
    return '<div class="prepare-actions">%s</div>' % (go_html + retry + start_over)


def _check_step(view):
    prepare = ui_components.button_html(
        i18n.t(_PREPARE), "primary", attrs=' id="%s" disabled' % GO_ID)
    return (
        '<div class="prepare-review"><p class="text-label">%s</p>%s%s'
        '<p class="text-label prepare-no-network">%s</p></div>'
        '<div class="pair-alert" id="%s" role="alert" hidden></div>%s'
    ) % (
        _t(_CHECK_HELP), facts_html(view), _note_field_html(), _t(_NO_NETWORK), ALERT_ID,
        check_actions_html(prepare))


def _alert_box(alert_id, title, text):
    return (
        '<div class="pair-alert" id="%s" role="alert">%s<div class="pair-alert__text">'
        '<p class="field-error pair-alert__title">%s</p><p class="text-label">%s</p>'
        "</div></div>"
    ) % (alert_id, icon_html("icon-toast-error", 20, "pair-alert__icon"), _t(title), _t(text))


def noscript_html(message=_NOSCRIPT, steps=()):
    """The notice shown with scripts blocked and, under it, the steps as text:
    `steps` is (title, help) message pairs."""
    listing = "".join(
        "<li><strong>%s</strong> %s</li>" % (_t(title), _t(text)) for title, text in steps)
    if listing:
        listing = '<ol class="prepare-noscript-steps">%s</ol>' % listing
    return '<noscript><p class="field-error prepare-noscript">%s</p>%s</noscript>' % (
        _t(message), listing)


def address_error_html():
    """The alert shown in place of a flow that cannot run because the device
    address is not set or not valid. It never offers a way to type one."""
    return _alert_box(ADDRESS_ERROR_ID, _ADDRESS_MISSING_TITLE, _ADDRESS_MISSING)


def done_html(title=_DONE_TITLE, hint=_CONTACT_HINT):
    """The panel the script reveals once a frame is registered: the title, the
    recorded pack and note, the first-contact line, then the label and
    next-frame buttons."""
    label = ui_components.button_html(
        i18n.t(_LABEL_LINK), "primary", href="#",
        attrs=' id="%s" target="_blank" rel="noopener" hidden' % LABEL_LINK_ID)
    another = ui_components.button_html(
        i18n.t(_ANOTHER), "secondary", attrs=' id="%s"' % ANOTHER_ID)
    return (
        '<section class="prepare-done" id="%s" aria-labelledby="%s-title" hidden>'
        '<div class="prepare-done__head">%s<h2 class="pair-step__title" id="%s-title">%s</h2></div>'
        '<p class="text-label"><span>%s</span> <span id="%s-pack"></span> '
        '<span id="%s-note"></span></p>'
        '<p class="prepare-contact"><span>%s</span> '
        '<span id="%s" data-contact="waiting">%s</span></p>'
        '<p class="text-label" id="%s-hint">%s</p>'
        '<div class="prepare-actions">%s%s</div></section>'
    ) % (
        DONE_ID, DONE_ID, _badge_html() % ("", icon_html("icon-check", 16)),
        DONE_ID, _t(title), _t(_DONE_PACK), DONE_ID, DONE_ID,
        _t(_CONTACT_LABEL), CONTACT_ID, _t(_CONTACT_NOT_YET), CONTACT_ID, _t(hint),
        label, another)


def _date_text(epoch):
    local = datetime.datetime.fromtimestamp(epoch, datetime.timezone.utc).astimezone(
        ui_time.display_zone())
    return "%d %s %d, %s" % (
        local.day, ui_time.month_abbr(local.month), local.year, local.strftime("%H:%M"))


def _recent_row(row):
    when = i18n.t(_RECENT_RESET if row.reset else _RECENT_PREPARED) % _date_text(row.when)
    detail = '%s<span class="mono prepare-recent__id">%s</span>' % (_esc(when), _esc(row.label_id))
    link = '<a class="fleet-action-button row__trailing" href="%s" aria-label="%s">%s</a>' % (
        _esc(LABEL_ROUTE_PREFIX + row.label_id),
        _esc(i18n.t(_RECENT_LINK_ARIA) % row.label_id), _t(_RECENT_LINK))
    return ui_groups.row(row.type_name, detail_html=detail, trailing_html=link)


def recent_html(recent):
    """The latest prepared frames, each with its label link; an empty state
    when there are none. `recent` None (an unreadable database) shows nothing."""
    if recent is None:
        return ""
    rows = "".join(_recent_row(row) for row in recent[:RECENT_MAX])
    if not rows:
        return ui_groups.group_panel(
            '<p class="text-label">%s</p>' % _t(_RECENT_EMPTY),
            label=i18n.t(_RECENT_TITLE), label_id="prepare-recent-title",
            extra_class="prepare-recent")
    return ui_groups.group(
        rows, label=i18n.t(_RECENT_TITLE), label_id="prepare-recent-title",
        extra_class="prepare-recent")


def shell_html(view, steps, done, config, intent="", noscript=_NOSCRIPT, noscript_steps=()):
    """The card that holds a flow: the notices, the steps, the status line,
    the finished panel and the details for support, mounted for the page
    script. `config` is `script_config(...)`; `intent` names the flow when it
    is not preparation, `noscript` is the notice shown with scripts blocked
    and `noscript_steps` the (title, help) pairs listed under it."""
    address_error = "" if view.address_set else address_error_html()
    intent_attr = ' data-intent="%s"' % _esc(intent) if intent else ""
    return (
        '<div class="pair-form pair-card reveal" id="%s" data-prepare="%s"%s>'
        '<div class="pair-card__main">%s%s%s<ol class="pair-steps">%s</ol>'
        '<p class="text-label" id="%s" role="status" aria-live="polite"></p>%s'
        '<details class="prepare-details" id="%s" hidden><summary>%s</summary>'
        '<pre class="prepare-log mono" id="%s"></pre></details>'
        "</div></div>"
    ) % (
        MOUNT_ID, _esc(config), intent_attr, noscript_html(noscript, noscript_steps),
        address_error, ui_components.csrf_field(), steps, STATUS_ID, done, DETAILS_ID,
        _t(_DETAILS), LOG_ID)


def _card_html(view):
    steps = "".join((
        step_html(STEP_TYPE, type_step_html(view), True, collapsed_html=type_done_html()),
        step_html(STEP_PORT, port_step_html(), False, collapsed_html=port_done_html()),
        step_html(STEP_CHECK, _check_step(view), False)))
    listed = tuple((step_title(name), text) for name, text in zip(
        STEPS, (_TYPE_HELP, _PORT_HELP, _CHECK_HELP)))
    return shell_html(
        view, steps, done_html(), script_config(view.urls), noscript_steps=listed)


def render(view):
    """The page body: the three steps and, below them, the prepared frames.
    With no flashable release there is nothing to step through, so the page
    says so and lists the frames already prepared."""
    if not any(view.releases.values()):
        return (
            '<p class="text-label">%s</p>' % _t(_NO_RELEASE)) + recent_html(view.recent)
    return _card_html(view) + recent_html(view.recent)
