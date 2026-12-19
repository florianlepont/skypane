# SPDX-License-Identifier: AGPL-3.0-only
"""Admin console route that changes a frame's profile (what it shows: photos,
planes or both) after its preparation, for a registered or a pending frame.

Security invariants:
- The route is admin-only and carries a CSRF token.
- The frame id in the path is shape-checked (a device or a pending id) before
  any lookup; a pending id is accepted only while its frame waits to be
  paired, so a retired frame's id answers as not found.
- The request carries one field, `profile`, besides the anti-forgery token;
  any other or repeated field, or a value outside the known profiles, is a
  failed, audited action and nothing is stored.
- Nothing is written but the frame's profile meta row and its one audit row,
  in one transaction; the frame's configuration and history are never
  touched, so switching back restores everything as it was.
- A frame showing the calibration screen is never switched to photos: the
  screen would stay on its panel, so the change is refused and nothing is
  written.
"""
import sqlite3
import time

from companion import audit, fleet_moves, frame_profile_text, i18n, route_types
from companion.console import flash as console_flash
from companion.console import lifecycle
from companion.pages import fleet_page
from server import device_config, device_dirs, fleet_db, frame_calibration, frame_profile

PROFILE_SUFFIX = "/profile"
PROFILE_FIELD = "profile"
# The name of the anti-forgery field `companion.routes` checks (that module
# imports this one, so it cannot be imported here).
CSRF_FIELD = "csrf_token"
_FIELDS = frozenset({PROFILE_FIELD, CSRF_FIELD})

FLASH_CHANGED = "profile.changed"
FLASH_REFUSED_CALIBRATION = "profile.refused_calibration"

console_flash.register_flash(
    FLASH_CHANGED, "success",
    i18n.msg("frame_profile_console.changed_title", "Profile changed"),
    i18n.msg("frame_profile_console.changed", "{frame} now uses the {profile} profile."))
console_flash.register_flash(
    FLASH_REFUSED_CALIBRATION, "error",
    i18n.msg("frame_profile_console.refused_title", "Profile not changed"),
    i18n.msg(
        "frame_profile_console.refused_calibration",
        "Finish the calibration screen first, then change the profile."))


class _Target:
    """The frame a profile change is for: its MAC, the name its page shows,
    its audit target type, and its state directory name (None while it is
    pending: a pending frame has no configuration)."""

    def __init__(self, mac, label, target_type, state_path):
        self.mac = mac
        self.label = label
        self.target_type = target_type
        self.state_path = state_path


def frame_config(root, state_path):
    """The stored configuration of a registered frame; {} for a pending frame
    (`state_path` None) or a configuration that cannot be read."""
    if state_path is None:
        return {}
    try:
        return device_config.load_device_config(
            device_dirs.resolve_state_dir(root, str(state_path)))
    except (OSError, ValueError):
        return {}


def shows_photos(profile, root, state_path):
    """True when a frame of `profile` with the configuration stored under
    `state_path` draws photos: always for Photo, for Both only when its
    configuration chose photos."""
    if profile == frame_profile.PROFILE_PLANE:
        return False
    cfg = frame_config(root, state_path) if profile == frame_profile.PROFILE_BOTH else {}
    return frame_profile.effective_mode(profile, cfg) == frame_profile.MODE_PHOTO


def _target(conn, frame_id):
    """The frame a well-formed `frame_id` names, or None: a registered frame,
    or a pending frame still waiting to be paired."""
    if device_dirs.DEVICE_ID_RE.match(frame_id):
        device = fleet_db.get_device(conn, frame_id)
        if device is None:
            return None
        return _Target(
            str(device["mac"]), lifecycle._frame_label(device), "device",
            str(device["state_path"]))
    pending = fleet_db.get_pending(conn, frame_id)
    if pending is None or pending["status"] != fleet_db.PENDING_STATUS_PENDING:
        return None
    # A pending frame's page is titled with its MAC address.
    mac = str(pending["mac"])
    return _Target(mac, mac or fleet_page.unnamed_text(), "pending", None)


def _frame_page(frame_id, target):
    if target.target_type == "device":
        return fleet_moves.frame_url(frame_id, fleet_moves.TAB_SETTINGS)
    return fleet_moves.frame_url(frame_id)


def _requested_profile(h):
    """The profile the request names, or None for a request that is not one
    known profile in a closed, unrepeated field list."""
    form = h.read_form()
    if h.form_has_repeated_names() or not set(form) <= _FIELDS:
        return None
    value = form.get(PROFILE_FIELD, "")
    return value if value in frame_profile.PROFILES else None


def _calibrating(h, conn, target, value):
    """True when the change would put a frame showing (or about to show) the
    calibration screen on photos."""
    mode = frame_calibration.calibration_mode(conn, target.mac, int(time.time()))
    if mode.state == frame_calibration.MODE_OFF:
        return False
    return shows_photos(value, h.args.state_dir, target.state_path)


def _change(h, conn, frame_id, target):
    """Validate the request and store the profile; the redirect to answer."""
    value = _requested_profile(h)
    if value is None:
        return lifecycle._failed(
            conn, h, frame_profile.ACTION_PROFILE, target.target_type, frame_id,
            ValueError("profile"))
    page = _frame_page(frame_id, target)
    if _calibrating(h, conn, target, value):
        return h.redirect(page, set_cookie=lifecycle._back(FLASH_REFUSED_CALIBRATION))
    try:
        change = frame_profile.set_profile(conn, audit.actor_for(h), target.mac, value)
    except (sqlite3.Error, OSError, ValueError) as exc:
        return lifecycle._failed(
            conn, h, frame_profile.ACTION_PROFILE, target.target_type, frame_id, exc)
    if change is None:
        return h.redirect(
            lifecycle.FLEET_PATH, set_cookie=lifecycle._back(lifecycle.FLASH_NOT_FOUND))
    if frame_profile.normalise_profile(change.old) == value:
        return h.redirect(page)
    return h.redirect(page, set_cookie=lifecycle._back(
        FLASH_CHANGED, frame=target.label, profile=frame_profile_text.name(value)))


def handle_profile(h, m):
    """Change the profile of the registered or pending frame in the path."""
    frame_id = m.captured
    if not (device_dirs.DEVICE_ID_RE.match(frame_id)
            or fleet_db.PENDING_ID_RE.match(frame_id)):
        return h.redirect(
            lifecycle.FLEET_PATH, set_cookie=lifecycle._back(lifecycle.FLASH_NOT_FOUND))
    conn = fleet_db.connect(h.args.state_dir)
    try:
        target = _target(conn, frame_id)
        if target is None:
            return h.redirect(
                lifecycle.FLEET_PATH, set_cookie=lifecycle._back(lifecycle.FLASH_NOT_FOUND))
        return _change(h, conn, frame_id, target)
    finally:
        conn.close()


ROUTES = (
    route_types.Route(
        "POST", route_types.PrefixSuffix(lifecycle.FRAME_ACTION_PREFIX, PROFILE_SUFFIX),
        handle_profile, route_types.ADMIN_ONLY, csrf=True),
)
