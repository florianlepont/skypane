# SPDX-License-Identifier: AGPL-3.0-only
"""The Screen window row of a frame's Console page and the dialog that changes it.

The row says whether the frame is calibrated (with its four hidden-pixel counts) or
draws in the visible window of its hardware type, and offers one Change button. The
dialog holds four number fields (left, top, right, bottom) prefilled with the frame's
margins, or with its type's window when it has none; saving posts to the routes of
`companion.console.calibration`. A type that draws on the whole screen gets one
sentence and no control.

Markup only. Security invariants:
- Every value written into the markup is escaped; the typed values of a refused
  save come back as text and are escaped like any other value.
- The page is rendered for an administrator only (the Fleet page is).
"""
from typing import NamedTuple

from companion import i18n
from companion.ui import modal as ui_modal
from companion.ui.base import escape_html as _esc, escaped_message as _t
from server import frame_calibration as stored_window, frame_window, hardware

WINDOW_LABEL = i18n.msg("frame_calibration.window", "Screen window")
CALIBRATED = i18n.msg(
    "frame_calibration.calibrated",
    "Calibrated: hidden pixels left %d, top %d, right %d, bottom %d.")
TYPE_WINDOW = i18n.msg(
    "frame_calibration.type_window",
    "Not calibrated: uses the visible window of its frame type.")
WHOLE_SCREEN = i18n.msg(
    "frame_calibration.whole_screen",
    "This frame type draws on the whole screen: there is no window to calibrate.")
CHANGE = i18n.msg("frame_calibration.change", "Change…")
CHANGE_ARIA = i18n.msg("frame_calibration.change_aria", "Change the screen window of %s")
TITLE = i18n.msg("frame_calibration.title", "Screen window of “%s”")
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

SIDES = frame_window.Margins._fields
MAX_COUNT = frame_window.MAX_MARGIN
SAVE_SUFFIX = "/calibration-save"
CLEAR_SUFFIX = "/calibration-clear"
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


def prefill(device):
    """{side: text} the dialog opens with: the frame's margins, or its type's window."""
    margins = getattr(device, "margins", None)
    if margins is None:
        profile = profile_of(device)
        margins = frame_window.default_margins(profile) if profile is not None else None
    if margins is None:
        return {}
    return {side: str(value) for side, value in zip(SIDES, margins)}


def _status(device):
    """(state word, sentence) of the row: calibrated, type's window or whole screen."""
    if not takes_window(device):
        return "whole", i18n.t(WHOLE_SCREEN)
    margins = getattr(device, "margins", None)
    if margins is None:
        return "type", i18n.t(TYPE_WINDOW)
    return "calibrated", i18n.t(CALIBRATED) % tuple(margins)


def row_html(device, name):
    """The Screen window row of one frame: a label over its sentence and, for a type
    that takes a window, the Change button that opens the dialog. "" for a type that
    is not known."""
    if profile_of(device) is None:
        return ""
    state, sentence = _status(device)
    button = ""
    if state != "whole":
        button = ui_modal.trigger_html(
            dialog_id(device.id), _t(CHANGE), "fleet-option__button",
            i18n.t(CHANGE_ARIA) % name)
    return (
        '<li class="row fleet-option" data-frame-window="%s"><div class="row__main">'
        '<span class="row__text"><span class="row__label">%s</span>'
        '<span class="row__detail">%s</span></span></div>%s</li>' % (
            state, _t(WINDOW_LABEL), _esc(sentence), button))


def _back_to_type_html(device):
    """The second submit of the dialog's form, which clears the margins; shown only
    for a frame that has some. It skips the browser's field checks."""
    if getattr(device, "margins", None) is None:
        return ""
    return (
        '<button type="submit" class="btn btn--secondary" formnovalidate '
        'formaction="%s">%s</button>' % (
            _esc(ACTION_PREFIX + device.id + CLEAR_SUFFIX), _t(BACK_TO_TYPE)))


def dialog_html(device, name, csrf, form=None):
    """The Change dialog. `form` is the `Form` of a refused save for this frame: the
    dialog then opens with the typed values and the messages."""
    if profile_of(device) is None or not takes_window(device):
        return ""
    shown = form if form is not None and form.frame_id == device.id else None
    values = shown.values if shown else prefill(device)
    errors = shown.errors if shown else {}
    dialog = dialog_id(device.id)
    return ui_modal.dialog_html(
        dialog, i18n.t(TITLE) % name, ACTION_PREFIX + device.id + SAVE_SUFFIX, csrf,
        fields_html(dialog, values, errors), i18n.t(SAVE), i18n.t(CANCEL),
        "/fleet?frame=%s" % device.id, open_=shown is not None, variant="compact",
        extra_action_html=_back_to_type_html(device))
