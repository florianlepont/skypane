# SPDX-License-Identifier: AGPL-3.0-only
"""The Prepare a frame page: markup only.

An administrator works through three steps: the hardware type and release,
plugging the frame in and choosing its USB port, then checking the address
read from the chip and preparing the frame. The step in progress carries
`aria-current="step"`; the page script moves it, and with no script the first
step is the active one. Nothing about the network is typed on this page and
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
    STEP_TYPE: i18n.msg(
        "admin_prepare.step_type", "Step 1: Hardware type and release"),
    STEP_PORT: i18n.msg(
        "admin_prepare.step_port", "Step 2: Plug in and choose the USB port"),
    STEP_CHECK: i18n.msg("admin_prepare.step_check", "Step 3: Check and prepare"),
}
_TYPE_LABEL = i18n.msg("admin_prepare.type_label", "Hardware type")
_TYPE_LINE = i18n.msg("admin_prepare.type_line", "Hardware type:")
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
_CONNECT = i18n.msg("admin_prepare.connect", "Choose the USB port")
_CHECK_HELP = i18n.msg(
    "admin_prepare.check_help",
    "The address is read from the chip. Preparing writes the release to the "
    "frame and registers it.")
_ADDRESS_LABEL = i18n.msg("admin_prepare.address_label", "Address read from the chip")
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
RETRY_MESSAGE = _RETRY
_ANOTHER = i18n.msg("admin_prepare.another", "Prepare another frame")
_DETAILS = i18n.msg("admin_prepare.details", "Technical details")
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
_DONE_TITLE = i18n.msg("admin_prepare.done_title", "Frame prepared")
_DONE_PACK = i18n.msg("admin_prepare.done_pack", "Battery pack recorded")
_LABEL_LINK = i18n.msg("admin_prepare.label_link", "Open the frame label")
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
    and valid, and `recent` is the latest prepared frames (None when the
    fleet database could not be read)."""

    releases: dict
    labels: dict
    packs: dict
    urls: dict
    address_set: bool
    recent: tuple | None


def interactive(view):
    """True when the flow can run: a release can be flashed and the device
    address is set. Only then does the page load its script."""
    return view.address_set and any(view.releases.values())


def mah_text(capacity):
    """A battery capacity as it is written in the visitor's language."""
    text = format(int(capacity), ",")
    return text.replace(",", " ") if prefs.current_lang() == "fr" else text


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


def _release_options(flashable, first_type):
    """One `<option>` per flashable release; the ones of other types start
    hidden and the script shows them when their type is chosen."""
    out = []
    for hardware_type, items in flashable.items():
        for item in items:
            hidden = "" if hardware_type == first_type else " hidden disabled"
            out.append('<option value="%s" data-type="%s"%s>%s</option>' % (
                _esc(item["version"]), _esc(hardware_type), hidden, _esc(item["version"])))
    return "".join(out)


def field_html(field_id, label, control, help_message=None):
    help_html = '<p class="text-label">%s</p>' % _t(help_message) if help_message else ""
    return (
        '<div class="modal__field"><label for="%s">%s</label>%s%s</div>'
        % (field_id, _t(label), control, help_html))


def picker_html(releases, labels, packs, *, disabled=False):
    """The hardware type and release pickers with the battery pack each type
    records. It reads only its arguments, so another page can reuse it (the
    release choice of a reset). `disabled` turns both selects off."""
    flashable = {key: items for key, items in releases.items() if items}
    if not flashable:
        return '<p class="text-label">%s</p>' % _t(_NO_RELEASE)
    off = " disabled" if disabled else ""
    first_type = next(iter(flashable))
    return (
        field_html(TYPE_ID, _TYPE_LABEL, '<select id="%s"%s>%s</select>' % (
            TYPE_ID, off, _type_options(flashable, labels, packs)), _PACK_HINT)
        + field_html(RELEASE_ID, _RELEASE_LABEL, '<select id="%s"%s>%s</select>' % (
            RELEASE_ID, off, _release_options(flashable, first_type))))


def step_html(name, body, current, title=None):
    """One step: a numbered heading and its content. The step in progress
    carries `aria-current="step"`; the others are marked not yet reached.
    `title` replaces the step's heading."""
    state = ' aria-current="step" data-reached="true"' if current else ' data-reached="false"'
    return (
        '<li class="pair-step prepare-step" %s="%s"%s>'
        '<h2 class="pair-step__title">%s</h2>%s</li>'
    ) % (STEP_ATTRIBUTE, name, state, _t(title or _STEP_TITLES[name]), body)


def port_step_html(help_message=None):
    connect = ui_components.button_html(
        i18n.t(_CONNECT), "secondary", attrs=' id="%s" disabled' % CONNECT_ID)
    return (
        '<p class="text-label">%s</p><div class="pair-form__actions">%s</div>'
        % (_t(help_message or _PORT_HELP), connect))


def type_name_html(view):
    first = next((key for key, items in view.releases.items() if items), None)
    name = _esc(view.labels[first]) if first is not None else ""
    return (
        '<p class="prepare-target"><span>%s</span> <strong id="%s">%s</strong></p>'
        % (_t(_TYPE_LINE), TYPE_NAME_ID, name))


def address_row_html():
    return (
        '<div class="modal__field" id="%s-row" hidden>'
        '<span id="%s-label">%s</span>'
        '<output id="%s" class="prepare-address mono" aria-labelledby="%s-label"></output>'
        "</div>") % (ADDRESS_ID, ADDRESS_ID, _t(_ADDRESS_LABEL), ADDRESS_ID, ADDRESS_ID)


def _note_field_html():
    control = (
        '<input type="text" id="%s" name="note" maxlength="%d" autocomplete="off" '
        'spellcheck="false" data-1p-ignore data-lpignore="true">' % (NOTE_ID, NOTE_MAX_CHARS))
    return field_html(NOTE_ID, _NOTE_LABEL, control, _NOTE_HELP)


def _check_step(view):
    prepare = ui_components.button_html(
        i18n.t(_PREPARE), "primary", attrs=' id="%s" disabled' % GO_ID)
    retry = ui_components.button_html(
        i18n.t(_RETRY), "secondary", attrs=' id="%s" hidden' % RETRY_ID)
    another = ui_components.button_html(
        i18n.t(_ANOTHER), "secondary", attrs=' id="%s" hidden' % ANOTHER_ID)
    return (
        '<p class="text-label">%s</p>%s%s%s'
        '<div class="pair-alert" id="%s" role="alert" hidden></div>'
        '<p class="text-label prepare-no-network">%s</p>'
        '<div class="pair-form__actions">%s</div>'
    ) % (
        _t(_CHECK_HELP), type_name_html(view), address_row_html(), _note_field_html(),
        ALERT_ID, _t(_NO_NETWORK), prepare + retry + another)


def _alert_box(alert_id, title, text):
    return (
        '<div class="pair-alert" id="%s" role="alert">%s<div class="pair-alert__text">'
        '<p class="field-error pair-alert__title">%s</p><p class="text-label">%s</p>'
        "</div></div>"
    ) % (alert_id, icon_html("icon-toast-error", 20, "pair-alert__icon"), _t(title), _t(text))


def noscript_html(message=_NOSCRIPT):
    return '<noscript><p class="field-error prepare-noscript">%s</p></noscript>' % _t(message)


def address_error_html():
    """The alert shown in place of a flow that cannot run because the device
    address is not set or not valid. It never offers a way to type one."""
    return _alert_box(ADDRESS_ERROR_ID, _ADDRESS_MISSING_TITLE, _ADDRESS_MISSING)


def done_html(title=_DONE_TITLE, hint=_CONTACT_HINT):
    """The panel the script reveals once a frame is registered: the recorded
    pack and note, the link to the label and the first-contact line."""
    return (
        '<section class="prepare-done" id="%s" aria-labelledby="%s-title" hidden>'
        '<h2 class="pair-step__title" id="%s-title">%s</h2>'
        '<p class="text-label"><span>%s</span> <span id="%s-pack"></span> '
        '<span id="%s-note"></span></p>'
        '<a class="prepare-done__link" id="%s" hidden>%s</a>'
        '<p class="prepare-contact"><span>%s</span> '
        '<span id="%s" data-contact="waiting">%s</span></p>'
        '<p class="text-label" id="%s-hint">%s</p></section>'
    ) % (
        DONE_ID, DONE_ID, DONE_ID, _t(title), _t(_DONE_PACK), DONE_ID, DONE_ID,
        LABEL_LINK_ID, _t(_LABEL_LINK), _t(_CONTACT_LABEL), CONTACT_ID,
        _t(_CONTACT_NOT_YET), CONTACT_ID, _t(hint))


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


def shell_html(view, steps, done, config, intent="", noscript=_NOSCRIPT):
    """The card that holds a flow: the notices, the steps, the status line,
    the finished panel and the technical details, mounted for the page
    script. `config` is `script_config(...)`; `intent` names the flow when it
    is not preparation and `noscript` is the notice shown with scripts blocked."""
    address_error = "" if view.address_set else address_error_html()
    intent_attr = ' data-intent="%s"' % _esc(intent) if intent else ""
    return (
        '<div class="pair-form pair-card reveal" id="%s" data-prepare="%s"%s>'
        '<div class="pair-card__main">%s%s%s<ol class="pair-steps">%s</ol>'
        '<p class="text-label" id="%s" role="status" aria-live="polite"></p>%s'
        '<details class="prepare-details"><summary>%s</summary>'
        '<pre class="prepare-log mono" id="%s"></pre></details>'
        "</div></div>"
    ) % (
        MOUNT_ID, _esc(config), intent_attr, noscript_html(noscript), address_error,
        ui_components.csrf_field(), steps, STATUS_ID, done, _t(_DETAILS), LOG_ID)


def _card_html(view):
    steps = "".join((
        step_html(STEP_TYPE, picker_html(
            view.releases, view.labels, view.packs, disabled=not view.address_set), True),
        step_html(STEP_PORT, port_step_html(), False),
        step_html(STEP_CHECK, _check_step(view), False)))
    return shell_html(view, steps, done_html(), script_config(view.urls))


def render(view):
    """The page body: the three steps and, below them, the prepared frames.
    With no flashable release there is nothing to step through, so the page
    says so and lists the frames already prepared."""
    if not any(view.releases.values()):
        return (
            '<p class="text-label">%s</p>' % _t(_NO_RELEASE)) + recent_html(view.recent)
    return _card_html(view) + recent_html(view.recent)
