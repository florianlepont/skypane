# SPDX-License-Identifier: AGPL-3.0-only
"""Admin console routes behind the calibration dialog of a frame: save the four
hidden-pixel counts, or go back to the window of the frame's type; and the two that ask for
the calibration screen on a frame and end it.

Security invariants:
- Both routes are admin-only and carry a CSRF token.
- The frame id in the path is shape-checked before any lookup, and only a registered
  frame of a type that takes a window is ever changed.
- A request carries only the four count fields and the anti-forgery field; any other or
  repeated field refuses the whole request and nothing is written. Start and finish are
  posted by the dialog's form, which holds the four fields, and ignore them: the numbers
  are never stored by them.
- The calibration screen is never asked for on a frame the poll holds (display off, quiet
  hours, empty battery): it would not be woken for it, so nothing is stored.
- Nor on a frame that shows photos: nothing would draw the screen on it, and the record
  would cap its sleep, so nothing is stored.
- Each count is read as a plain decimal integer and the four are validated together
  by the one resolver before anything is stored; the stored change and its audit line
  are written in one transaction.
"""
import time

from companion import audit, i18n, route_types
from companion.console import flash as console_flash
from companion.console import lifecycle as console_lifecycle
from companion.console import profile as console_profile
from companion.pages import frame_calibration as page
from server import device_dirs, fleet_db, frame_calibration, frame_profile, frame_window, poll_cycle

FLEET_PATH = "/fleet"
FLASH_SAVED = "calibration.saved"
FLASH_CLEARED = "calibration.cleared"
FLASH_WHOLE_SCREEN = "calibration.whole_screen"
FLASH_REFUSED = "calibration.refused"
FLASH_STARTED = "calibration.started"
FLASH_FINISHED = "calibration.finished"
FLASH_REFUSED_PHOTO = "calibration.refused_photo"
# The hold the poll would put the frame in (poll_cycle.peek_hold) and the refusal it earns.
_HOLD_REFUSALS = {
    "display_off": "calibration.refused_off",
    "quiet_hours": "calibration.refused_quiet",
    "battery_empty": "calibration.refused_battery",
}

# The fields a request may carry, besides the anti-forgery token (the name of the field
# `companion.routes` reads; this module cannot import that one).
_FIELDS = frozenset(page.SIDES)
CSRF_FIELD = "csrf_token"
_MAX_DIGITS = 6

console_flash.register_flash(
    FLASH_SAVED, "success",
    i18n.msg("frame_calibration.saved_title", "Screen window saved"),
    i18n.msg(
        "frame_calibration.saved",
        "Screen window of {frame} saved. The frame uses it from its next screen."))
console_flash.register_flash(
    FLASH_CLEARED, "success",
    i18n.msg("frame_calibration.cleared_title", "Back to the type's window"),
    i18n.msg("frame_calibration.cleared", "{frame} uses the window of its type again."))
console_flash.register_flash(
    FLASH_WHOLE_SCREEN, "error",
    i18n.msg("frame_calibration.whole_screen_title", "Nothing to calibrate"),
    page.WHOLE_SCREEN)
console_flash.register_flash(
    FLASH_REFUSED, "error",
    i18n.msg("frame_calibration.refused_title", "Screen window not changed"),
    i18n.msg(
        "frame_calibration.refused_request",
        "The request was not understood. Nothing was changed."))
console_flash.register_flash(
    FLASH_STARTED, "success",
    i18n.msg("frame_calibration.started_title", "Calibration screen asked for"),
    i18n.msg(
        "frame_calibration.started",
        "{frame} shows the calibration screen at its next wake."))
console_flash.register_flash(
    FLASH_FINISHED, "success",
    i18n.msg("frame_calibration.finished_title", "Calibration screen finished"),
    i18n.msg(
        "frame_calibration.finished",
        "{frame} goes back to its normal screen within a minute."))
_REFUSED_SCREEN_TITLE = i18n.msg(
    "frame_calibration.refused_screen_title", "Calibration screen not shown")
console_flash.register_flash(
    "calibration.refused_off", "error", _REFUSED_SCREEN_TITLE,
    i18n.msg(
        "frame_calibration.refused_off",
        "The frame is switched off: switch it on to show the calibration screen."))
console_flash.register_flash(
    "calibration.refused_quiet", "error", _REFUSED_SCREEN_TITLE,
    i18n.msg(
        "frame_calibration.refused_quiet", "The frame is in quiet hours: try again after them."))
console_flash.register_flash(
    "calibration.refused_battery", "error", _REFUSED_SCREEN_TITLE,
    i18n.msg(
        "frame_calibration.refused_battery", "The frame's battery is empty: charge it first."))
console_flash.register_flash(
    FLASH_REFUSED_PHOTO, "error", _REFUSED_SCREEN_TITLE,
    i18n.msg(
        "frame_calibration.refused_photo",
        "This frame shows photos: its screen cannot be calibrated for now."))


def _frame_path(device_id):
    return "%s?frame=%s" % (FLEET_PATH, device_id)


def _not_found(h):
    return h.redirect(
        FLEET_PATH, set_cookie=console_lifecycle._back(console_lifecycle.FLASH_NOT_FOUND))


def _request_is_closed(h, allowed):
    """True when the form holds only `allowed` fields (and the token) and no field twice."""
    form = h.read_form()
    return (
        not h.form_has_repeated_names()
        and set(form) <= set(allowed) | {CSRF_FIELD})


def _parse_count(text):
    """The integer `text` writes as plain decimal digits (a leading minus allowed), or
    None for anything else."""
    text = text.strip()
    digits = text[1:] if text.startswith("-") else text
    if not (digits.isascii() and digits.isdigit()) or len(digits) > _MAX_DIGITS:
        return None
    return int(text)


def _read_counts(form):
    """(values as typed, margins or None, {field: message}) for the four fields: a field
    that is missing, not a whole number or outside 0 to 200 is refused by name."""
    values = {side: str(form.get(side, "")) for side in page.SIDES}
    problems = []
    numbers = []
    for side in page.SIDES:
        number = _parse_count(values[side])
        if number is None or not 0 <= number <= frame_window.MAX_MARGIN:
            problems.append((side, frame_window.REASON_RANGE))
        numbers.append(number)
    if problems:
        return values, None, page.refusal_texts(problems)
    return values, frame_window.Margins(*numbers), {}


def _registered_frame(conn, device_id):
    """The fleet row of a well-formed id that names a registered frame, else None."""
    if not device_dirs.DEVICE_ID_RE.match(device_id):
        return None
    return fleet_db.get_device(conn, device_id)


def _refused_page(h, device_id, values, errors):
    from companion.console import pairing as console_pairing
    return console_pairing._render(
        h, status=400, query={"frame": [device_id]},
        calibration=page.Form(device_id, values, errors))


def _flash(h, key, device_id, label=None, reopen=False):
    """Back to the frame's page with the message queued. `reopen` names the calibration
    dialog in the address so it opens again: the rulers cycle (show, read, finish) stays
    inside it instead of closing it after each button."""
    params = {} if label is None else {"frame": label}
    target = _frame_path(device_id)
    if reopen:
        target += "#" + page.dialog_id(device_id)
    return h.redirect(target, set_cookie=console_flash.queue_flash(key, **params))


def handle_save(h, m):
    device_id = m.captured
    if not _request_is_closed(h, _FIELDS):
        return h.redirect(
            FLEET_PATH, set_cookie=console_flash.queue_flash(FLASH_REFUSED))
    conn = fleet_db.connect(h.args.state_dir)
    try:
        row = _registered_frame(conn, device_id)
        if row is None:
            return _not_found(h)
        if not page.type_takes_window(row["hardware_type"]):
            return _flash(h, FLASH_WHOLE_SCREEN, device_id)
        values, margins, errors = _read_counts(h.read_form())
        if margins is not None:
            try:
                frame_calibration.save_margins(
                    conn, audit.actor_for(h), str(row["mac"]), margins)
                # The numbers are read, so the rulers have done their job: the frame
                # draws its usual screen at its next wake.
                frame_calibration.finish_calibration(conn, str(row["mac"]))
            except frame_calibration.MarginsRefused as refused:
                errors = page.refusal_texts(refused.problems)
        label = console_lifecycle._frame_label(row)
    finally:
        conn.close()
    if errors:
        return _refused_page(h, device_id, values, errors)
    return _flash(h, FLASH_SAVED, device_id, label)


def handle_clear(h, m):
    device_id = m.captured
    if not _request_is_closed(h, _FIELDS):
        return h.redirect(
            FLEET_PATH, set_cookie=console_flash.queue_flash(FLASH_REFUSED))
    conn = fleet_db.connect(h.args.state_dir)
    try:
        row = _registered_frame(conn, device_id)
        if row is None:
            return _not_found(h)
        if not page.type_takes_window(row["hardware_type"]):
            return _flash(h, FLASH_WHOLE_SCREEN, device_id)
        mac = str(row["mac"])
        if frame_calibration.margins_for(conn, mac) is not None:
            frame_calibration.save_margins(conn, audit.actor_for(h), mac, None)
        label = console_lifecycle._frame_label(row)
    finally:
        conn.close()
    return _flash(h, FLASH_CLEARED, device_id, label)


def _hold_refusal(root, row):
    """The flash key that refuses the screen for a frame the poll holds right now, or
    None when it would be woken for it. A frame whose directory cannot be resolved gets
    the plain refusal: nothing is stored for it."""
    try:
        state_dir = device_dirs.resolve_state_dir(root, str(row["state_path"]))
    except ValueError:
        return FLASH_REFUSED
    return _HOLD_REFUSALS.get(poll_cycle.peek_hold(state_dir))


def _photo_refusal(root, conn, row):
    """FLASH_REFUSED_PHOTO for a frame that shows photos, else None."""
    profile = frame_profile.profile_of(conn, str(row["mac"]))
    if console_profile.shows_photos(profile, root, str(row["state_path"])):
        return FLASH_REFUSED_PHOTO
    return None


def handle_start(h, m):
    device_id = m.captured
    if not _request_is_closed(h, _FIELDS):
        return h.redirect(
            FLEET_PATH, set_cookie=console_flash.queue_flash(FLASH_REFUSED))
    conn = fleet_db.connect(h.args.state_dir)
    try:
        row = _registered_frame(conn, device_id)
        if row is None:
            return _not_found(h)
        if not page.type_takes_window(row["hardware_type"]):
            return _flash(h, FLASH_WHOLE_SCREEN, device_id)
        refusal = _photo_refusal(h.args.state_dir, conn, row) or _hold_refusal(
            h.args.state_dir, row)
        if refusal is not None:
            return _flash(h, refusal, device_id, reopen=True)
        started = frame_calibration.start_calibration(conn, str(row["mac"]), int(time.time()))
        label = console_lifecycle._frame_label(row)
    finally:
        conn.close()
    if not started:
        return _flash(h, FLASH_WHOLE_SCREEN, device_id)
    return _flash(h, FLASH_STARTED, device_id, label, reopen=True)


def handle_finish(h, m):
    device_id = m.captured
    if not _request_is_closed(h, _FIELDS):
        return h.redirect(
            FLEET_PATH, set_cookie=console_flash.queue_flash(FLASH_REFUSED))
    conn = fleet_db.connect(h.args.state_dir)
    try:
        row = _registered_frame(conn, device_id)
        if row is None:
            return _not_found(h)
        if not page.type_takes_window(row["hardware_type"]):
            return _flash(h, FLASH_WHOLE_SCREEN, device_id)
        frame_calibration.finish_calibration(conn, str(row["mac"]))
        label = console_lifecycle._frame_label(row)
    finally:
        conn.close()
    return _flash(h, FLASH_FINISHED, device_id, label, reopen=True)


ROUTES = (
    route_types.Route(
        "POST", route_types.PrefixSuffix(page.ACTION_PREFIX, page.SAVE_SUFFIX),
        handle_save, route_types.ADMIN_ONLY, csrf=True),
    route_types.Route(
        "POST", route_types.PrefixSuffix(page.ACTION_PREFIX, page.CLEAR_SUFFIX),
        handle_clear, route_types.ADMIN_ONLY, csrf=True),
    route_types.Route(
        "POST", route_types.PrefixSuffix(page.ACTION_PREFIX, page.START_SUFFIX),
        handle_start, route_types.ADMIN_ONLY, csrf=True),
    route_types.Route(
        "POST", route_types.PrefixSuffix(page.ACTION_PREFIX, page.FINISH_SUFFIX),
        handle_finish, route_types.ADMIN_ONLY, csrf=True),
)
