# SPDX-License-Identifier: AGPL-3.0-only
"""The Calibrate the screen row of a frame's Console page and the one dialog behind it.

The row says whether the frame is calibrated (with its four hidden-pixel counts), draws
in the visible window of its hardware type, or has the calibration screen asked for or
on it, and offers one button. The dialog always holds the same stage as the calibration
step of Prepare a frame (`view_html`): the frame schematic, four number fields (left, top,
right, bottom) prefilled with the frame's margins or its type's window, and the photo
reader. The rulers are an optional part of it, in the status line at the top: Show the
rulers while they are not shown, Finish while they are asked for or on the frame. Save,
Show, Finish and Back to the type's window post to the routes of
`companion.console.calibration`. A type that draws on
the whole screen gets one sentence and no control.

Markup only. Security invariants:
- Every value written into the markup is escaped; the typed values of a refused
  save come back as text and are escaped like any other value.
- The page is rendered for an administrator only (the Fleet page is).
"""
import time
from typing import NamedTuple

from companion import device_scope, i18n, theme_preview
from companion.ui import modal as ui_modal, time as ui_time
from companion.ui.base import escape_html as _esc, escaped_message as _t
from server import device_config, frame_calibration as stored_window, frame_window, hardware

WINDOW_LABEL = i18n.msg("frame_calibration.window", "Calibrate the screen")
CALIBRATED = i18n.msg(
    "frame_calibration.calibrated",
    "Calibrated: left %d, top %d, right %d, bottom %d")
TYPE_WINDOW = i18n.msg(
    "frame_calibration.type_window", "Not calibrated: uses its type's window")
WHOLE_SCREEN = i18n.msg(
    "frame_calibration.whole_screen",
    "This frame type draws on the whole screen: there is no window to calibrate.")
RECALIBRATE = i18n.msg("frame_calibration.recalibrate", "Recalibrate…")
RECALIBRATE_ARIA = i18n.msg(
    "frame_calibration.recalibrate_aria", "Recalibrate the screen of %s")
CALIBRATE = i18n.msg("frame_calibration.calibrate", "Calibrate…")
CALIBRATE_ARIA = i18n.msg("frame_calibration.calibrate_aria", "Calibrate the screen of %s")
TITLE = i18n.msg("frame_calibration.title", "Calibrate the screen of “%s”")
SIDE_LABELS = {
    "left": i18n.msg("frame_calibration.left", "Left"),
    "top": i18n.msg("frame_calibration.top", "Top"),
    "right": i18n.msg("frame_calibration.right", "Right"),
    "bottom": i18n.msg("frame_calibration.bottom", "Bottom"),
}
HELPER = i18n.msg(
    "frame_calibration.helper",
    "Hidden pixels on each side, 0 to 200, read on the calibration screen.")
SAVE = i18n.msg("frame_calibration.save", "Save")
BACK_TO_TYPE = i18n.msg("frame_calibration.back_to_type", "Back to the type's window")
CANCEL = i18n.msg("frame_calibration.cancel", "Cancel")
REFUSAL_RANGE = i18n.msg(
    "frame_calibration.refusal_range", "%s: type a whole number from 0 to 200.")
REFUSAL_TOO_SMALL = i18n.msg(
    "frame_calibration.refusal_too_small",
    "The visible window would be smaller than half the screen: hide fewer pixels.")
REFUSAL_OUTSIDE = i18n.msg(
    "frame_calibration.refusal_outside", "The visible window would not fit on the screen.")

ACTION = stored_window.ACTION_CALIBRATION
ACTION_LABEL = i18n.msg("frame_calibration.action", "Frame calibration")
AUDIT_BEFORE = i18n.msg("frame_calibration.audit_before", "Before")
AUDIT_AFTER = i18n.msg("frame_calibration.audit_after", "After")
AUDIT_TYPE_WINDOW = i18n.msg("frame_calibration.audit_type_window", "Type's window")
AUDIT_VALUES = i18n.msg(
    "frame_calibration.audit_values", "Left %d, top %d, right %d, bottom %d")

SCREEN_REQUESTED = i18n.msg(
    "frame_calibration.screen_requested",
    "Rulers asked for: the frame shows them at its next wake.")
SCREEN_SHOWING = i18n.msg("frame_calibration.screen_showing", "Rulers on the frame, ends %s.")
SCREEN_OFF = i18n.msg(
    "frame_calibration.screen_off",
    "Rulers not shown. Showing them redraws the frame twice and they end by themselves "
    "after 30 minutes.")
SHOW_CONFIRM = i18n.msg("frame_calibration.show_confirm", "Show the rulers")
FINISH = i18n.msg("frame_calibration.finish", "Finish")

PHOTO_LABEL = i18n.msg("frame_calibration.photo", "Read from a photo")
PHOTO_HINT = i18n.msg(
    "frame_calibration.photo_hint",
    "Take the photo square on with the whole screen in view. It stays on this device and is "
    "never sent.")
PHOTO_CHOOSE = i18n.msg("frame_calibration.photo_choose", "Choose a photo…")
PHOTO_PROPOSED = i18n.msg(
    "frame_calibration.photo_proposed",
    "Proposed reading from the photo, an aid only: check each number against the rulers "
    "before saving.")
PHOTO_CHECK_SIDE = i18n.msg(
    "frame_calibration.photo_check_side",
    "Check this one on the rulers: the photo was hard to read on this side.")
PHOTO_MARKS = i18n.msg(
    "frame_calibration.photo_marks",
    "The four square marks were not found: show the calibration screen and photograph the "
    "whole screen.")
PHOTO_TILTED = i18n.msg(
    "frame_calibration.photo_tilted", "The photo is too slanted: take it square on.")
PHOTO_UNREADABLE = i18n.msg(
    "frame_calibration.photo_unreadable",
    "The rulers could not be read: type the numbers you see on them.")
PHOTO_FORMAT = i18n.msg(
    "frame_calibration.photo_format",
    "This photo format cannot be read here: choose a JPEG or PNG photo, or set the camera to "
    "JPEG.")
PHOTO_FAILED = i18n.msg(
    "frame_calibration.photo_failed",
    "The photo could not be opened: try another one, or type the numbers.")
# The attribute that marks a photo block and names the dialog whose fields it fills.
PHOTO_BLOCK_ATTR = "data-calibration-photo"
# Each message the photo reader shows, as the data attribute of the block that carries it
# in the page's language: the script holds no sentence of its own.
PHOTO_MESSAGES = (
    ("data-msg-proposed", PHOTO_PROPOSED),
    ("data-msg-check-side", PHOTO_CHECK_SIDE),
    ("data-msg-marks", PHOTO_MARKS),
    ("data-msg-tilted", PHOTO_TILTED),
    ("data-msg-unreadable", PHOTO_UNREADABLE),
    ("data-msg-format", PHOTO_FORMAT),
    ("data-msg-failed", PHOTO_FAILED),
)
# The kinds of photo the file chooser offers; the reader decodes only these.
PHOTO_ACCEPT = "image/jpeg,image/png"

PREVIEW_CAPTION = i18n.msg(
    "frame_calibration.preview", "A sample screen in this window (%d × %d pixels)")
PREVIEW_ALT = i18n.msg("frame_calibration.preview_alt", "A sample screen drawn in the window")

# The widest the sample screen is drawn in the dialog, in CSS pixels.
PREVIEW_MAX_WIDTH = 240

SIDES = frame_window.Margins._fields
MAX_COUNT = frame_window.MAX_MARGIN
SAVE_SUFFIX = "/calibration-save"
CLEAR_SUFFIX = "/calibration-clear"
START_SUFFIX = "/calibration-start"
FINISH_SUFFIX = "/calibration-finish"
ACTION_PREFIX = "/fleet/frames/"
# The key of a refusal that belongs to the window as a whole, not to one side.
WINDOW_KEY = frame_window.FIELD_WINDOW

_REFUSAL_BY_CODE = {
    frame_window.REASON_WINDOW_TOO_SMALL: REFUSAL_TOO_SMALL,
    frame_window.REASON_OUTSIDE_PANEL: REFUSAL_OUTSIDE,
    frame_window.REASON_NOT_LANDSCAPE: WHOLE_SCREEN,
}


class Form(NamedTuple):
    """A refused save to show again: the frame it was for, the text typed in each
    field and the message of each refused field (`WINDOW_KEY` for the whole window)."""

    frame_id: str
    values: dict
    errors: dict


def slug(frame_id):
    return frame_id.lower().replace("_", "-")


def dialog_id(frame_id):
    return "dlg-frame-window-%s" % slug(frame_id)


def profile_of(device):
    """The registry profile of the frame's type, or None for a type that is not known."""
    return hardware.REGISTRY.get(str(getattr(device, "hardware_type", "")))


def type_takes_window(hardware_type):
    """True when screens of this hardware type can be drawn inside a window."""
    profile = hardware.REGISTRY.get(str(hardware_type))
    return profile is not None and frame_window.takes_window(profile)


def takes_window(device):
    """True when the frame's type can be drawn inside a window."""
    return type_takes_window(getattr(device, "hardware_type", ""))


def refusal_texts(problems):
    """{field or WINDOW_KEY: message} for the (field, code) pairs of a refused save."""
    texts = {}
    for field, code in problems:
        if code == frame_window.REASON_RANGE and field in SIDES:
            texts[field] = i18n.t(REFUSAL_RANGE) % i18n.t(SIDE_LABELS[field])
        else:
            texts[WINDOW_KEY] = i18n.t(_REFUSAL_BY_CODE.get(code, REFUSAL_OUTSIDE))
    return texts


def _error_attrs(dialog, field, errors):
    if field not in errors:
        return ""
    return ' aria-invalid="true" aria-describedby="%s"' % _esc(ui_modal.error_id(dialog, field))


def fields_html(dialog, values, errors):
    """The four labelled number fields, the helper line and the refusal messages.
    `values` maps each side to the text shown in it; `errors` maps a refused side
    (or the window as a whole) to its message. The same builder serves any dialog or
    step that asks for the four counts: `dialog` makes every id unique on the page."""
    parts = []
    for side in SIDES:
        field_id = "%s-%s" % (dialog, side)
        error = (
            ui_modal.field_error_html(dialog, side, errors[side]) if side in errors else "")
        parts.append(
            '<div class="modal__field"><label for="%s">%s</label>'
            '<input type="number" inputmode="numeric" id="%s" name="%s" value="%s" '
            'min="0" max="%d" step="1" required autocomplete="off"%s>%s</div>' % (
                _esc(field_id), _t(SIDE_LABELS[side]), _esc(field_id), side,
                _esc(values.get(side, "")), frame_window.MAX_MARGIN,
                _error_attrs(dialog, side, errors), error))
    window_error = (
        ui_modal.field_error_html(dialog, WINDOW_KEY, errors[WINDOW_KEY])
        if WINDOW_KEY in errors else "")
    helper = '<p class="text-label">%s</p>' % _t(HELPER)
    return "".join(parts) + helper + window_error


def photo_html(dialog):
    """The photo block that fills the four fields of `dialog` from a picture the administrator
    chooses. It is `hidden` until the script that reads photos starts, so without script the
    four typed fields are all there is. The file input has no name, so no form can carry the
    photo; the messages the reader shows are data attributes in the page's language."""
    messages = "".join(
        ' %s="%s"' % (attribute, _esc(i18n.t(message))) for attribute, message in PHOTO_MESSAGES)
    input_id = "%s-photo" % dialog
    choose_id = "%s-photo-choose" % dialog
    return (
        '<div %s="%s"%s hidden><div class="modal__field">'
        '<label for="%s">%s</label>'
        '<p class="text-label">%s</p>'
        '<input type="file" id="%s" accept="%s" hidden data-photo-input>'
        '<button type="button" class="btn btn--secondary" id="%s" aria-controls="%s" '
        'data-photo-choose>%s</button>'
        '<p class="text-label" role="status" data-photo-status hidden></p></div></div>' % (
            PHOTO_BLOCK_ATTR, _esc(dialog), messages, _esc(choose_id), _t(PHOTO_LABEL),
            _t(PHOTO_HINT), _esc(input_id), PHOTO_ACCEPT, _esc(choose_id), _esc(input_id),
            _t(PHOTO_CHOOSE)))


def schematic_html():
    """A decorative picture of the frame: the visible window dashed inside the screen and the
    four sides named at its edges. It carries no number and is hidden from assistive
    technology; the labelled fields beside it say everything it shows."""
    tags = "".join(
        '<span class="calibration-schematic__tag calibration-schematic__tag--%s">%s</span>' % (
            side, _t(SIDE_LABELS[side])) for side in SIDES)
    return (
        '<div class="calibration-schematic" aria-hidden="true">'
        '<div class="calibration-schematic__screen"><span class="calibration-schematic__window">'
        '</span>%s</div></div>' % tags)


def view_html(dialog, values, errors, fields_id=""):
    """What the calibration step of Prepare a frame and the Console dialog both show to
    take the four counts: the frame schematic over the four number fields in a framed
    stage, then the photo block that can fill them. One builder, so the two cannot
    drift; `fields_id` (optional) names the element that holds the fields."""
    id_attr = ' id="%s"' % _esc(fields_id) if fields_id else ""
    return (
        '<div class="calibration-view"><div class="calibration-stage">%s'
        '<div class="calibration-fields"%s>%s</div></div>%s</div>' % (
            schematic_html(), id_attr, fields_html(dialog, values, errors),
            photo_html(dialog)))


def _shown_size(width, height):
    """The size the picture is drawn at in the dialog: at most PREVIEW_MAX_WIDTH wide, in
    the picture's own proportions, so the four fields below it stay on screen."""
    if width <= PREVIEW_MAX_WIDTH:
        return width, height
    return PREVIEW_MAX_WIDTH, max(1, round(height * PREVIEW_MAX_WIDTH / width))


def preview_html(device):
    """A sample screen drawn in the frame's current window, cut to the part its mat leaves
    visible, with the window's size in pixels. The picture is the frame preview of the
    frame itself (an administrator reaches every frame's); its address carries the
    content signature, so it changes with the margins. "" when the frame has no window
    or nothing can be drawn for it."""
    try:
        profile = device_scope.profile_for(device)
        window = profile.visible_window
        if window is None:
            return ""
        theme = device_config.load_device_config(device.state_dir)["theme"]
        state = theme_preview.FRAME_PREVIEW_STATE_DEPARTING
        size = theme_preview.FRAME_PREVIEW_SIZE_LARGE
        version = theme_preview.frame_preview_version(
            theme, state, size, profile=profile, state_dir=device.state_dir)
        width, height = _shown_size(*theme_preview.frame_preview_pixel_size(profile, size))
        path = "%s%s.png?state=%s&size=%s" % (
            theme_preview.FRAME_PREVIEW_ROUTE_PREFIX, theme, state, size)
        if version:
            path += "&v=%s" % version
        return (
            '<p><img src="%s" alt="%s" width="%d" height="%d"></p>'
            '<p class="text-label">%s</p>' % (
                _esc(device_scope.target_path(path, device)), _t(PREVIEW_ALT), width, height,
                _esc(i18n.t(PREVIEW_CAPTION) % (window.width, window.height))))
    except (KeyError, AttributeError, OSError, ValueError, TypeError):
        return ""


def prefill(device):
    """{side: text} the dialog opens with: the frame's margins, or its type's window."""
    margins = getattr(device, "margins", None)
    if margins is None:
        profile = profile_of(device)
        margins = frame_window.default_margins(profile) if profile is not None else None
    if margins is None:
        return {}
    return {side: str(value) for side, value in zip(SIDES, margins)}


def mode_of(row):
    """The `stored_window.CalibrationMode` a Fleet row carries; off when it carries none."""
    state = getattr(row, "calibration", "") or stored_window.MODE_OFF
    if state not in (stored_window.MODE_REQUESTED, stored_window.MODE_SHOWING):
        state = stored_window.MODE_OFF
    until = getattr(row, "calibration_until", None)
    return stored_window.CalibrationMode(
        state, until if state != stored_window.MODE_OFF else None)


def _screen_sentence(mode, now):
    """Where the calibration screen stands while it is asked for or on the frame; "" when
    it is not."""
    if mode.state == stored_window.MODE_REQUESTED:
        return i18n.t(SCREEN_REQUESTED)
    if mode.state == stored_window.MODE_SHOWING:
        remaining = max(0, int(mode.until or 0) - now)
        return i18n.t(SCREEN_SHOWING) % ui_time.relative_future_text(remaining)
    return ""


def _status(device, mode, now):
    """(state word, sentence) of the row. The word says calibrated, type's window or whole
    screen; the sentence says where the calibration screen stands while it is active."""
    if not takes_window(device):
        return "whole", i18n.t(WHOLE_SCREEN)
    margins = getattr(device, "margins", None)
    word = "type" if margins is None else "calibrated"
    sentence = _screen_sentence(mode, now)
    if sentence:
        return word, sentence
    if margins is None:
        return word, i18n.t(TYPE_WINDOW)
    return word, i18n.t(CALIBRATED) % tuple(margins)


def row_html(device, name, mode=None, now=None):
    """The Calibrate the screen row of one frame: a label over its sentence and, for a type
    that takes a window, the button that opens the dialog. `mode` is the frame's
    `stored_window.CalibrationMode` (off when omitted). "" for a type that is not known."""
    if profile_of(device) is None:
        return ""
    mode = mode if mode is not None else stored_window.CalibrationMode(
        stored_window.MODE_OFF, None)
    now = int(time.time()) if now is None else now
    state, sentence = _status(device, mode, now)
    button = ""
    attrs = ' data-frame-window="%s"' % state
    if state != "whole":
        attrs += ' data-frame-calibration="%s"' % _esc(mode.state)
        recalibrate = state == "calibrated" and mode.state == stored_window.MODE_OFF
        button = ui_modal.trigger_html(
            dialog_id(device.id), _t(RECALIBRATE if recalibrate else CALIBRATE), "fleet-option__button",
            i18n.t(RECALIBRATE_ARIA if recalibrate else CALIBRATE_ARIA) % name)
    return (
        '<li class="row fleet-option"%s><div class="row__main">'
        '<span class="row__text"><span class="row__label">%s</span>'
        '<span class="row__detail">%s</span></span></div>%s</li>' % (
            attrs, _t(WINDOW_LABEL), _esc(sentence), button))


def _secondary_submit(action, label):
    """A further submit of the dialog's form that posts elsewhere and skips the browser's
    field checks."""
    return (
        '<button type="submit" class="btn btn--secondary" formnovalidate '
        'formaction="%s">%s</button>' % (_esc(action), _t(label)))


def _extra_actions_html(*buttons):
    """The dialog's further submits in a row of their own under the main pair; "" when
    there are none."""
    buttons = "".join(buttons)
    return '<div class="calibration-extra">%s</div>' % buttons if buttons else ""


def _back_to_type_html(device):
    """The submit that clears the margins; "" for a frame that has none."""
    if getattr(device, "margins", None) is None:
        return ""
    return _secondary_submit(ACTION_PREFIX + device.id + CLEAR_SUFFIX, BACK_TO_TYPE)


def _banner_html(device, mode, now):
    """The status line over the stage and the button that goes with it. Rulers not shown:
    the line says what showing them costs and the button asks for them. Rulers asked for or
    on the frame: the line says where they stand and the button ends them. Both buttons
    post without the browser's field checks and do not save the numbers."""
    if mode.state == stored_window.MODE_OFF:
        sentence, waiting = i18n.t(SCREEN_OFF), ""
        button = _secondary_submit(ACTION_PREFIX + device.id + START_SUFFIX, SHOW_CONFIRM)
    else:
        sentence = _screen_sentence(mode, now)
        waiting = " data-waiting" if mode.state == stored_window.MODE_REQUESTED else ""
        button = _secondary_submit(ACTION_PREFIX + device.id + FINISH_SUFFIX, FINISH)
    return (
        '<div class="calibration-banner"><p class="text-label calibration-status" '
        'role="status"%s>%s</p>%s</div>' % (waiting, _esc(sentence), button))


def dialog_html(device, name, csrf, form=None, mode=None, now=None):
    """The one calibration dialog: the status line with the rulers button, the stage with
    its four fields and the photo block, over a sample of the window. `mode` is the frame's
    calibration mode (off when omitted). `form` is the `Form` of a refused save for this
    frame: the dialog then opens with the typed values and the messages."""
    if profile_of(device) is None or not takes_window(device):
        return ""
    mode = mode if mode is not None else stored_window.CalibrationMode(
        stored_window.MODE_OFF, None)
    now = int(time.time()) if now is None else now
    shown = form if form is not None and form.frame_id == device.id else None
    values = shown.values if shown else prefill(device)
    errors = shown.errors if shown else {}
    dialog = dialog_id(device.id)
    return ui_modal.dialog_html(
        dialog, i18n.t(TITLE) % name, ACTION_PREFIX + device.id + SAVE_SUFFIX, csrf,
        _banner_html(device, mode, now) + view_html(dialog, values, errors)
        + preview_html(device),
        i18n.t(SAVE), i18n.t(CANCEL), "/fleet?frame=%s" % device.id,
        open_=shown is not None, variant="compact",
        extra_action_html=_extra_actions_html(_back_to_type_html(device)))
