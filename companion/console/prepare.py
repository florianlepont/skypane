# SPDX-License-Identifier: AGPL-3.0-only
"""Admin console routes for preparing a frame from the browser: the page, the
manifest and the bytes of a release's frame set, the verdict on the chip that
is plugged in, and the commit that registers it after its flash was verified.

Security invariants:
- Every route is administrator-only and both POSTs carry the anti-forgery
  token. A plain user and an anonymous caller never reach a handler.
- The enrolment secret never reaches the server. The commit carries only the
  SHA-256 of its hex text; no answer, audit row or log line repeats it.
- Whether a chip may be written is decided here, before any write and again
  inside the commit transaction. A chip that reports the live frame's MAC, a
  registered, pending or retired frame is refused, and a database that cannot
  be read answers 503 so that nothing is authorised.
- A file is served only by the bare SHA-256 of a registered frame-set file or
  release image (`frame_set.file_path`); no path is built from request text.
- The address every frame calls comes from the `SKYPANE_DEVICE_BASE_URL`
  setting, is released only to the verdict answer and is never rendered in
  markup. An unset or invalid value is answered as absent.
- Handler answers are fixed strings: no request field or exception text is
  formatted into a response or a log line.
"""
import json
import os
import re
import sqlite3
import uuid
from urllib.parse import parse_qs, urlsplit

from companion import audit, route_types
from companion.pages import prepare_page
from companion.ui import base as ui_base
from companion import device_scope
from server import device_dirs, fleet_db, fleet_ops, hardware
from server.firmware import frame_set

PREPARE_PATH = prepare_page.PREPARE_ROUTE
MANIFEST_PATH = PREPARE_PATH + "/manifest"
FILES_PREFIX = PREPARE_PATH + "/files/"
FILES_SUFFIX = ".bin"
CHECK_PATH = PREPARE_PATH + "/check"
COMMIT_PATH = PREPARE_PATH + "/commit"
STATUS_PREFIX = PREPARE_PATH + "/status/"

DEVICE_BASE_URL_ENV = "SKYPANE_DEVICE_BASE_URL"
# Mirrors firmware/main/api_base.h (128 bytes including the NUL).
_API_BASE_MAX_BYTES = 127
_API_BASE_RE = re.compile(r"https://[!#-+\--~]+")

_CSRF_FIELD = "csrf_token"
_CHECK_FIELDS = frozenset({_CSRF_FIELD, "mac", "hardware_type", "release"})
_COMMIT_FIELDS = _CHECK_FIELDS | {"secret_sha256"}
_HASH_RE = re.compile(r"[0-9a-f]{64}")
_JSON_TYPE = "application/json; charset=utf-8"
_BINARY_TYPE = "application/octet-stream"

_INVALID = {"error": "invalid_request"}
_UNAVAILABLE = {"error": "unavailable"}


def device_api_base(environ=None):
    """The address frames call, or None when the setting is absent or not
    usable: `https://`, at most 127 bytes, printable ASCII without a comma,
    a space or a double quote (the same rules `firmware/provision.sh`
    applies, kept narrower for an address)."""
    value = (os.environ if environ is None else environ).get(DEVICE_BASE_URL_ENV, "")
    if len(value) > _API_BASE_MAX_BYTES or not value.isascii():
        return None
    return value if _API_BASE_RE.fullmatch(value) else None


def _json(h, status, payload):
    h.send_bytes(status, _JSON_TYPE, json.dumps(payload, separators=(",", ":")).encode("utf-8"))


def _flashable(state_dir, hardware_type, release):
    listing = frame_set.available_releases(state_dir).get(hardware_type, [])
    return any(item["version"] == release for item in listing)


def _labels(releases):
    return {key: hardware.get_profile(key).label for key in releases}


def handle_page(h, m):
    from companion.console import routes as console_routes
    releases = frame_set.available_releases(h.args.state_dir)
    urls = {
        "manifestUrl": MANIFEST_PATH, "filesPrefix": FILES_PREFIX,
        "filesSuffix": FILES_SUFFIX, "checkUrl": CHECK_PATH, "commitUrl": COMMIT_PATH,
    }
    return h._console_page(
        console_routes.FLEET_ROUTE, prepare_page.TITLE,
        lambda: prepare_page.render(releases, _labels(releases), urls),
        prepare_page.PURPOSE, scripts=(ui_base.FRAME_PREP_BOOT_SCRIPT_SRC,))


def handle_manifest(h, m):
    query = parse_qs(urlsplit(h.path).query)
    hardware_type = (query.get("type") or [""])[0]
    release = (query.get("release") or [""])[0]
    manifest = None
    if _flashable(h.args.state_dir, hardware_type, release):
        manifest = frame_set.manifest(h.args.state_dir, hardware_type, release)
    if manifest is None:
        return _json(h, 404, _UNAVAILABLE)
    return _json(h, 200, manifest)


def handle_file(h, m):
    path = frame_set.file_path(h.args.state_dir, m.captured)
    data = None
    if path is not None:
        try:
            with open(path, "rb") as handle:
                data = handle.read()
        except OSError:
            data = None
    if data is None:
        return _json(h, 404, _UNAVAILABLE)
    return h.send_bytes(200, _BINARY_TYPE, data)


def _request_fields(h, allowed):
    """The posted fields, or None when one is missing or unexpected (checked
    on the names before any value is read)."""
    form = h.read_form()
    if set(form) != allowed:
        return None
    return form


def _checked_request(h, allowed):
    """(mac, hardware type, release, form) of a well-formed request, else
    None. The type and release must be a flashable pair."""
    form = _request_fields(h, allowed)
    if form is None:
        return None
    mac = form["mac"].strip().lower()
    hardware_type, release = form["hardware_type"], form["release"]
    if not fleet_db.is_mac(mac) or not _flashable(h.args.state_dir, hardware_type, release):
        return None
    return mac, hardware_type, release, form


def handle_check(h, m):
    request = _checked_request(h, _CHECK_FIELDS)
    if request is None:
        return _json(h, 400, _INVALID)
    mac, hardware_type, _release, _form = request
    try:
        conn = fleet_db.connect(h.args.state_dir)
        try:
            verdict = fleet_ops.prepare_verdict(conn, h.args.state_dir, mac, hardware_type)
        finally:
            conn.close()
    except (sqlite3.Error, fleet_db.FleetDbError):
        return _json(h, 503, _UNAVAILABLE)
    return _json(h, 200, {"verdict": verdict.verdict, "api_base": device_api_base()})


def handle_commit(h, m):
    request = _checked_request(h, _COMMIT_FIELDS)
    if request is None or not _HASH_RE.fullmatch(request[3]["secret_sha256"]):
        return _json(h, 400, _INVALID)
    mac, hardware_type, release, form = request
    try:
        conn = fleet_db.connect(h.args.state_dir)
        try:
            done = fleet_ops.prepare_commit(
                conn, h.args.state_dir, mac, hardware_type, release,
                form["secret_sha256"], audit.actor_for(h))
        finally:
            conn.close()
    except fleet_ops.PrepareRefused as refusal:
        return _json(h, 409, {"error": "refused", "reason": refusal.reason})
    except (sqlite3.Error, fleet_db.FleetDbError):
        return _json(h, 503, _UNAVAILABLE)
    return _json(h, 200, {"label_id": done.label_id, "state": "waiting"})


def _label_id(text):
    """`text` when it is a lower-case canonical UUID, else None."""
    try:
        return text if str(uuid.UUID(text)) == text else None
    except ValueError:
        return None


def _registered_check_in(state_root, reading):
    """The epoch of a replaced registered frame's first check-in after the
    replacement, else None."""
    try:
        state_dir = device_dirs.resolve_state_dir(state_root, str(reading.state_path))
    except ValueError:
        return None
    last = device_scope.last_check_in_epoch(state_dir)
    if last is None or reading.since is None or last <= reading.since:
        return None
    return int(last)


def handle_status(h, m):
    label = _label_id(m.captured)
    reading = None
    if label is not None:
        try:
            conn = fleet_db.connect(h.args.state_dir)
            try:
                reading = fleet_ops.prepare_contact(conn, h.args.state_dir, label)
            finally:
                conn.close()
        except (sqlite3.Error, fleet_db.FleetDbError):
            return _json(h, 503, _UNAVAILABLE)
    if reading is None:
        return _json(h, 404, _UNAVAILABLE)
    state, firmware, seen = reading.kind, reading.fw_version, reading.seen_at
    if reading.kind == fleet_ops.CONTACT_REGISTERED:
        seen = _registered_check_in(h.args.state_dir, reading)
        state = fleet_ops.CONTACT_SEEN if seen is not None else fleet_ops.CONTACT_WAITING
    return _json(h, 200, {"state": state, "fw_version": firmware, "seen_at": seen})


ROUTES = (
    route_types.Route(
        "GET", route_types.Exact(PREPARE_PATH), handle_page, route_types.ADMIN_ONLY),
    route_types.Route(
        "GET", route_types.Exact(MANIFEST_PATH), handle_manifest, route_types.ADMIN_ONLY),
    route_types.Route(
        "GET", route_types.PrefixSuffix(FILES_PREFIX, FILES_SUFFIX), handle_file,
        route_types.ADMIN_ONLY),
    route_types.Route(
        "POST", route_types.Exact(CHECK_PATH), handle_check, route_types.ADMIN_ONLY,
        csrf=True),
    route_types.Route(
        "POST", route_types.Exact(COMMIT_PATH), handle_commit, route_types.ADMIN_ONLY,
        csrf=True),
    route_types.Route(
        "GET", route_types.PrefixSuffix(STATUS_PREFIX, ""), handle_status,
        route_types.ADMIN_ONLY),
)
