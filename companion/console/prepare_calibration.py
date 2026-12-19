# SPDX-License-Identifier: AGPL-3.0-only
"""Admin console routes the preparation page uses to calibrate the frame it just prepared:
read the frame's screen-window and calibration-screen state, ask for the calibration
screen, end it, and save the four hidden-pixel counts. The frame is named only by the
label id printed on it; its address is found on the server and never leaves it.

Security invariants:
- Every route is administrator-only and the POST carries the anti-forgery token. A plain
  user and an anonymous caller never reach a handler.
- No answer carries the frame's address, its secret or any hash, or its pending id:
  every answer is built from a fixed set of keys.
- The POST reads a fixed list of field names and refuses any other or repeated name
  before a value is looked at; the four counts are allowed for a save only.
- Every refusal is a fixed answer with a closed code and writes nothing.
- The calibration screen is never asked for on a frame that shows photos: nothing
  would draw it there, and the record would cap the frame's sleep.
- Refused attempts are counted per session and overall, apart from the preparation
  routes' own counts; a locked caller is answered 429 before the database is opened.
- A save stores the counts, writes one audit line with the old and the new counts and
  ends the calibration screen in one transaction.
"""
import time

from companion import audit, route_types
from companion.console import prepare
from companion.console import profile as console_profile
from server import (
    device_dirs, fleet_db, fleet_ops, frame_calibration, frame_profile, frame_window, hardware,
    poll_cycle)

CALIBRATION_PATH = prepare.PREPARE_PATH + "/calibration"
CALIBRATION_PREFIX = CALIBRATION_PATH + "/"

ACTION_START = "start"
ACTION_FINISH = "finish"
ACTION_SAVE = "save"
_ACTIONS = (ACTION_START, ACTION_FINISH, ACTION_SAVE)
SIDES = ("left", "top", "right", "bottom")
REQUIRED = frozenset({"label_id", "action"})
FIELDS = REQUIRED | frozenset(SIDES) | {prepare.CSRF_FIELD}

THROTTLE = prepare.RefusalThrottle(
    prepare.SESSION_LIMIT, prepare.SESSION_LOCKOUT_S,
    prepare.GLOBAL_LIMIT, prepare.GLOBAL_LOCKOUT_S)

_UNKNOWN_FRAME = {"error": "unknown_frame"}
_UNAVAILABLE = {"error": "unavailable"}
_WHOLE_SCREEN = {"error": "whole_screen"}
_SHOWS_PHOTOS = {"error": "held_photo"}
# The hold the poll would put the frame in (poll_cycle.peek_hold) and the code it earns.
_HOLD_CODES = {
    "display_off": "held_off",
    "quiet_hours": "held_quiet",
    "battery_empty": "held_battery",
}
_MAX_DIGITS = 6


class _Frame:
    """The frame a label id names, as the routes need it: its address (server side
    only), its hardware profile and, once registered, the name of its state directory."""

    def __init__(self, mac, profile, state_path):
        self.mac = mac
        self.profile = profile
        self.state_path = state_path

    def takes_window(self):
        return self.profile is not None and frame_window.takes_window(self.profile)


def _find(conn, label):
    """The frame a label id points to, or None."""
    record = fleet_ops.prepared_record(conn, label)
    if record is None:
        return None
    device = fleet_db.get_device_by_mac(conn, record.mac)
    row = device if device is not None else fleet_db.get_pending_by_mac(conn, record.mac)
    if row is None:
        return None
    state_path = None if device is None else str(device["state_path"])
    return _Frame(record.mac, hardware.REGISTRY.get(str(row["hardware_type"])), state_path)


def _as_list(margins):
    return None if margins is None else list(margins)


def _mode_payload(conn, frame, now):
    mode = frame_calibration.calibration_mode(conn, frame.mac, now)
    return {"mode": mode.state, "until": mode.until}


def _state_payload(conn, frame, now):
    if not frame.takes_window():
        return {
            "takes_window": False, "mode": frame_calibration.MODE_OFF, "until": None,
            "margins": None, "type_margins": None}
    return {
        "takes_window": True, **_mode_payload(conn, frame, now),
        "margins": _as_list(frame_calibration.margins_for(conn, frame.mac)),
        "type_margins": _as_list(frame_window.default_margins(frame.profile))}


def _state_answer(h, label):
    now = int(time.time())

    def read(conn):
        frame = _find(conn, label)
        return None if frame is None else _state_payload(conn, frame, now)

    payload = prepare.in_fleet(h, read)
    if payload is None:
        return prepare.Answer(404, _UNKNOWN_FRAME, True)
    return prepare.Answer(200, payload)


def _read_form(h):
    """(label id, action, form), or None for a request that is not well formed."""
    form = None if h.form_has_repeated_names() else prepare.read_fields(h, REQUIRED, FIELDS)
    label = None if form is None else prepare.label_id(form["label_id"])
    action = None if form is None else form["action"]
    if label is None or action not in _ACTIONS:
        return None
    if action != ACTION_SAVE and set(form) - REQUIRED - {prepare.CSRF_FIELD}:
        return None
    return label, action, form


def _hold_code(h, frame):
    """The code that refuses the screen for a registered frame the poll holds right now,
    or None. A pending frame has no state directory and is never held."""
    if frame.state_path is None:
        return None
    state_dir = device_dirs.resolve_state_dir(h.args.state_dir, frame.state_path)
    return _HOLD_CODES.get(poll_cycle.peek_hold(state_dir))


def _start(conn, h, frame, now):
    if not frame.takes_window():
        return prepare.Answer(409, _WHOLE_SCREEN, True)
    if console_profile.shows_photos(
            frame_profile.profile_of(conn, frame.mac), h.args.state_dir, frame.state_path):
        return prepare.Answer(409, _SHOWS_PHOTOS, True)
    try:
        held = _hold_code(h, frame)
    except ValueError:
        return prepare.Answer(503, _UNAVAILABLE)
    if held is not None:
        return prepare.Answer(409, {"error": held}, True)
    if not frame_calibration.start_calibration(conn, frame.mac, now):
        return prepare.Answer(409, _WHOLE_SCREEN, True)
    return prepare.Answer(200, _mode_payload(conn, frame, now))


def _finish(conn, frame, now):
    frame_calibration.finish_calibration(conn, frame.mac)
    return prepare.Answer(200, _mode_payload(conn, frame, now))


def _count(text):
    """The integer `text` writes as plain decimal digits, or None."""
    text = text.strip()
    if not (text.isascii() and text.isdigit()) or len(text) > _MAX_DIGITS:
        return None
    return int(text)


def _fields_refused(problems):
    return prepare.Answer(
        400, {"error": "invalid_fields", "fields": dict(problems)}, True)


def _save(conn, h, frame, form):
    if not frame.takes_window():
        return prepare.Answer(409, _WHOLE_SCREEN, True)
    counts = {side: _count(form.get(side, "")) for side in SIDES}
    unread = [(side, frame_window.REASON_RANGE) for side, n in counts.items() if n is None]
    if unread:
        return _fields_refused(unread)
    margins = frame_window.Margins(*(counts[side] for side in SIDES))
    try:
        with fleet_db.transaction(conn):
            frame_calibration.save_margins(conn, audit.actor_for(h), frame.mac, margins)
            frame_calibration.finish_calibration(conn, frame.mac)
    except frame_calibration.MarginsRefused as refused:
        return _fields_refused(refused.problems)
    return prepare.Answer(200, {
        "margins": _as_list(frame_calibration.margins_for(conn, frame.mac)),
        "mode": frame_calibration.MODE_OFF})


def _action_answer(h):
    request = _read_form(h)
    if request is None:
        return prepare.Answer(400, prepare.INVALID, True)
    label, action, form = request
    now = int(time.time())

    def act(conn):
        frame = _find(conn, label)
        if frame is None:
            return prepare.Answer(404, _UNKNOWN_FRAME, True)
        if action == ACTION_START:
            return _start(conn, h, frame, now)
        if action == ACTION_FINISH:
            return _finish(conn, frame, now)
        return _save(conn, h, frame, form)

    return prepare.in_fleet(h, act)


def handle_state(h, m):
    label = prepare.label_id(m.captured)
    if label is None:
        return prepare.serve(
            h, lambda: prepare.Answer(400, prepare.INVALID, True), THROTTLE)
    return prepare.serve(h, lambda: _state_answer(h, label), THROTTLE)


def handle_action(h, m):
    return prepare.serve(h, lambda: _action_answer(h), THROTTLE)


ROUTES = (
    route_types.Route(
        "GET", route_types.PrefixSuffix(CALIBRATION_PREFIX, ""), handle_state,
        route_types.ADMIN_ONLY),
    route_types.Route(
        "POST", route_types.Exact(CALIBRATION_PATH), handle_action, route_types.ADMIN_ONLY,
        csrf=True),
)
