#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 YODE PTE LTD
# SPDX-FileCopyrightText: 2026 Florian Lepont
# SPDX-License-Identifier: Apache-2.0
# Modified from FlightPortrait (github.com/flightportrait/frame) for
# SkyPane; the changes are listed in stub-server/VENDOR.md. Full licence
# text: firmware/LICENSE.
"""Minimal bring-your-own-server for FlightPortrait frames. Stdlib only,
plus the stdlib-only shared modules server.atomic_io, server.device_policy,
server.state_store and server.firmware.registry.

Implements the three device endpoints from docs/PROTOCOL.md well enough
to run a stock frame: point the frame at this host during BLE
provisioning (PROTOCOL.md §5) and it will set up, poll, download, and
display the panel image of its own frame directory.

    python3 byos_server.py [--port 8642] [--sleep 3600] [--state-dir DIR]
        [--image-url-scheme http|https]
    python3 byos_server.py --check-fleet [--state-dir DIR]

The second form starts no server: it prints one line (fleet.db ok, absent
or fault and the error class) and exits 0 only when this release can serve
frames from fleet.db. The deploy script runs it after every swap.

Each frame's panel image is <state-dir>/devices/<id>/panel.bin, in the
PROTOCOL.md §1 format; replace the file and the next poll advertises the
new content's own hash. Each GET /device/v1/display publishes the served
image under <frame dir>/img/<sha256>.bin (content-addressed, keeping the
newest IMG_KEEP files) before answering, so GET /img/<id>/<sha>.bin always
serves exactly the bytes that hash names, even if panel.bin changes before
the device downloads; any other /img/ path, or a hash never published, is
404. --image is accepted and ignored so an older service unit still
starts. Enrolment is gated by a per-device registry
(fleet.db in --state-dir maps
each MAC to the SHA-256 of its own enrolment secret, managed with
stub-server/fleet_cli.py); a missing, unmigrated or unreadable fleet.db
refuses every enrolment and every poll rather than falling back to open.
Issued tokens live in fleet.db too, so restarts don't strand frames.

GET /device/v1/display's sleep_s is the companion app's saved
wake_interval_s (or --sleep; while the opt-in check-interval experiment of
server/check_interval.py is active, its check_interval_s instead), composed
with three overrides in order: a
fixed off-state cadence while display_enabled is false, a fixed parked
cadence while server/poll_cycle.py's battery-empty hold is active
(unless this poll's own X-Battery-Mv already reports recovery), and an
extension spanning the saved quiet-hours window. led_enabled mirrors
the companion app's saved bring-up-LED setting; --image-url-scheme lets
image_url advertise https behind a TLS-terminating reverse proxy.

The same response's firmware field is the release the frame is offered,
or null: the operator's scheduled release or the recommended release of the
frame's hardware type, decided by server/firmware/offer_policy.py's
decide_offer() from the request's own X-Fw-Version/X-Ota-Result/
X-Battery-Mv headers; this file records the first two into
<state-dir>/firmware/device_report.json. A served release
image is fetched from GET /fw/<sha256>.bin, content-addressed against
that same registry; any other name, or a sha never published, is 404 -
unlike /img/, nothing here prunes a release image once published.

This is a reference, not a product: no TLS (the frame accepts plain
http for hand-set targets), no rate limiting, one image for every
frame. See stub-server/VENDOR.md for the local changes from upstream
FlightPortrait.
"""
import argparse
import contextlib
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import sqlite3
import stat
import sys
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, cast

# Repo-root sys.path bootstrap, the same shape server/poll_loop.py and
# server/state_store.py use: the deployed layout already ships server/
# next to stub-server/ (deploy/skypane-byos.service's WorkingDirectory),
# so this always resolves from the file's own location, never a
# cwd-relative path. Insert only if absent - fleet_cli.py and the test
# harnesses below may load this file more than once per process.
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

# byos_sleep.py and byos_identity.py sit next to this file and import by
# their bare names. A direct run (the systemd unit, deploy/activate.sh's
# smoke) already has this directory first on sys.path; a loader that
# executes this file by path under another module name (the tests,
# --import-mode=importlib) does not, so add it last, only if absent.
_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPT_DIR not in sys.path:
    sys.path.append(_SCRIPT_DIR)

from server import (
    device_config, device_dirs, diag_report, fast_checkins, fleet_db, fleet_ops, frame_window, hardware,
    history_db, history_diag, image_container, result_band, state_store, update_result, update_settings,
    wifi_setup_request, wifi_setup_result, wizard_fast,
)
from server.firmware import offer_policy, versions
from server.firmware import registry as firmware_registry
from server.pairing import code as pairing_code
from server.pairing import image as pairing_image
from server.atomic_io import atomic_write as _atomic_write
from server.panel_format import HEIGHT, WIDTH
from server.wake_stats import parse_wake_stats

# The device identity and sleep-policy code lives in sibling modules of
# this directory; every name is re-exported here as the same object, since
# the handlers below, fleet_cli.py and the tests resolve them on this module.
from byos_identity import (  # noqa: F401
    IMAGE_BYTES, DeviceContext, PendingContext, _claim_mismatch_lock, _claim_mismatch_logged,
    _device_context, _fleet_device_type, _fleet_row,
    _fleet_status_cache, _fleet_status_lock, _FLEET_UNAVAILABLE, _HW_TYPE_CLAIM_RE,
    _log_claim_mismatch_once, _log_unresolved_type_once, _NO_DEVICE,
    _note_fleet_status, _pending_context, _resolve_device_id, _row_by_id, _row_by_mac,
    _STATE_UNAVAILABLE, _unresolved_logged, _unresolved_logged_lock, claim_contradicts,
    resolve_hardware_type,
)
import byos_calibration
import byos_wizard
from byos_sleep import (  # noqa: F401
    _HHMM_RE, BATTERY_CRITICAL_RECOVER_MV, BATTERY_CRITICAL_SLEEP_S, DISPLAY_OFF_SLEEP_S,
    QUIET_HOURS_TZ, WAKE_INTERVAL_MAX_S, WAKE_INTERVAL_MIN_S, base_sleep_s,
    battery_critical_sleep_s, device_config_path, display_off_sleep_s, quiet_hours_sleep_s,
    read_battery_critical, read_display_enabled, read_led_enabled, read_quiet_hours,
    read_timezone, read_wake_interval_s, seconds_until_quiet_hours_end,
)

# X-Battery-Mv bounds: PROTOCOL.md §2 reserves 0 as the "unknown" sentinel,
# so it must be rejected rather than persisted; the ceiling sits above any
# single-cell LiPo (4200 mV full charge).
BATTERY_MV_MIN = 1
BATTERY_MV_MAX = 10000


# --- Per-device enrolment registry -----------------------------------
#
# fleet.db maps each MAC to the SHA-256 hex digest of its own enrolment
# secret, never the secret itself: {"devices": {mac: {"secret_sha256": hex}}}.
# Re-enrolling a MAC requires that MAC's own secret; a wrong one (including
# another device's) leaves the existing token untouched.


def normalize_mac(value):
    """Return `value` lowercased as "aa:bb:cc:dd:ee:ff", or None for
    anything not a str matching six colon-separated hex byte pairs, so
    a malformed or hostile mac field degrades to a 422 instead of a 500.
    """
    if not isinstance(value, str):
        return None
    mac = value.lower()
    return mac if fleet_db.is_mac(mac) else None


def secret_matches(registry, mac, presented):
    """True only if `mac` is registered AND `presented` is 64 lowercase
    hex characters whose SHA-256 equals the hash registered for that
    MAC, compared with hmac.compare_digest (never `==`, which would leak
    timing information about the matching prefix length).
    """
    if not isinstance(presented, str) or not re.fullmatch(r"[0-9a-f]{64}", presented):
        return False
    entry = registry["devices"].get(mac)
    if not isinstance(entry, dict):
        return False
    stored = entry.get("secret_sha256")
    if not isinstance(stored, str):
        return False
    presented_hash = hashlib.sha256(presented.encode("ascii")).hexdigest()
    return hmac.compare_digest(presented_hash, stored)


# --- fleet.db bridge ---------------------------------------------------
#
# fleet.db, once it carries the migrated marker, is the only identity
# source (MAC, secret hash, token), read at request time. An absent,
# unmigrated, unreadable, corrupt or too-new fleet.db fails closed: the
# registry and the token set are empty, so every enrolment and every
# authenticated request is refused. It never degrades to allow-all.


def _fleet_view(state_dir):
    """{"registry", "tokens"} from a migrated, readable fleet.db, or None
    when fleet.db cannot answer (callers then refuse). Never raises.
    """
    try:
        conn = fleet_db.connect_readonly(state_dir)
    except fleet_db.FleetDbAbsent:
        _note_fleet_status(state_dir, fleet_db.STATUS_ABSENT)
        return None
    except (fleet_db.FleetDbError, sqlite3.Error, OSError) as exc:
        _note_fleet_status(state_dir, fleet_db.STATUS_FAULT, type(exc).__name__)
        return None
    try:
        if fleet_db.meta_get(conn, fleet_db.META_MIGRATED) is None:
            _note_fleet_status(state_dir, fleet_db.STATUS_ABSENT)
            return None
        view = _merged_fleet_view(conn)
    except (fleet_db.FleetDbError, sqlite3.Error, OSError) as exc:
        _note_fleet_status(state_dir, fleet_db.STATUS_FAULT, type(exc).__name__)
        return None
    finally:
        conn.close()
    _note_fleet_status(state_dir, fleet_db.STATUS_OK)
    return view


def _merged_fleet_view(conn):
    """Registered and pending frames in one registry/tokens view. A MAC in
    both tables is an inconsistent database: raise rather than prefer one.
    """
    registry = fleet_db.registry_view(conn)
    tokens = fleet_db.tokens_by_mac(conn)
    pending = fleet_db.pending_registry_view(conn)
    if set(pending["devices"]) & set(registry["devices"]):
        raise fleet_db.FleetDbError("MAC in devices and pending_devices")
    registry["devices"].update(pending["devices"])
    tokens.update(fleet_db.pending_tokens_by_mac(conn))
    return {"registry": registry, "tokens": tokens}


def effective_registry(state_dir):
    view = _fleet_view(state_dir)
    return view["registry"] if view is not None else {"devices": {}}


def effective_tokens(state_dir):
    view = _fleet_view(state_dir)
    return view["tokens"] if view is not None else {}


def issue_token(state_dir, mac):
    """Generate and store a device token in fleet.db (a registered frame's
    row, else a pending or retired frame's); None when the write fails.
    """
    token = secrets.token_hex(32)
    try:
        conn = fleet_db.connect(state_dir, create=False)
        try:
            with fleet_db.transaction(conn):
                if fleet_db.set_device_token(conn, mac, token):
                    return token
                if fleet_db.set_pending_token(conn, mac, token):
                    return token
                return None
        finally:
            conn.close()
    except (fleet_db.FleetDbError, sqlite3.Error, OSError):
        return None


def _enrol(state_dir, body):
    """(http_status, payload) for POST /device/v1/setup."""
    mac = normalize_mac(body.get("mac")) if isinstance(body, dict) else None
    if mac is None:
        return 422, {"detail": "bad body"}
    registry = effective_registry(state_dir)
    if mac not in registry["devices"]:
        print("setup: %s refused (not registered)" % mac)
        return 403, {"detail": "device not registered"}
    if not secret_matches(registry, mac, body.get("provision_secret")):
        print("setup: %s refused (bad secret)" % mac)
        return 401, {"detail": "bad secret"}
    token = issue_token(state_dir, mac)
    if token is None:
        print("setup: %s enrolment unavailable" % mac)
        return 503, {"detail": "enrolment unavailable"}
    print("setup: %s enrolled (hw_rev=%s)" % (mac, body.get("hw_rev", "?")))
    return 200, {"device_token": token}


IMG_DIRNAME = "img"
# The newest N published panel images kept on disk; a poll that lands
# between more than this many distinct panels in one wake would see a
# 404 on download, retried like any other failed download - the
# firmware treats it exactly the same as a stale server.
IMG_KEEP = 8

_IMG_NAME_RE = re.compile(r"\A[0-9a-f]{64}\.bin\Z")
_DEVICE_IMG_PATH_RE = re.compile(r"\A/img/(d_[0-9a-f]{8})/([0-9a-f]{64})\.bin\Z")

# Matched against the raw request path (never a query-stripped copy), so
# a query string, a trailing extra path segment, or an uppercase digest
# never matches - all fall through to the generic 404 below rather than
# reaching firmware_image_path() with an unvalidated string.
_FW_PATH_RE = re.compile(r"\A/fw/([0-9a-f]{64})\.bin\Z")
# 64 KiB, matching server/firmware/registry.py's own hashing chunk size -
# a release image is never held in memory all at once.
_FW_STREAM_CHUNK_BYTES = 65536


def _img_dir(state_dir):
    return os.path.join(state_dir, IMG_DIRNAME)


def _served_image(announced, image, width=WIDTH, height=HEIGHT):
    """The bytes to serve for an X-Img-Fmt announcement.

    A frame that announces no usable container version gets the panel file
    itself, unmodified; an announcing frame gets it wrapped in the container
    at the highest version both sides support. The header is read only
    here and is never stored or logged.
    """
    version = image_container.negotiate_version(announced)
    if version is None:
        return image
    return image_container.encode_negotiated(image, width, height, version)


def _publish_image(state_dir, digest, image):
    """Ensure <state_dir>/img/<digest>.bin holds `image`'s bytes and is
    the newest file in img/ (so a re-advertised digest survives
    pruning), then prune img/ down to IMG_KEEP files. Raises OSError on
    any filesystem failure (a full or read-only state dir) - the caller
    must answer 503 rather than advertise a hash it cannot serve.
    """
    img_dir = _img_dir(state_dir)
    os.makedirs(img_dir, exist_ok=True)
    path = os.path.join(img_dir, "%s.bin" % digest)
    if os.path.exists(path):
        os.utime(path, None)
    else:
        _atomic_write(path, image)
    _prune_images(img_dir, keep_digest=digest)


def _prune_images(img_dir, keep_digest):
    """Keep at most IMG_KEEP files in img/, newest by mtime first, and
    never remove `keep_digest`'s file even if it is not among the
    newest IMG_KEEP by mtime. Names not matching _IMG_NAME_RE are
    ignored (never counted, never removed); a file removed by a
    concurrent pruner is tolerated.
    """
    try:
        names = [name for name in os.listdir(img_dir) if _IMG_NAME_RE.match(name)]
    except OSError:
        return

    def _mtime(name):
        try:
            return os.stat(os.path.join(img_dir, name)).st_mtime
        except OSError:
            return -1.0

    names.sort(key=_mtime, reverse=True)
    keep_name = "%s.bin" % keep_digest
    survivors = names[:IMG_KEEP]
    if keep_name not in survivors:
        survivors = survivors[:max(0, IMG_KEEP - 1)] + [keep_name]
    for name in names:
        if name in survivors:
            continue
        try:
            os.remove(os.path.join(img_dir, name))
        except FileNotFoundError:
            pass


def battery_state_path(state_dir):
    return state_store.battery_state_path(state_dir)


def parse_battery_mv(raw):
    """Parse a raw X-Battery-Mv header value into a plausible millivolt
    reading, or None. Never raises, never logs the raw value.

    Rejects anything but a string of 1-5 ASCII digit characters (no
    whitespace, no sign - a well-formed device sends bare digits), then
    rejects anything outside BATTERY_MV_MIN..BATTERY_MV_MAX.
    """
    if not isinstance(raw, str):
        return None
    if not (1 <= len(raw) <= 5):
        return None
    if any(c not in "0123456789" for c in raw):
        return None
    mv = int(raw)
    if not (BATTERY_MV_MIN <= mv <= BATTERY_MV_MAX):
        return None
    return mv


def save_battery_state(state_dir, mv):
    """Persist {"battery_mv": mv, "received_at": time.time()} to
    battery_state.json via _atomic_write (unique temp name, fsync,
    os.replace). The only writer of that file anywhere in the repo -
    server/poll_cycle.py only reads it (via server/state_store.py's
    load_battery_state()), avoiding a read-modify-write race between
    two processes on one JSON file.
    """
    path = battery_state_path(state_dir)
    _atomic_write(path, json.dumps({"battery_mv": mv, "received_at": time.time()}, indent=1))


# --- OTA offer composition and device report recording -------------------
#
# firmware/device_report.json is owned by this file alone --
# server/firmware/registry.py only ever reads it (see that module's own
# docstring). Every write below goes through _write_device_report(),
# guarded by _device_report_lock against this process's own other
# request-handling threads; no inter-process file lock is added on top,
# since this file is the document's only writer anywhere in the
# deployment.
_device_report_lock = threading.Lock()

# The device-reported firmware version, one to 31 of the same characters
# server/firmware/registry.py's own VERSION_RE allows for a release tag --
# permissive enough for a bench build's free-form suffix too.
_FW_VERSION_HEADER_RE = re.compile(r"\A[A-Za-z0-9._-]{1,31}\Z")

# X-Ota-Result: "<result token>;<version>", the token one of
# firmware_registry.RESULT_TOKENS, the version 1-31 of the same
# characters X-Fw-Version allows. The whole header is capped at 64 bytes
# so a hostile or buggy device cannot grow device_report.json's events
# without bound through this one field.
_OTA_RESULT_HEADER_RE = re.compile(
    r"\A(" + "|".join(re.escape(t) for t in firmware_registry.RESULT_TOKENS) + r");"
    r"([A-Za-z0-9._-]{1,31})\Z"
)
_OTA_RESULT_HEADER_MAX_BYTES = 64

# The newest events kept per device in firmware/device_report.json --
# matches server/firmware/registry.py's own defensive re-cap on load, so
# a value trimmed here on write is never re-expanded by the next read.
_DEVICE_REPORT_EVENTS_KEEP = 50


def _utc_now_iso():
    return datetime.now(timezone.utc).isoformat()


def parse_fw_version_header(raw):
    """The device's reported X-Fw-Version, or None for anything not 1-31
    of the allowed version characters -- a malformed header is ignored,
    never recorded.
    """
    if not isinstance(raw, str) or not _FW_VERSION_HEADER_RE.match(raw):
        return None
    return raw


def parse_ota_result_header(raw):
    """(result token, version) parsed from a device's X-Ota-Result
    header, or None for anything unanchored, over the byte cap, an
    unrecognised result token, or a malformed version component.
    """
    if not isinstance(raw, str) or len(raw) > _OTA_RESULT_HEADER_MAX_BYTES:
        return None
    match = _OTA_RESULT_HEADER_RE.match(raw)
    if match is None:
        return None
    return match.group(1), match.group(2)


def read_battery_low_active(state_dir):
    """Best-effort, read-only read of poll_state.json's battery_low_active
    flag (server/poll_cycle.py's update_battery_low() is the sole
    writer). Fails open to False: a wrongly-served offer during a real
    low-battery window costs a wasted download attempt, while a false
    positive here only delays an update the operator already approved
    to the device's next wake.
    """
    return state_store.load_poll_state(state_dir).get("battery_low_active") is True


_UNSET = object()


def _authenticate_device(headers, state_dir):
    """The MAC whose token the request presents, or None. Every candidate
    is compared with hmac.compare_digest and the loop never exits early,
    so timing does not reveal which token (if any) matched.
    """
    auth = headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        return None
    presented = auth[len("Bearer "):].encode("utf-8", "surrogateescape")
    matched = None
    candidates = effective_tokens(state_dir)
    for mac, stored in list(candidates.items()):
        stored_bytes = stored.encode("utf-8", "surrogateescape")
        if hmac.compare_digest(presented, stored_bytes):
            matched = mac
    return matched


def _parse_rssi_header(raw):
    if not isinstance(raw, str) or not re.fullmatch(r"-?[0-9]{1,3}", raw):
        return None
    return int(raw)


def _record_device_health(device_state_dir, headers, battery_mv):
    """Best-effort device_health row in the requesting frame's own history
    database. A
    failure never changes the poll's response. An absent or malformed
    X-Wake-Stats header stores NULL wake columns; the header is stored,
    never logged. An absent or malformed X-Diag stores NULL diagnostic
    columns and is parsed independently of X-Wake-Stats. A well-formed
    X-Ota-Result is also stored as an update event with the same time, so
    update results can be counted per period.
    """
    boot_reason = headers.get("X-Boot-Reason")
    if not isinstance(boot_reason, str) or not _FW_VERSION_HEADER_RE.match(boot_reason):
        boot_reason = None
    ota = parse_ota_result_header(headers.get("X-Ota-Result"))
    ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
    try:
        with history_db.open_db(device_state_dir) as conn:
            history_db.record_device_health(
                conn, ts,
                battery_mv=battery_mv,
                fw_version=parse_fw_version_header(headers.get("X-Fw-Version")),
                boot_reason=boot_reason,
                rssi=_parse_rssi_header(headers.get("X-Rssi")),
                wake_stats=parse_wake_stats(headers.get("X-Wake-Stats")),
                diag_header=headers.get("X-Diag"))
            if ota is not None:
                history_diag.store_update_event(conn, ts, ota[0], ota[1])
                conn.commit()
    except (OSError, sqlite3.Error):
        pass


def _note_results(ctx, headers):
    """Stores what this check-in reports about the last Wi-Fi setup (its
    X-Diag, `server.wifi_setup_result`) and the last firmware installation
    (its X-Ota-Result, `server.update_result`). Never raises: a result that
    cannot be stored only costs its band."""
    report = diag_report.parse_diag(headers.get("X-Diag"))
    if report is not None:
        try:
            wifi_setup_result.note_report(
                ctx.state_dir, report.columns, wifi_setup_request.handed_lang(ctx.state_dir))
        except OSError:
            pass
    ota = parse_ota_result_header(headers.get("X-Ota-Result"))
    if ota is not None:
        try:
            update_result.note_result(ctx.state_dir, ota[0], ota[1])
        except OSError:
            pass


def _due_band(state_dir):
    """(band kind, language, callable that marks it shown) of the band the
    next picture carries, Wi-Fi first, or None when none is due."""
    wifi = wifi_setup_result.read(state_dir)
    kind = wifi_setup_result.band_due(wifi)
    if kind is not None and wifi is not None:
        return kind, wifi.lang, lambda: wifi_setup_result.mark_banded(state_dir, wifi)
    update = update_result.read(state_dir)
    kind = update_result.band_due(update)
    if kind is not None and update is not None:
        return (kind, wifi_setup_request.handed_lang(state_dir),
                lambda: update_result.mark_banded(state_dir, update))
    return None


def _result_band(root_state_dir, ctx, headers, hardware_type, image, mode):
    """(panel bytes, callable that marks the band shown or None, band kind
    or None) after a
    Wi-Fi setup or a firmware installation: this check-in's reports are
    stored first, then the picture gets the band that is due
    (`server.result_band`), drawn in the frame's own window. The plain
    picture, and None twice, when no band is due, while the calibration
    screen is up, or on any error: a band never costs the frame its
    picture."""
    _note_results(ctx, headers)
    due = _due_band(ctx.state_dir)
    if due is None or mode.state != byos_calibration.MODE_OFF:
        return image, None, None
    profile = byos_calibration.drawn_profile(root_state_dir, ctx.mac, hardware_type)
    if profile is None:
        return image, None, None
    kind, lang, mark = due
    try:
        return result_band.apply(image, profile, kind, lang), mark, kind
    except (ValueError, OSError):
        return image, None, None


def _wizard_screen(root_state_dir, ctx, hardware_type, image, mark_banded, mode):
    """(panel bytes, band mark) with the "continue on your phone" screen in
    place of the picture while the frame's getting-started wizard is open
    (a band still due waits for the picture); unchanged otherwise, while
    the calibration screen is up, or when the screen cannot be drawn. Once
    the owner reached the wizard's last page, the picture served is noted as
    the wizard's first image."""
    if mode.state != byos_calibration.MODE_OFF:
        return image, mark_banded
    if not byos_wizard.shows_continue(ctx.state_dir):
        try:
            byos_wizard.note_picture(ctx.state_dir)
        except OSError:
            pass
        return image, mark_banded
    try:
        panel = byos_wizard.claimed_panel(root_state_dir, ctx.state_dir, ctx.mac, hardware_type)
    except (ValueError, OSError):
        panel = None
    if panel is None or len(panel) != len(image):
        return image, mark_banded
    return panel, None


SETUP_PANEL_CAPABILITY = "setup_panel"


def _panel_prefs(root_state_dir, ctx, hardware_type):
    """The display answer's `panel` object: the language and visible
    window a frame draws its own Wi-Fi setup screens with. The language is
    the one of whoever asked for the pending or last Change Wi-Fi (French
    when nobody did); the window is the frame's calibrated one, or its
    type's, and absent for a type drawn on the whole panel; `refused` is
    true while a refused network is not acknowledged on the site, so the
    frame's setup screen stays the red one until then."""
    pending = wifi_setup_request.read(ctx.state_dir)
    lang = pending.lang if pending is not None else wifi_setup_request.handed_lang(
        ctx.state_dir)
    refused = wifi_setup_result.site_state(
        wifi_setup_result.read(ctx.state_dir)) == wifi_setup_result.REFUSED
    panel: dict[str, object] = {"lang": lang, "refused": refused}
    profile = byos_calibration.drawn_profile(root_state_dir, ctx.mac, hardware_type)
    window = profile.visible_window if profile is not None else None
    if window is not None:
        panel["window"] = [window.x, window.y, window.width, window.height]
    return panel


def _schedule_rules(registry, entry, battery_low_active, base_url):
    """The schedule's rule set as the registry module serves it: the
    offer from `compute_offer()` with a coarse reason (the device
    response never carries one).
    """
    offer = firmware_registry.compute_offer(registry, entry, battery_low_active, base_url)
    return offer, ("offered" if offer is not None else "no_target")


def _offer_for_type(registry, entry, device_id, hardware_type, base_url, **gates):
    """The offer decision for one frame over one type's document. The
    decision is withheld unless the matched release belongs to
    `hardware_type` as well, and a frame of no resolved type gets none.
    """
    none = offer_policy.OfferDecision(None, "no_target", None, None)
    if hardware_type is None:
        return none
    inputs = offer_policy.OfferInputs(
        registry=registry, hardware_type=hardware_type, device_id=device_id,
        device_entry=entry, now=_utc_now_iso(), base_url=base_url, **gates)
    decision = offer_policy.decide_offer(inputs, _schedule_rules)
    if decision.offer is None:
        return decision
    sha256 = decision.offer["sha256"][len("sha256:"):]
    release = next(
        (r for r in registry.get("releases", [])
         if r.get("sha256") == sha256 and r.get("version") == decision.offer["version"]), None)
    if release is None or release.get("hardware_type") != hardware_type:
        return none
    return decision


def _registry_for_type(state_dir, hardware_type):
    """The registry document the offer decision reads. A device whose type
    is unresolved sees no schedule, so none of its events is attributed
    to one.
    """
    registry = firmware_registry.load_registry(state_dir, hardware_type or hardware.LEGACY_KEY)
    if hardware_type is None:
        registry = dict(registry, schedule=None)
    return registry


def _next_event_seq(device_report, registry):
    """The highest event seq already handed out: floored against every
    event seq on record and against the registry's reconciled_seq, so a
    restore or a missing document can never reset it below the point
    reconcile() ignores.
    """
    highest_recorded_seq = max(
        (event.get("seq", 0)
         for device_entry in device_report["devices"].values()
         for event in device_entry.get("events", [])),
        default=0,
    )
    return max(device_report["next_seq"], registry.get("reconciled_seq", 0), highest_recorded_seq)


def _stamp_hardware_type(entry, hardware_type, known):
    """Record the resolved type on the report entry (the unresolved
    sentinel when there is none). True when an already recorded entry
    must be rewritten for it to carry the right type. An entry with no
    stamp already reads as the legacy type, so a legacy frame's entry is
    only rewritten when something else changes, never for the stamp.
    """
    stamp = hardware_type or firmware_registry.UNRESOLVED_TYPE
    stored = entry.get("hardware_type")
    stale = known and stored != stamp and not (stored is None and stamp == hardware.LEGACY_KEY)
    entry["hardware_type"] = stamp
    return stale


def _is_registered_release(state_dir, sha256):
    """True when `sha256` is a release in the legacy registry document or
    in the document of any hardware type available here. Downloads are
    content-addressed and unauthenticated; which device may fetch a
    binary is decided by the offer, not by this check.
    """
    for hardware_type in hardware.available_types():
        registry = firmware_registry.load_registry(state_dir, hardware_type)
        if any(r.get("sha256") == sha256 for r in registry.get("releases", [])):
            return True
    return False


def _write_device_report(state_dir, doc):
    """The one writer of firmware/device_report.json anywhere in this
    process -- server/firmware/registry.py deliberately never writes it.
    firmware/ is created through the registry's own helper, since either
    module may be the first to create it under a fresh state dir.
    """
    path = firmware_registry.device_report_path(state_dir)
    firmware_registry.ensure_firmware_dir(state_dir)
    _atomic_write(path, json.dumps(doc, indent=1, sort_keys=True))


def _append_result_event(entry, next_seq, registry, ota_result):
    """Append the "result" event for this request's X-Ota-Result to the
    report entry; returns the event's seq.
    """
    token, result_version = ota_result
    schedule = registry.get("schedule")
    schedule_id = schedule.get("id") if schedule is not None else None
    schedule_version = schedule.get("version") if schedule is not None else None
    # The firmware resends its last X-Ota-Result on every poll
    # until a 200 response parses it, so a late or duplicate
    # delivery is routine, not an edge case. Attribute this
    # event to the *current* schedule only when the reported
    # version actually matches it -- otherwise this is a result
    # for a schedule the operator has since replaced or
    # cancelled (or the same result outrunning its own 200), and
    # crediting it to whatever schedule happens to be current
    # now would move that unrelated schedule's attempt counter
    # or clear it outright.
    event_schedule_id = schedule_id if result_version == schedule_version else None
    # Every reported result counts as an attempt, even when it
    # repeats the previous one exactly. A repeat can be the same
    # report resent because its response was lost, or a genuine
    # new attempt that failed the same way; both arrive between
    # two offers, so they cannot be told apart here. Counting
    # both errs towards failing a release one attempt early,
    # which the operator can reschedule, rather than never
    # reaching MAX_ATTEMPTS and re-offering a bad image on every
    # wake.
    next_seq += 1
    entry["events"].append({
        "seq": next_seq, "at": _utc_now_iso(), "kind": "result",
        "schedule_id": event_schedule_id, "token": token, "version": result_version,
    })
    return next_seq


def _record_device_report_and_offer(
        state_dir, headers, image_url_scheme, host, device_state_dir=None,
        hardware_type=_UNSET, withhold_offer=False, battery_mv=None,
        battery_min_mv=None):
    """The single call GET /device/v1/display makes for the whole OTA
    offer contract: parse this request's X-Fw-Version/X-Ota-Result,
    resolve which device sent it, update firmware/device_report.json
    (fw_version/reported_at, a "result" event), compute the offer from
    the now-current entry, and -- when an offer results -- record an
    "offered" event for it before returning, so a schedule the device
    has just been offered is no longer cancellable from that instant.
    Any failure raised by the write below is the caller's to treat as
    no offer, never an error response; the registry/device-report reads
    this function makes are already tolerant and never raise. The OTA
    registry and device report always live under `state_dir`;
    `device_state_dir` (default `state_dir`) only supplies the device's
    own battery-low flag and quiet-hours window. `hardware_type` (default:
    resolved here) lets the display path resolve it once; `withhold_offer`
    skips the offer while still recording the report. `battery_mv` is this
    request's own reading (None when absent) and `battery_min_mv` the
    profile level a recommended release needs (default: the recover level).
    """
    fw_version = parse_fw_version_header(headers.get("X-Fw-Version"))
    ota_result = parse_ota_result_header(headers.get("X-Ota-Result"))
    auth = headers.get("Authorization", "")
    presented = auth[len("Bearer "):] if auth.startswith("Bearer ") else None
    device_id = _resolve_device_id(
        {"tokens": effective_tokens(state_dir)}, presented)
    if device_id is None:
        return None
    # Resolved once per poll, before any lock is taken: the SQLite read
    # must not run while registry_lock or the report lock is held.
    if hardware_type is _UNSET:
        hardware_type = resolve_hardware_type(state_dir, device_id)
    base_url = "%s://%s" % (image_url_scheme, host)
    # The frame's own update settings: one fail-open read per poll (an
    # unreadable file reads as automatic), also outside every lock.
    frame_dir = state_dir if device_state_dir is None else device_state_dir
    settings = update_settings.offer_settings(
        device_config.load_device_config(frame_dir), time.time())

    # registry_lock is taken first, _device_report_lock second -- the
    # same lock server.firmware.registry's own writers (schedule_release,
    # cancel_schedule, apply_reconcile) already hold for their whole
    # read-modify-write. Loading the registry *inside* this lock, instead
    # of before it as before, is what makes the offer decision below
    # atomic with the companion's cancel/replace decision: without this,
    # byos could read a schedule the companion has just cancelled, decide
    # to offer it anyway, and only then write the "offered" event that
    # would have made cancel_schedule() refuse -- the operator would see
    # "cancelled" while the frame still gets flashed. LockBusy propagates
    # to the caller as an OSError (it subclasses TimeoutError, which is
    # already an OSError subclass), which the GET handler already treats
    # as "no offer this poll", never a 500.
    with firmware_registry.registry_lock(state_dir), _device_report_lock:
        registry = _registry_for_type(state_dir, hardware_type)
        battery_low_active = read_battery_low_active(frame_dir)

        device_report = firmware_registry.load_device_report(state_dir)
        devices = device_report["devices"]
        recorded = devices.get(device_id)
        entry = recorded or {"fw_version": None, "reported_at": None, "events": []}
        next_seq = _next_event_seq(device_report, registry)
        changed = _stamp_hardware_type(entry, hardware_type, recorded is not None)

        if fw_version is not None:
            entry["fw_version"] = fw_version
            entry["reported_at"] = _utc_now_iso()
            changed = True

        if ota_result is not None:
            next_seq = _append_result_event(entry, next_seq, registry, ota_result)
            changed = True

        decision = offer_policy.OfferDecision(None, "no_target", None, None)
        if not withhold_offer:
            decision = _offer_for_type(
                registry, entry, device_id, hardware_type, base_url,
                battery_mv=battery_mv, battery_low_active=battery_low_active,
                battery_min_mv=(
                    BATTERY_CRITICAL_RECOVER_MV if battery_min_mv is None
                    else battery_min_mv),
                in_quiet_hours=settings.in_quiet_hours,
                update_mode=settings.mode, accepted_version=settings.accepted_version)
        offer = decision.offer
        if offer is not None:
            next_seq += 1
            schedule = registry.get("schedule")
            entry["events"].append({
                "seq": next_seq, "at": _utc_now_iso(), "kind": "offered",
                "schedule_id": (
                    schedule.get("id")
                    if decision.source == offer_policy.SOURCE_SCHEDULED and schedule is not None
                    else None),
                "token": None, "version": offer["version"],
            })
            changed = True

        if changed:
            entry["events"] = entry["events"][-_DEVICE_REPORT_EVENTS_KEEP:]
            devices[device_id] = entry
            device_report["next_seq"] = next_seq
            _write_device_report(state_dir, device_report)

    return offer


# Largest legitimate device body (a batched log upload); anything above
# this is refused with 413 before a single byte of it is read.
MAX_BODY_BYTES = 64 * 1024

# Applied to every accepted connection's socket (StreamRequestHandler.setup()
# reads this class attribute) so a client that stops sending mid-request -
# or never sends a request line at all - cannot pin a handler thread
# forever; main() overrides it from --request-timeout.
REQUEST_TIMEOUT_S = 15.0

# Sentinel Handler.read_body_json() returns after it has already answered
# 400/413 itself for a malformed or oversized Content-Length - the caller
# must return immediately without sending a second response.
_BAD_LENGTH = object()


# --- Pending and retired frames ----------------------------------------
#
# A registered frame nobody has claimed yet shows a pairing code; a retired
# frame shows a retired screen. Their images live under
# <state>/pairing/<pending id>/ (never a frame's own img/, which is pruned to
# a handful of files), and nothing here writes a frame's battery_state.json,
# poll_state.json or its directory.
_PENDING_IMG_PATH_RE = re.compile(r"\A/img/(p_[0-9a-f]{8})/([0-9a-f]{64})\.bin\Z")
PAIRING_PANEL = "panel.bin"
RETIRED_PANEL = "retired-r%d.bin" % pairing_image.RETIRED_SCREEN_REVISION
LEGACY_RETIRED_PANEL = "retired.bin"


def _read_panel(path, expected_bytes):
    """The panel file's bytes, or None when missing or the wrong size."""
    try:
        with open(path, "rb") as fh:
            image = fh.read()
    except OSError:
        return None
    return image if len(image) == expected_bytes else None


def _remove_quietly(path):
    try:
        os.remove(path)
    except OSError:
        pass


def _write_pairing_panel(directory, name, image):
    os.makedirs(directory, mode=0o700, exist_ok=True)
    _atomic_write(os.path.join(directory, name), image, 0o600)


def _issue_pairing_code(conn, directory, row, profile, name, now,
                        render=pairing_image.render_pairing_image):
    """Generate a code, render it with `render(profile, code)` into the
    pending frame's panel file `name` (drawn with `profile`, the frame's own
    window included), store only its salted hash and audit the issue; return
    the panel bytes. The plaintext code exists only here and in the pixels.
    """
    pending_id = row["id"]
    code = pairing_code.generate_code()
    salt = pairing_code.new_salt()
    image = render(profile, code)
    _write_pairing_panel(directory, name, image)
    expires_at = now + pairing_code.CODE_TTL_S
    fleet_db.issue_pending_code(
        conn, pending_id, salt, pairing_code.hash_code(salt, code), expires_at)
    fleet_db.audit_append(
        conn, fleet_db.AuditActor(None, "frame:%s" % pending_id, None),
        "pairing.issue", "pending", pending_id, "ok",
        {"expires_at": expires_at}, now)
    return image


def _retired_panel(directory, profile, margins):
    """The retired screen drawn in the frame's own window, cached under a name
    that carries the window; a changed window renders it again."""
    name = byos_calibration.window_name(RETIRED_PANEL, margins)
    image = _read_panel(os.path.join(directory, name), (profile.width // 2) * profile.height)
    if image is None:
        drawn = frame_window.resolve_profile(profile, margins)
        image = pairing_image.render_retired_image(drawn)
        _write_pairing_panel(directory, name, image)
        byos_calibration.remove_other_windows(directory, RETIRED_PANEL, name)
        _remove_quietly(os.path.join(directory, LEGACY_RETIRED_PANEL))
    return image


def _pairing_panel(conn, directory, current, profile, margins, now):
    """The pairing screen drawn in the frame's own window, or for a frame
    prepared for the getting-started wizard its "scan this new code"
    screen, whose QR code carries the same code. A live, unexpired code is
    never re-issued while its screen for the current window exists; when the
    window has changed the old picture cannot be redrawn (the code is not
    kept), so a new code is issued in the new window.
    """
    wizard = bool(current["for_wizard"])
    base = byos_wizard.SCAN_PANEL if wizard else PAIRING_PANEL
    render = byos_wizard.render_pending if wizard else pairing_image.render_pairing_image
    name = byos_calibration.window_name(base, margins)
    expires_at = current["code_expires_at"]
    image = None
    if current["code_hash"] is not None and expires_at is not None and expires_at > now:
        image = _read_panel(os.path.join(directory, name), (profile.width // 2) * profile.height)
    if image is None:
        drawn = frame_window.resolve_profile(profile, margins)
        image = _issue_pairing_code(conn, directory, current, drawn, name, now, render)
        byos_calibration.remove_other_windows(directory, base, name)
    return image


def _calibration_panel(directory, profile):
    """The calibration screen of a pending frame's type, cached in its
    pairing directory under a name that carries the screen's design."""
    name = byos_calibration.calibration_file_name()
    image = _read_panel(os.path.join(directory, name), (profile.width // 2) * profile.height)
    if image is None:
        image = byos_calibration.calibration_panel(profile)
        _write_pairing_panel(directory, name, image)
    return image


def _pending_panel(state_dir, row, profile, now, battery_mv, fw_version, new_network=False):
    """(panel bytes, sleep_s) for a pending or retired frame, or None when
    the row was claimed or removed since it was read. A pending frame whose
    calibration record is active is served the calibration screen (its first
    fetch starts the 30 minutes) with a sleep of at most 60 s; a retired frame
    never is. Otherwise a live, unexpired code is never re-issued, so the
    image hash is stable until it expires. A frame prepared for the
    getting-started wizard that checks in over a network just entered on its
    setup page (`new_network`) starts its fast check-ins
    (`server.wizard_fast`).
    """
    directory = fleet_ops.pairing_dir(state_dir, row["id"])
    conn = fleet_db.connect(state_dir, create=False)
    try:
        with fleet_db.transaction(conn):
            current = fleet_db.get_pending(conn, row["id"])
            if current is None:
                return None
            fleet_db.touch_pending(conn, row["id"], now, battery_mv, fw_version)
            state = byos_calibration.frame_state(conn, current["mac"], profile, now)
            if current["status"] == fleet_db.PENDING_STATUS_RETIRED:
                return _retired_panel(directory, profile, state.margins), \
                    pairing_code.RETIRED_SLEEP_S
            if state.mode.state != byos_calibration.MODE_OFF:
                byos_calibration.mark_first_fetch(conn, current["mac"], now)
                return _calibration_panel(directory, profile), \
                    byos_calibration.capped_sleep_s(pairing_code.PENDING_SLEEP_S, state.mode)
            return _pairing_panel(conn, directory, current, profile, state.margins, now), \
                _pending_sleep_s(directory, current, new_network, now)
    finally:
        conn.close()


def _pending_sleep_s(directory, current, new_network, now):
    """The pairing screen's sleep_s, shortened during a wizard frame's fast
    check-ins. Never raises: a window start that cannot be written costs
    only the fast check-ins."""
    if not current["for_wizard"]:
        return pairing_code.PENDING_SLEEP_S
    if new_network:
        try:
            wizard_fast.note_new_network(directory, now)
        except OSError:
            pass
    return wizard_fast.pending_sleep_s(directory, pairing_code.PENDING_SLEEP_S, now)


def _joined_new_network(headers):
    """True when this check-in's X-Diag says it came over a network just
    entered on the frame's setup page."""
    report = diag_report.parse_diag(headers.get("X-Diag"))
    return report is not None and report.columns.get("diag_wifi_new") == 1


def _pending_response(args, headers, row):
    """(http_status, payload) for a display poll by a pending or retired
    frame: the same six keys as a registered frame's answer.
    """
    try:
        profile = hardware.get_profile(row["hardware_type"], os.environ)
        panel = _pending_panel(
            args.state_dir, row, profile, int(time.time()),
            parse_battery_mv(headers.get("X-Battery-Mv")),
            parse_fw_version_header(headers.get("X-Fw-Version")),
            _joined_new_network(headers))
    except (hardware.UnknownHardwareType, TypeError, ValueError,
            fleet_db.FleetDbError, sqlite3.Error, OSError):
        return 503, {"detail": "device state unavailable"}
    if panel is None:
        return 503, {"detail": "device state unavailable"}
    image, sleep_s = panel
    announced = headers.get("X-Img-Fmt")
    if claim_contradicts(headers.get("X-Hw-Type"), row["hardware_type"]):
        announced = None
    served = _served_image(announced, image, profile.width, profile.height)
    digest = hashlib.sha256(served).hexdigest()
    directory = fleet_ops.pairing_dir(args.state_dir, row["id"])
    try:
        _publish_image(directory, digest, served)
    except OSError:
        return 503, {"detail": "image unavailable"}
    host = headers.get("Host", "localhost")
    return 200, {
        "image_url": "%s://%s/img/%s/%s.bin" % (
            args.image_url_scheme, host, row["id"], digest),
        "image_hash": "sha256:" + digest,
        "sleep_s": sleep_s,
        "firmware": None,
        "reset": False,
        "led_enabled": True,
    }


def _fast_sleep_s(state_dir, sleep_s):
    """`sleep_s` shortened by the fast check-ins: the getting-started
    wizard's window (`server.wizard_fast`) and the reactive window armed by
    a visit or an action (`server.fast_checkins`). The reactive window is
    off while poll_cycle's battery-low latch is set, so a low battery keeps
    its normal cadence."""
    sleep_s = wizard_fast.claimed_sleep_s(state_dir, sleep_s)
    if read_battery_low_active(state_dir):
        return sleep_s
    return fast_checkins.window_sleep_s(state_dir, sleep_s)


def _composed_sleep_s(ctx, default_s, battery_mv, mode):
    """sleep_s for a registered frame's display answer. It composes, in
    order: the saved wake_interval_s (falling back to the --sleep default;
    the check-interval experiment's value while it is active), capped at
    60 s while the calibration record is active, the flat off-state cadence
    while display_enabled is false, shortened by the fast check-ins (the
    wizard's and the reactive window, which therefore also apply with the
    display off), then the flat parked cadence while poll_cycle's
    battery-empty hold is active (unless this poll's own battery_mv already
    reports recovery), and the quiet-hours extension.
    Composition order is load-bearing: the cap shortens the base interval
    only, and the battery-empty hold and quiet hours come after the fast
    check-ins so they keep their own sleep - see each function's own
    docstring above; do not reorder.
    """
    base_s = byos_calibration.capped_sleep_s(
        base_sleep_s(ctx.state_dir, default_s, battery_mv), mode)
    fast_s = _fast_sleep_s(ctx.state_dir, display_off_sleep_s(base_s, ctx.state_dir))
    return quiet_hours_sleep_s(
        battery_critical_sleep_s(fast_s, ctx.state_dir, battery_mv, ctx.recover_mv),
        ctx.state_dir)


class Handler(BaseHTTPRequestHandler):
    server_version = "flightportrait-byos-example"
    args: Any = None
    timeout = REQUEST_TIMEOUT_S

    def send_json(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def read_body_json(self):
        """Return the parsed JSON body, None for a body that is present
        but not valid UTF-8 JSON (or one whose nesting recurses past the
        decoder's limit), or the _BAD_LENGTH sentinel after already
        answering 400/413 for a malformed or oversized Content-Length -
        the body is never read in that case (an unbounded negative
        length would otherwise read to EOF and block; an oversized
        body's unread tail would otherwise be parsed as the start of the
        next request), and self.close_connection is set so the
        connection is not reused after either error.
        """
        raw_length = self.headers.get("Content-Length")
        if raw_length is None:
            length = 0
        else:
            try:
                length = int(raw_length)
            except ValueError:
                length = -1
            if length < 0:
                self.close_connection = True
                self.send_json(400, {"detail": "bad content-length"})
                return _BAD_LENGTH
            if length > MAX_BODY_BYTES:
                self.close_connection = True
                self.send_json(413, {"detail": "body too large"})
                return _BAD_LENGTH
        try:
            return json.loads(self.rfile.read(length).decode())
        except (ValueError, UnicodeDecodeError, RecursionError):
            return None

    def bearer_ok(self):
        """True iff the presented bearer token equals one of the stored
        tokens. Every stored token is compared with hmac.compare_digest
        (no early exit on the first mismatch, so the check's timing does
        not depend on which token index would have matched), both sides
        encoded with UTF-8/surrogateescape so a non-ASCII presented value
        (an already-decoded str; the header block itself is parsed as
        Latin-1, so no byte sequence a client sends can raise here)
        degrades to "no match" instead of raising.
        """
        auth = self.headers.get("Authorization", "")
        if not auth.startswith("Bearer "):
            return False
        presented = auth[len("Bearer "):].encode("utf-8", "surrogateescape")
        matched = False
        candidates = effective_tokens(self.args.state_dir)
        for stored in list(candidates.values()):
            stored_bytes = stored.encode("utf-8", "surrogateescape")
            if hmac.compare_digest(presented, stored_bytes):
                matched = True
        return matched

    def log_telemetry(self):
        parts = []
        for h in ("X-Fw-Version", "X-Boot-Reason", "X-Rssi",
                  "X-Battery-Mv", "X-Ota-Result"):
            v = self.headers.get(h)
            if v:
                parts.append("%s=%s" % (h, v))
        if parts:
            print("  telemetry:", " ".join(parts))

    def do_POST(self):
        if self.path == "/device/v1/setup":
            body = self.read_body_json()
            if body is _BAD_LENGTH:
                return None  # read_body_json() already answered 400/413
            status, payload = _enrol(self.args.state_dir, body)
            return self.send_json(status, payload)
        if self.path == "/device/v1/log":
            if not self.bearer_ok():
                return self.send_json(401, {"detail": "unknown token"})
            body = self.read_body_json()
            if body is _BAD_LENGTH:
                return None  # read_body_json() already answered 400/413
            if not isinstance(body, dict) or \
                    not isinstance(body.get("logs"), list):
                return self.send_json(422, {"detail": "bad body"})
            self.log_telemetry()
            for entry in body["logs"]:
                if not isinstance(entry, dict):
                    # A hostile or buggy client's non-dict entry (int,
                    # str, null, ...) is skipped, never raised on - entry.get
                    # below would otherwise crash the whole request.
                    continue
                print("  frame log [%s] %s (ts=%s)"
                      % (entry.get("level", "error"),
                         entry.get("message", ""), entry.get("ts")))
            return self.send_json(200, {"ok": True})
        return self.send_json(404, {"detail": "unknown endpoint"})

    def do_GET(self):
        if self.path == "/device/v1/display":
            return self._handle_display()
        match = _DEVICE_IMG_PATH_RE.match(self.path)
        if match is not None:
            return self._serve_device_image(match.group(1), match.group(2))
        match = _PENDING_IMG_PATH_RE.match(self.path)
        if match is not None:
            return self._serve_pending_image(match.group(1), match.group(2))
        match = _FW_PATH_RE.match(self.path)
        if match is not None:
            return self._serve_firmware_image(match.group(1))
        return self.send_json(404, {"detail": "unknown endpoint"})

    def _serve_image_file(self, img_dir, digest):
        """Send img_dir/<digest>.bin, or the unknown-image 404."""
        path = os.path.join(img_dir, "%s.bin" % digest)
        try:
            with open(path, "rb") as fh:
                image = fh.read()
        except OSError:
            return self.send_json(404, {"detail": "unknown image"})
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(len(image)))
        self.end_headers()
        self.wfile.write(image)
        return None

    def _serve_device_image(self, device_id, digest):
        """GET /img/<device id>/<sha>.bin: only that device's own
        img/ directory is read. The id must have a fleet.db row whose
        state_path is a devices/ directory; every failure is the same 404.
        """
        row = _fleet_row(self.args.state_dir, _row_by_id(device_id))
        if row is _FLEET_UNAVAILABLE or row is None:
            return self.send_json(404, {"detail": "unknown image"})
        try:
            directory = device_dirs.resolve_state_dir(
                self.args.state_dir, row["state_path"])
        except (ValueError, TypeError, OSError):
            return self.send_json(404, {"detail": "unknown image"})
        return self._serve_image_file(_img_dir(directory), digest)

    def _serve_pending_image(self, pending_id, digest):
        """GET /img/<pending id>/<sha>.bin: only that pending or retired
        frame's own pairing/<id>/img/ directory, and only while its row
        exists; every failure is the same 404.
        """
        row = _fleet_row(
            self.args.state_dir,
            lambda conn: fleet_db.get_pending(conn, pending_id))
        if row is _FLEET_UNAVAILABLE or row is None:
            return self.send_json(404, {"detail": "unknown image"})
        directory = fleet_ops.pairing_dir(self.args.state_dir, pending_id)
        return self._serve_image_file(_img_dir(directory), digest)

    def _handle_pending_display(self, row):
        status, payload = _pending_response(self.args, self.headers, row)
        return self.send_json(status, payload)

    def _handle_display(self):
        mac = _authenticate_device(self.headers, self.args.state_dir)
        if mac is None:
            return self.send_json(401, {"detail": "unknown token"})
        ctx = _device_context(self.args, mac)
        if ctx is _NO_DEVICE:
            return self.send_json(401, {"detail": "unknown token"})
        if ctx is _STATE_UNAVAILABLE:
            return self.send_json(503, {"detail": "device state unavailable"})
        if isinstance(ctx, PendingContext):
            return self._handle_pending_display(ctx.row)
        self.log_telemetry()
        # Strictly after the authentication gate above, so an
        # unauthenticated or wrong-token caller can never pin a
        # victim frame's panel into a permanent low-battery warning.
        # A telemetry side-effect must never turn a healthy panel
        # poll into a 500 - a full or read-only state directory
        # degrades to "no battery signal", which server/poll_cycle.py
        # already treats as legitimate.
        battery_mv = parse_battery_mv(self.headers.get("X-Battery-Mv"))
        if battery_mv is not None:
            try:
                save_battery_state(ctx.state_dir, battery_mv)
            except OSError:
                pass
        mode = byos_calibration.mode_for(self.args.state_dir, ctx.mac, int(time.time()))
        try:
            with open(ctx.image_path, "rb") as fh:
                image = fh.read()
        except OSError:
            return self.send_json(503, {"detail": "image unreadable"})
        if len(image) != ctx.expected_bytes:
            return self.send_json(503, {"detail": "image wrong size"})
        resolved = resolve_hardware_type(self.args.state_dir, ctx.mac)
        contradiction = claim_contradicts(self.headers.get("X-Hw-Type"), resolved)
        announced = self.headers.get("X-Img-Fmt")
        if contradiction:
            announced = None
            _log_claim_mismatch_once(ctx.mac, self.headers.get("X-Hw-Type"))
        image, mark_banded, band = _result_band(
            self.args.state_dir, ctx, self.headers, resolved, image, mode)
        image, mark_banded = _wizard_screen(
            self.args.state_dir, ctx, resolved, image, mark_banded, mode)
        served = _served_image(announced, image, ctx.width, ctx.height)
        digest = hashlib.sha256(served).hexdigest()
        try:
            _publish_image(ctx.state_dir, digest, served)
        except OSError:
            return self.send_json(503, {"detail": "image unavailable"})
        byos_calibration.note_registered_fetch(
            self.args.state_dir, ctx.mac, mode, image, resolved, int(time.time()))
        host = self.headers.get("Host", "localhost")
        try:
            offer = _record_device_report_and_offer(
                self.args.state_dir, self.headers,
                self.args.image_url_scheme, host, ctx.state_dir,
                hardware_type=resolved, withhold_offer=contradiction,
                battery_mv=battery_mv, battery_min_mv=ctx.recover_mv)
        except OSError:
            # A full or read-only state dir degrades to "no offer",
            # never a 500 - the panel poll above already succeeded
            # and must still be answered.
            offer = None
        image_path = "/img/%s/%s.bin" % (ctx.device_id, digest)
        _record_device_health(ctx.state_dir, self.headers, battery_mv)
        body = {
            "image_url": "%s://%s%s" % (
                self.args.image_url_scheme, host, image_path),
            "image_hash": "sha256:" + digest,
            "sleep_s": wifi_setup_result.band_sleep_s(
                band, _composed_sleep_s(ctx, self.args.sleep, battery_mv, mode)),
            # The offered release, decided by
            # server/firmware/offer_policy.py's decide_offer(): the
            # operator's scheduled release (which reaches the frame at its
            # next wake whatever the display/quiet-hours mode) or the
            # recommended release of the frame's type (held back inside
            # quiet hours and below the battery level). Neither goes
            # through quiet_hours_sleep_s()/display_off_sleep_s() above.
            "firmware": offer,
            "reset": False,
            # The bring-up LED toggle, from the device's own
            # device_config.json (server/device_config.py).
            "led_enabled": read_led_enabled(ctx.state_dir),
        }
        fw_version = parse_fw_version_header(self.headers.get("X-Fw-Version"))
        # Only for a firmware that draws its setup screens from it, so older
        # firmware sees the answer it always did.
        if versions.has_capability(fw_version, SETUP_PANEL_CAPABILITY):
            body["panel"] = _panel_prefs(self.args.state_dir, ctx, resolved)
        # The site's "Change Wi-Fi" request, sent once and only to a
        # firmware that can open its setup page; the key is absent
        # otherwise, so older firmware sees the answer it always did.
        if wifi_setup_request.take(ctx.state_dir, fw_version):
            body["wifi_setup"] = True
        if mark_banded is not None:
            mark_banded()
        return self.send_json(200, body)

    def _serve_firmware_image(self, sha256):
        """Stream firmware/<sha>.bin for a `sha256` that is both a
        release registered in the legacy document or any available type's
        document and a regular file on disk
        within MAX_IMAGE_BYTES - anything else gets the same 404 body
        the /img/ route above already uses. No authentication, matching
        /img/'s own rule: release images are signed and carry no
        credential, so they are not secret.
        """
        if not _is_registered_release(self.args.state_dir, sha256):
            return self.send_json(404, {"detail": "unknown image"})
        path = firmware_registry.firmware_image_path(self.args.state_dir, sha256)
        try:
            file_stat = os.stat(path)
        except OSError:
            return self.send_json(404, {"detail": "unknown image"})
        if not stat.S_ISREG(file_stat.st_mode) or file_stat.st_size > firmware_registry.MAX_IMAGE_BYTES:
            return self.send_json(404, {"detail": "unknown image"})
        try:
            fh = open(path, "rb")
        except OSError:
            return self.send_json(404, {"detail": "unknown image"})
        try:
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(file_stat.st_size))
            self.end_headers()
            while True:
                chunk = fh.read(_FW_STREAM_CHUNK_BYTES)
                if not chunk:
                    break
                self.wfile.write(chunk)
        finally:
            fh.close()
        return None

    def log_message(self, fmt, *fmt_args):
        # getattr, not self.command/self.path directly: a TimeoutError
        # raised while reading the request line itself (a client that
        # connects and sends nothing) is caught by
        # BaseHTTPRequestHandler.handle_one_request() before
        # parse_request() ever runs, so this instance may have neither
        # attribute yet - a direct reference would turn that timeout log
        # into an unhandled AttributeError.
        print("%s %s" % (getattr(self, "command", None), getattr(self, "path", "")))


def check_fleet(state_dir):
    """Read-only check behind --check-fleet: print one status line and
    return the exit code, 0 only when the device server can serve frames.

    It runs `_fleet_view`, the exact view every frame request uses, so it
    fails exactly when frames would be refused. Like every `_fleet_view`
    call it records the same status the running server writes to
    fleet_status.json. The line holds a status word (`ok`, `absent`, or
    `fault` and the error class name), never a row, a token or a MAC.
    """
    with contextlib.redirect_stdout(io.StringIO()):
        view = _fleet_view(state_dir)
    if view is not None:
        print("fleet.db %s" % fleet_db.STATUS_OK)
        return 0
    status, detail = _fleet_status_cache.get(
        state_dir, (fleet_db.STATUS_ABSENT, ""))
    print(("fleet.db %s %s" % (status, detail)).rstrip())
    return 1


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--image", default=None,
                    help="accepted and ignored: every frame serves the "
                         "panel.bin of its own directory")
    ap.add_argument("--check-fleet", action="store_true",
                    help="print one line saying whether this release can "
                         "read fleet.db, exit 0 only when it can serve "
                         "frames from it, and do not start the server")
    ap.add_argument("--port", type=int, default=8642)
    ap.add_argument("--bind", default="0.0.0.0",
                    help="address to listen on (default: 0.0.0.0, for the "
                         "LAN stub flow). Production passes 127.0.0.1 "
                         "because Caddy on loopback is the only intended "
                         "client.")
    ap.add_argument("--secret", default="",
                    help="retired: ignored; enrolment uses the per-device "
                         "registry in fleet.db")
    ap.add_argument("--sleep", type=int, default=3600,
                    help="sleep_s handed to the frame (default 3600)")
    ap.add_argument("--state-dir", default=None,
                    help="state directory holding fleet.db "
                         "(default: the directory containing this script)")
    ap.add_argument("--image-url-scheme", choices=["http", "https"],
                    default="http",
                    help="scheme advertised in the /device/v1/display "
                         "response's image_url (default: http). Leave at "
                         "http for the local Phase 1 stub flow on the LAN; "
                         "set to https for a deployment fronted by a "
                         "TLS-terminating reverse proxy (e.g. Caddy), so "
                         "the panel download is not silently downgraded "
                         "to plaintext.")
    ap.add_argument("--request-timeout", type=float, default=REQUEST_TIMEOUT_S,
                    help="seconds before a connected-but-stalled client's "
                         "socket is closed (default: %(default)s)")
    args = ap.parse_args()
    if args.state_dir is None:
        args.state_dir = os.path.dirname(os.path.abspath(__file__))
    if args.check_fleet:
        sys.exit(check_fleet(args.state_dir))
    if args.secret:
        # Accepted-and-ignored rather than removed outright, so a systemd
        # unit still passing the old flag (mid-migration) starts cleanly
        # instead of crash-looping on an unrecognized argument.
        print("WARNING: --secret is retired and grants nothing; register "
              "devices with stub-server/fleet_cli.py instead (writes "
              "fleet.db in --state-dir)", file=sys.stderr)
    cast("io.TextIOWrapper", sys.stdout).reconfigure(line_buffering=True)

    Handler.args = args
    _fleet_view(args.state_dir)
    Handler.timeout = args.request_timeout
    server = ThreadingHTTPServer((args.bind, args.port), Handler)
    print("serving frames from %s on %s:%d — point the frame at http://<this-host>:%d"
          % (args.state_dir, args.bind, args.port, args.port))
    server.serve_forever()


if __name__ == "__main__":
    main()
