# SPDX-License-Identifier: AGPL-3.0-only
"""The Prepare a frame page: markup only.

An administrator chooses a hardware type and a published release, plugs a
blank frame in, chooses its USB port and prepares it; the page script does
everything else in the browser. Nothing is typed on this page: the frame's
address is read from the chip and shown, and the address every frame calls
is server configuration that is never rendered here.

The markup carries no secret, MAC address or hash. The script receives its
addresses and wording as one JSON attribute on the mount element.
"""
import json

from companion import i18n
from companion.ui import components as ui_components
from companion.ui.base import escape_html as _esc
from companion.ui.base import escaped_message as _t

PREPARE_ROUTE = "/fleet/prepare"
MOUNT_ID = "prepare"
TYPE_ID = "prepare-type"
RELEASE_ID = "prepare-release"
CONNECT_ID = "prepare-connect"
ADDRESS_ID = "prepare-address"
GO_ID = "prepare-go"
ALERT_ID = "prepare-alert"
STATUS_ID = "prepare-status"
LOG_ID = "prepare-log"

TITLE = i18n.msg("admin_prepare.title", "Prepare a frame")
PURPOSE = i18n.msg(
    "admin_prepare.purpose",
    "Write a published release to a new frame over USB, then register it.")
_TYPE_LABEL = i18n.msg("admin_prepare.type_label", "Hardware type")
_RELEASE_LABEL = i18n.msg("admin_prepare.release_label", "Release")
_NO_RELEASE = i18n.msg(
    "admin_prepare.no_release", "No release can be flashed yet.")
_CONNECT = i18n.msg("admin_prepare.connect", "Choose the USB port")
_ADDRESS_LABEL = i18n.msg("admin_prepare.address_label", "Address read from the chip")
_PREPARE = i18n.msg("admin_prepare.prepare", "Prepare this frame")
_DETAILS = i18n.msg("admin_prepare.details", "Technical details")
_NOSCRIPT = i18n.msg(
    "admin_prepare.noscript", "Preparing a frame needs JavaScript in this browser.")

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
}


def _script_config(urls):
    """The JSON the script reads from the mount element: the route addresses
    and the wording in the visitor's language."""
    config = dict(urls)
    config["texts"] = {key: i18n.t(message) for key, message in _SCRIPT_TEXTS.items()}
    return json.dumps(config, separators=(",", ":"))


def _options(releases, first_type):
    """One `<option>` per flashable release; the ones of other types start
    hidden and the script shows them when their type is chosen."""
    out = []
    for hardware_type, items in releases.items():
        for item in items:
            hidden = "" if hardware_type == first_type else " hidden disabled"
            out.append('<option value="%s" data-type="%s"%s>%s</option>' % (
                _esc(item["version"]), _esc(hardware_type), hidden, _esc(item["version"])))
    return "".join(out)


def _type_options(releases, labels):
    return "".join(
        '<option value="%s">%s</option>' % (_esc(key), _esc(labels[key]))
        for key in releases)


def _field(field_id, label, control):
    return (
        '<div class="modal__field"><label for="%s">%s</label>%s</div>'
        % (field_id, _t(label), control))


def render(releases, labels, urls):
    """The page body. `releases` maps each hardware type that can be flashed
    to its releases, `labels` maps a type to its name and `urls` carries the
    addresses the script calls."""
    flashable = {key: items for key, items in releases.items() if items}
    if not flashable:
        return '<p class="text-label">%s</p>' % _t(_NO_RELEASE)
    first_type = next(iter(flashable))
    controls = (
        _field(TYPE_ID, _TYPE_LABEL, '<select id="%s">%s</select>' % (
            TYPE_ID, _type_options(flashable, labels)))
        + _field(RELEASE_ID, _RELEASE_LABEL, '<select id="%s">%s</select>' % (
            RELEASE_ID, _options(flashable, first_type))))
    connect = ui_components.button_html(
        i18n.t(_CONNECT), "secondary", attrs=' id="%s" disabled' % CONNECT_ID)
    prepare = ui_components.button_html(
        i18n.t(_PREPARE), "primary", attrs=' id="%s" disabled' % GO_ID)
    address = (
        '<div class="modal__field" id="%s-row" hidden>'
        '<span id="%s-label">%s</span>'
        '<output id="%s" class="prepare-address mono" aria-labelledby="%s-label"></output>'
        "</div>") % (ADDRESS_ID, ADDRESS_ID, _t(_ADDRESS_LABEL), ADDRESS_ID, ADDRESS_ID)
    return (
        '<div class="pair-form pair-card reveal" id="%s" data-prepare="%s">'
        '<div class="pair-card__main">'
        '<noscript><p class="field-error">%s</p></noscript>%s%s'
        '<div class="pair-form__actions">%s</div>%s'
        '<div class="pair-alert" id="%s" role="alert" hidden></div>'
        '<div class="pair-form__actions">%s</div>'
        '<p class="text-label" id="%s" role="status" aria-live="polite"></p>'
        '<details class="prepare-details"><summary>%s</summary>'
        '<pre class="prepare-log mono" id="%s"></pre></details>'
        "</div></div>"
    ) % (
        MOUNT_ID, _esc(_script_config(urls)), _t(_NOSCRIPT),
        ui_components.csrf_field(), controls, connect, address,
        ALERT_ID, prepare, STATUS_ID, _t(_DETAILS), LOG_ID)
