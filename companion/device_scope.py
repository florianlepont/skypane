# SPDX-License-Identifier: AGPL-3.0-only
"""Which device a companion request is for, where its directory is, whether
it can be polled from here, and whether it looks offline.

Leaf module: stdlib plus `server.*` helpers and `companion.routes` (imported
lazily inside `scoped()` to avoid a cycle). No HTTP code.

Security invariant: a URL id is only a lookup key into fleet.db. The device
directory always comes from the stored `state_path`, validated by
`server.device_dirs.resolve_state_dir`; an unknown, malformed or
unresolvable id yields None and never falls back to another frame.

The per-request scope follows `companion/prefs.py`: one set path
(`set_request_scope`, called once per request by the dispatcher), many read
paths (`current_device`, `current_devices`, `current_prefix`, `scoped`), no
other mutation path and no process-wide "current device".
"""
import collections
import contextvars
import datetime
import os
import sqlite3
import threading
import time
import urllib.parse

from companion import access, prefs
from server import (
    device_config, device_dirs, fast_checkins, fleet_db, frame_calibration, frame_profile,
    frame_window, hardware, history_db, state_store, wake, wifi_setup_request)

# Never carries a MAC, token or secret: the type is safe to hand to templates.
# `margins` is the frame's four hidden-pixel counts (a frame_window.Margins) or
# None when the frame uses its type's window. `frame_profile` is what the frame
# shows (server.frame_profile: photo, plane or both), plane when none is stored;
# the MAC it is read by is only a lookup key and never becomes a field.
Device = collections.namedtuple(
    "Device",
    "id name hardware_type state_path state_dir owner_user_id margins frame_profile",
    defaults=(None, None, frame_profile.DEFAULT_PROFILE))

# Mirrors the byos `--sleep` default: the interval assumed for a device whose
# own wake interval was never set.
DEFAULT_WAKE_INTERVAL_S = 3600

STATUS_NEVER_SEEN = "never_seen"
STATUS_OFFLINE = "offline"
STATUS_ONLINE = "online"

_DEVICE_URL_PREFIX = "/devices/"


def _owner_of(row):
    """The row's owner user id, or None for a row that carries none."""
    try:
        value = row["owner_user_id"]
    except (IndexError, KeyError):
        return None
    return None if value is None else int(value)


def default_device(root):
    """The first frame by name then id, or None when the fleet has none."""
    devices = load_devices(root)
    return devices[0] if devices else None


def _window_margins(conn):
    """{mac: Margins} of the frames that have margins; empty on any problem,
    so a failed read leaves every frame on its type's window and keeps the
    rows. The MACs are keys of this mapping only and never reach a Device."""
    try:
        windows = frame_calibration.fleet_windows(conn, int(time.time()))
    except (sqlite3.Error, ValueError, TypeError, OverflowError):
        return {}
    return {
        mac: window.margins for mac, window in windows.items()
        if window.margins is not None}


def _frame_profiles(conn):
    """{mac: profile} of the frames with a stored profile; empty on any
    problem, so a failed read leaves every frame a plane frame and keeps the
    rows. The MACs are keys of this mapping only and never reach a Device."""
    try:
        return frame_profile.fleet_profiles(conn)
    except (sqlite3.Error, ValueError, TypeError):
        return {}


def _fleet_rows(root):
    """(rows, margins, profiles) of a migrated, readable fleet.db: the device
    rows, {mac: Margins} for the frames that have margins and {mac: profile}
    for the frames with a stored profile, read on one connection;
    ([], {}, {}) on any problem."""
    try:
        conn = fleet_db.connect_readonly(root)
    except (fleet_db.FleetDbError, sqlite3.Error, OSError):
        return [], {}, {}
    try:
        if fleet_db.meta_get(conn, fleet_db.META_MIGRATED) is None:
            return [], {}, {}
        return fleet_db.list_devices(conn), _window_margins(conn), _frame_profiles(conn)
    except (fleet_db.FleetDbError, sqlite3.Error, OSError):
        return [], {}, {}
    finally:
        conn.close()


def _device_from_row(root, row, real_devices=None, margins=None, profiles=None):
    """A Device for the row, or None when its state_path is unusable.
    `margins` and `profiles` map a MAC to the frame's margins and profile;
    the MAC is only a lookup key here."""
    state_path = str(row["state_path"])
    device_id = str(row["id"])
    if state_path != device_dirs.state_path_for(device_id):
        return None
    try:
        state_dir = device_dirs.resolve_state_dir(root, state_path, real_devices)
    except ValueError:
        return None
    return Device(
        id=device_id,
        name=row["name"] or device_id,
        hardware_type=str(row["hardware_type"]),
        state_path=state_path,
        state_dir=state_dir,
        owner_user_id=_owner_of(row),
        margins=_row_margins(row, margins),
        frame_profile=_row_profile(row, profiles))


def _row_margins(row, margins):
    """The margins `margins` (by MAC) holds for `row`, or None."""
    try:
        return (margins or {}).get(str(row["mac"]))
    except (IndexError, KeyError):
        return None


def _row_profile(row, profiles):
    """The profile `profiles` (by MAC) holds for `row`; plane otherwise."""
    try:
        stored = (profiles or {}).get(str(row["mac"]))
    except (IndexError, KeyError):
        stored = None
    return frame_profile.normalise_profile(stored)


def photo_mode(device):
    """True when `device` draws photos now: a Photo frame, or a Both frame
    whose configuration chose photo. False for no device."""
    if device is None:
        return False
    cfg = {}
    if device.frame_profile == frame_profile.PROFILE_BOTH:
        try:
            cfg = device_config.load_device_config(device.state_dir)
        except (OSError, ValueError):
            cfg = {}
    return frame_profile.effective_mode(device.frame_profile, cfg) == frame_profile.MODE_PHOTO


def load_devices(root):
    """Every frame by name then id. Never raises."""
    rows, margins, profiles = _fleet_rows(root)
    return _devices_from_rows(root, rows, margins, profiles)


def _devices_from_rows(root, rows, margins=None, profiles=None):
    """Devices for `rows`, by name then id; a row whose directory is unusable
    is left out."""
    real_devices = device_dirs.real_devices_dir(root)
    devices = [
        device for device in (
            _device_from_row(root, row, real_devices, margins, profiles) for row in rows)
        if device is not None]
    devices.sort(key=lambda d: (d.name, d.id))
    return devices


def _is_user_view():
    """True when this request's principal is a plain user."""
    principal = prefs.current_principal()
    return principal is not None and principal[1] == access.USER


def _co_managed_ids(root, user_id):
    """Ids of the frames `user_id` co-manages; an empty set on any problem,
    so a database without the table or an unreadable one never hides the
    frames the user owns."""
    if user_id is None:
        return set()
    try:
        conn = fleet_db.connect_readonly(root)
    except (fleet_db.FleetDbError, sqlite3.Error, OSError):
        return set()
    try:
        return fleet_db.co_managed_device_ids(conn, user_id)
    except (fleet_db.FleetDbError, sqlite3.Error, OSError):
        return set()
    finally:
        conn.close()


def load_devices_for(root, principal):
    """The devices `principal` may see: all of them for an admin or when no
    principal is known, and for a user the frames they own or co-manage; a
    user with no frame sees none. Never raises."""
    if principal is None or principal.role != access.USER:
        return load_devices(root)
    shared = _co_managed_ids(root, principal.user_id)
    rows, margins, profiles = _fleet_rows(root)
    visible = [
        row for row in rows
        if principal.user_id is not None and (
            _owner_of(row) == principal.user_id or str(row["id"]) in shared)]
    return _devices_from_rows(root, visible, margins, profiles)


def personal_frames_for(root, principal):
    """The frames `principal` owns or co-manages (any role), built from fleet
    rows only; an administrator's other frames are not included. Empty for no principal or one without a user id."""
    if principal is None or principal.user_id is None:
        return []
    shared = _co_managed_ids(root, principal.user_id)
    rows, margins, profiles = _fleet_rows(root)
    mine = [
        row for row in rows
        if _owner_of(row) == principal.user_id or str(row["id"]) in shared]
    return _devices_from_rows(root, mine, margins, profiles)


def default_frame_for(root, principal):
    """The frame a signed-in user or administrator lands on: the first of the
    frames they own or co-manage by name (case-insensitive) then id, or None
    when they have none. Built from fleet data only."""
    frames = personal_frames_for(root, principal)
    if not frames:
        return None
    return min(frames, key=lambda d: (d.name.casefold(), d.id))


def find_device(root, device_id):
    """The Device for `device_id`, or None for an unknown or malformed id or
    a row whose stored state_path fails validation."""
    if not isinstance(device_id, str) or not device_dirs.is_valid_device_id(device_id):
        return None
    rows, margins, profiles = _fleet_rows(root)
    for row in rows:
        if str(row["id"]) == device_id:
            return _device_from_row(root, row, None, margins, profiles)
    return None


# --- per-device poll locks ---------------------------------------------------

_POLL_LOCKS = {}
# Leaf lock: held only to fetch or create a registry entry, never while polling.
_POLL_LOCKS_GUARD = threading.Lock()


def poll_lock_for(state_dir):
    """The one in-process poll lock for this device directory. Callers use
    a non-blocking acquire; holding one device's lock never blocks another's."""
    key = os.path.realpath(state_dir)
    with _POLL_LOCKS_GUARD:
        lock = _POLL_LOCKS.get(key)
        if lock is None:
            lock = _POLL_LOCKS[key] = threading.Lock()
        return lock


# --- capability and status ---------------------------------------------------

FRAME_SHAPE_ATTR = "data-frame-shape"
FRAME_SHAPE_LANDSCAPE = "landscape"


def frame_shape_attr(profile):
    """The attribute text (leading space included) a frame picture's markup
    carries so its container takes the frame's shape: `data-frame-shape` for a
    profile wider than tall, nothing for a portrait one."""
    if profile.width > profile.height:
        return ' %s="%s"' % (FRAME_SHAPE_ATTR, FRAME_SHAPE_LANDSCAPE)
    return ""


def current_frame_shape_attr():
    """`frame_shape_attr()` for the frame this request is about (the legacy
    portrait frame when none is in scope)."""
    return frame_shape_attr(profile_for(current_device()))

def profile_for(device):
    """The hardware profile of `device`, with the frame's own window when it
    has margins. Never raises: an unknown or gated-off hardware type, None or
    a malformed value reads as the legacy profile, so a page can always
    render."""
    try:
        return frame_window.resolve_profile(
            hardware.get_profile(device.hardware_type, os.environ),
            getattr(device, "margins", None))
    except Exception:
        return hardware.REGISTRY[hardware.LEGACY_KEY]


def last_check_in_ts(state_dir):
    """The raw ISO `ts` of the newest check-in in the history database, or
    None (no database, no reading, or an unreadable one)."""
    if not os.path.exists(history_db.history_db_path(state_dir)):
        return None
    try:
        with history_db.open_db(state_dir) as conn:
            row = history_db.latest_device_health(conn)
    except (sqlite3.Error, OSError):
        return None
    return row["ts"] if row else None


def last_check_in_epoch(state_dir):
    """Epoch seconds of the newest check-in recorded for this directory, or None."""
    if os.path.exists(history_db.history_db_path(state_dir)):
        try:
            with history_db.open_db(state_dir) as conn:
                row = history_db.latest_device_health(conn)
        except (sqlite3.Error, OSError):
            row = None
        if row is not None:
            parsed = history_db.instant_or_none(row.get("ts"))
            if parsed is not None:
                return parsed.timestamp()
    return state_store.load_battery_received_at(state_dir)


def device_status(device, now_epoch):
    """"never_seen", "offline" or "online".

    Offline means the frame missed its next wake by one more wake interval: the last check-in
    is older than twice the device's own wake interval, or, when quiet hours hold the frame
    asleep, the end of the quiet hours plus one interval has passed. A frame whose last
    check-in opened its Wi-Fi setup screen is online until that screen's window ends."""
    last = last_check_in_epoch(device.state_dir)
    if last is None:
        return STATUS_NEVER_SEEN
    cfg = device_config.load_device_config(device.state_dir)
    interval = cfg["wake_interval_s"]
    if interval is None:
        interval = DEFAULT_WAKE_INTERVAL_S
    if now_epoch - last <= 2 * interval:
        return STATUS_ONLINE
    # A frame on the Wi-Fi setup screen a request opened is silent on purpose.
    if wifi_setup_request.setup_open(device.state_dir, last, now_epoch):
        return STATUS_ONLINE
    held_until = _quiet_hours_wake_epoch(last, cfg)
    if held_until is not None and now_epoch <= held_until + interval:
        return STATUS_ONLINE
    return STATUS_OFFLINE


def _quiet_hours_wake_epoch(last_epoch, cfg):
    """When a frame that last checked in at `last_epoch` wakes after the quiet hours that hold
    it asleep, in epoch seconds; None when no quiet hours hold it."""
    stamp = datetime.datetime.fromtimestamp(last_epoch, datetime.timezone.utc).isoformat()
    next_wake_iso, _interval_s, hold_reason = wake.next_wake_status(stamp, cfg)
    if hold_reason != wake.HOLD_QUIET_HOURS or not next_wake_iso:
        return None
    return datetime.datetime.fromisoformat(next_wake_iso).timestamp()


def now_epoch():
    return time.time()


# --- request scope ---------------------------------------------------------

_SCOPE_CTX = contextvars.ContextVar("skypane_device_scope", default=(None, (), None, None))


def set_request_scope(device, devices, viewer_id=None, root=None):
    """Store this request's device and device list, plus the signed-in user's
    id and the state root the frame switcher needs to label shared frames.
    The sole mutation path; call it exactly once per request."""
    _SCOPE_CTX.set((device, tuple(devices), viewer_id, root))


def current_device():
    return _SCOPE_CTX.get()[0]


def current_devices():
    return _SCOPE_CTX.get()[1]


def current_fast_until():
    """Until when (epoch s) this request's frame has its reactive window
    armed or open, or None: its pages refresh faster until then."""
    device = current_device()
    if device is None:
        return None
    return fast_checkins.fast_until(device.state_dir)


# One row of the frame switcher. `co_managed` marks a frame the viewer
# manages but does not own; `owner_email` is set only when the row shows it.
SwitcherEntry = collections.namedtuple("SwitcherEntry", "device co_managed owner_email")


def _owner_emails(root, user_ids):
    """{user id: email} for the ids; empty on any problem."""
    ids = sorted({int(i) for i in user_ids})
    if not ids or root is None:
        return {}
    try:
        conn = fleet_db.connect_readonly(root)
    except (fleet_db.FleetDbError, sqlite3.Error, OSError):
        return {}
    try:
        return fleet_db.get_user_emails(conn, ids)
    except (sqlite3.Error, OSError):
        return {}
    finally:
        conn.close()


def foreign_frame_owner_email():
    """The owner's email when this request's administrator is viewing a frame
    they neither own nor co-manage, else None (a user, a frame of their own, a
    frame with no owner or no scope). Only an administrator ever gets it."""
    device, _devices, viewer_id, root = _SCOPE_CTX.get()
    principal = prefs.current_principal()
    if device is None or viewer_id is None or principal is None \
            or principal[1] != access.ADMIN or root is None:
        return None
    owner = device.owner_user_id
    if owner is None or owner == viewer_id \
            or device.id in _co_managed_ids(root, viewer_id):
        return None
    return _owner_emails(root, [owner]).get(owner)


def _switcher_devices(device, devices, viewer_id, root):
    """The scope's devices the switcher lists, and the co-managed ids. A user's
    scope is already their own frames. An administrator's scope is every frame,
    so it is cut to the frames they own or co-manage plus the one being viewed."""
    shared = _co_managed_ids(root, viewer_id) if root is not None else set()
    if _is_user_view() or viewer_id is None:
        return list(devices), shared
    kept = [
        d for d in devices
        if d.owner_user_id == viewer_id or d.id in shared or d.id == device.id]
    return kept, shared


def switcher_entries():
    """The frames the frame switcher lists for this request, in scope order;
    empty when no frame is in scope. Owner emails are attached only to frames
    the viewer co-manages or, for an administrator, views without owning."""
    device, devices, viewer_id, root = _SCOPE_CTX.get()
    if device is None:
        return ()
    listed, shared = _switcher_devices(device, devices, viewer_id, root)
    foreign = [
        d for d in listed
        if viewer_id is not None and d.owner_user_id not in (None, viewer_id)]
    emails = _owner_emails(root, [d.owner_user_id for d in foreign])
    return tuple(
        SwitcherEntry(
            d, d.id in shared and d in foreign,
            emails.get(d.owner_user_id) if d in foreign else None)
        for d in listed)


def console_frame_entries():
    """Every frame of the platform with its owner's email, in scope order; the
    list a Console frame page's chip offers. Only an administrator's scope
    holds every frame, so for anyone else this is just their own scope with no
    owner emails: it never widens what a viewer may see. Owner emails come from
    one query."""
    device, devices, _viewer_id, root = _SCOPE_CTX.get()
    if device is None:
        return ()
    principal = prefs.current_principal()
    if principal is None or principal[1] != access.ADMIN:
        return tuple(SwitcherEntry(d, False, None) for d in devices)
    emails = _owner_emails(
        root, [d.owner_user_id for d in devices if d.owner_user_id is not None])
    return tuple(
        SwitcherEntry(d, False, emails.get(d.owner_user_id)) for d in devices)


def current_prefix():
    """"" with no scope, else "/devices/<id>"."""
    device = current_device()
    if device is None:
        return ""
    return _DEVICE_URL_PREFIX + device.id


def strip_prefix(path):
    """`path` without a well-formed /devices/<id> prefix; anything else is
    returned unchanged."""
    from companion import routes
    matched = routes.DEVICE_PREFIX_RE.match(path)
    if matched is None:
        return path
    return matched.group(2) or "/"


def strip_current_prefix(value):
    """`value` without this request's own /devices/<id> prefix. A value under
    any other prefix, or a non-string, is returned unchanged, so it fails every
    exact-membership test against un-prefixed routes."""
    prefix = current_prefix()
    if prefix and isinstance(value, str):
        if value == prefix:
            return "/"
        if value.startswith(prefix + "/"):
            return value[len(prefix):]
    return value


def target_path(path, device):
    """The same page under `device`."""
    base = strip_prefix(path)
    return _DEVICE_URL_PREFIX + device.id + base


def scoped(path, method="GET"):
    """`path` under the current device's prefix when the matching route is
    device-scoped; global routes and no scope leave it as is.
    A query string or fragment is preserved after the path."""
    prefix = current_prefix()
    if not prefix:
        return path
    cut = len(path)
    for mark in ("?", "#"):
        index = path.find(mark)
        if index != -1:
            cut = min(cut, index)
    from companion import routes
    found = routes.match(method, path[:cut], "")
    if found is None or not found[0].device_scoped:
        return path
    return prefix + path


# --- no-script device switch ---------------------------------------------------

# Returned by `switch_target` for a `device` value that names no known device.
SWITCH_UNKNOWN = ""


def page_routes():
    """The un-prefixed paths of the device-scoped pages (every nav tab but the
    global Update page, plus the Console airline editor)."""
    from companion.ui import base as ui_base
    return tuple(
        route for route, _label in ui_base.NAV_TABS if route != ui_base.UPDATE_ROUTE
    ) + (ui_base.AIRLINE_EDITOR_ROUTE,)


def _switch_device(value, devices):
    """The Device in `devices` that the device id `value` names."""
    if not device_dirs.is_valid_device_id(value):
        return None
    return next((d for d in devices if d.id == value), None)


def switch_target(path, query, devices):
    """Where the selector form's no-script submit goes.

    `path` is the matched, un-prefixed route path (never request text) and
    `devices` the fleet's loaded devices. Returns None when the query carries
    no `device` parameter or `path` is not a device-scoped page, SWITCH_UNKNOWN
    when its first value names no device, else the same page under that device
    with the other query parameters kept. The location is built only from the
    fixed page path and a validated device id, so it can never leave the site.
    """
    if path not in page_routes():
        return None
    params = urllib.parse.parse_qsl(query, keep_blank_values=True)
    values = [value for key, value in params if key == "device"]
    if not values:
        return None
    target = _switch_device(values[0], devices)
    if target is None:
        return SWITCH_UNKNOWN
    location = target_path(path, target)
    rest = [(key, value) for key, value in params if key != "device"]
    if rest:
        location += "?" + urllib.parse.urlencode(rest)
    return location
