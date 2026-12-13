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
- Refused attempts are counted per session and overall, apart from the preparation
  routes' own counts; a locked caller is answered 429 before the database is opened.
- A save stores the counts, writes one audit line with the old and the new counts and
  ends the calibration screen in one transaction.
"""
import time
import uuid

from companion import audit, route_types
from companion.console import prepare
from server import fleet_db, fleet_ops, frame_calibration, frame_window, hardware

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


class _Frame:
    """The frame a label id names, as the routes need it: its address (server side
    only), its hardware profile and, once registered, the name of its state directory."""

    def __init__(self, mac, profile, state_path):
        self.mac = mac
        self.profile = profile
        self.state_path = state_path

    def takes_window(self):
        return self.profile is not None and frame_window.takes_window(self.profile)


def _label_id(text):
    """`text` when it is a lower-case canonical UUID, else None."""
    try:
        return text if str(uuid.UUID(text)) == text else None
    except ValueError:
        return None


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
    label = None if form is None else _label_id(form["label_id"])
    action = None if form is None else form["action"]
    if label is None or action not in _ACTIONS:
        return None
    if action != ACTION_SAVE and set(form) - REQUIRED - {prepare.CSRF_FIELD}:
        return None
    return label, action, form


def _start(conn, frame, now):
    frame_calibration.start_calibration(conn, frame.mac, now)
    return prepare.Answer(200, _mode_payload(conn, frame, now))


def _finish(conn, frame, now):
    frame_calibration.finish_calibration(conn, frame.mac)
    return prepare.Answer(200, _mode_payload(conn, frame, now))


def _save(conn, h, frame, form, now):
    margins = frame_window.Margins(*(int(form[side]) for side in SIDES))
    with fleet_db.transaction(conn):
        frame_calibration.save_margins(conn, audit.actor_for(h), frame.mac, margins)
        frame_calibration.finish_calibration(conn, frame.mac)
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
            return _start(conn, frame, now)
        if action == ACTION_FINISH:
            return _finish(conn, frame, now)
        return _save(conn, h, frame, form, now)

    return prepare.in_fleet(h, act)


def handle_state(h, m):
    label = _label_id(m.captured)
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
