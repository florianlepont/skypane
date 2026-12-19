# SPDX-License-Identifier: AGPL-3.0-only
"""Admin console routes for preparing a frame from the browser: the page, the
manifest and the bytes of a release's frame set, the verdict on the chip that
is plugged in, the commit that registers it after its flash was verified and
the first-contact status of a prepared frame.

Security invariants:
- Every route is administrator-only and both POSTs carry the anti-forgery
  token. A plain user and an anonymous caller never reach a handler.
- The enrolment secret never reaches the server. The commit carries only the
  SHA-256 of its hex text; no answer, audit row or log line repeats it. Each
  POST reads a fixed list of field names and refuses any other name (a secret,
  a network value, a replace flag) before a value is looked at.
- Whether a chip may be written is decided here, before any write and again
  inside the commit transaction. A chip that reports the live frame's MAC, a
  registered, pending or retired frame is refused, and a database that cannot
  be read answers 503 so that nothing is authorised. These routes never
  replace a frame.
- Refused attempts are counted per session and overall; a locked caller is
  answered 429 before the database is opened, so probing cannot grow the
  audit table.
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
import time
import uuid
from typing import NamedTuple
from urllib.parse import parse_qs, urlsplit

from companion import audit, device_scope, page_policy, route_types, throttle
from companion.console import pairing
from companion.pages import prepare_page, reset_page
from companion.ui import base as ui_base
from server import companion_origin, device_dirs, fleet_db, fleet_ops, frame_profile, hardware
from server.firmware import frame_set
from server.firmware import registry as firmware_registry

PREPARE_PATH = prepare_page.PREPARE_ROUTE
MANIFEST_PATH = PREPARE_PATH + "/manifest"
FILES_PREFIX = PREPARE_PATH + "/files/"
FILES_SUFFIX = ".bin"
CHECK_PATH = PREPARE_PATH + "/check"
COMMIT_PATH = PREPARE_PATH + "/commit"
STATUS_PREFIX = PREPARE_PATH + "/status/"
SELFTEST_PATH = PREPARE_PATH + "/selftest"

DEVICE_BASE_URL_ENV = "SKYPANE_DEVICE_BASE_URL"
# Mirrors firmware/main/api_base.h (128 bytes including the NUL).
_API_BASE_MAX_BYTES = 127
_API_BASE_RE = re.compile(r"https://[!#-+\--~]+")

# The only field names each POST reads. A name outside its list is refused
# before any value is looked at, so a secret, a network value or a replace
# flag cannot reach the operation, the audit log or the output. The reset
# routes build their own lists from the same pieces.
CSRF_FIELD = "csrf_token"
FRAME_FIELDS = frozenset({"mac", "hardware_type", "release"})
CHECK_FIELDS = FRAME_FIELDS | {CSRF_FIELD}
COMMIT_REQUIRED = FRAME_FIELDS | {"secret_sha256"}
# The SHA-256 of the frame's claim token: optional, so a page cached from an
# earlier release can still commit (that frame then has no claim token).
CLAIM_FIELD = "claim_sha256"
COMMIT_FIELDS = COMMIT_REQUIRED | {CSRF_FIELD, CLAIM_FIELD}
# What the frame shows (photo, plane or both): required by a preparation, with
# no default, and never read by a reset (its lists above stay without it).
PROFILE_FIELD = "profile"
PREPARE_COMMIT_REQUIRED = COMMIT_REQUIRED | {PROFILE_FIELD}
PREPARE_COMMIT_FIELDS = COMMIT_FIELDS | {PROFILE_FIELD}
PROFILE_REFUSED = {"error": "profile"}
_HASH_RE = re.compile(r"[0-9a-f]{64}")
HASH_RE = _HASH_RE
# The self-test line: the label of the frame just registered and one word per
# check. Any other name (a count, a voltage, a network, a secret) refuses the
# whole request before a value is read.
SELFTEST_REQUIRED = frozenset({"label_id"} | set(fleet_ops.SELFTEST_CHECKS))
SELFTEST_FIELDS = SELFTEST_REQUIRED | {CSRF_FIELD}

# Refused attempts (a refusing verdict, 400, 404 and 409 answers) are counted
# per session and overall. Accepted attempts and storage errors are not.
SESSION_LIMIT = 10
SESSION_LOCKOUT_S = 300
GLOBAL_LIMIT = 40
GLOBAL_LOCKOUT_S = 900
_GLOBAL_KEY = "frame-prepare"
_JSON_TYPE = "application/json; charset=utf-8"
_BINARY_TYPE = "application/octet-stream"

_INVALID = {"error": "invalid_request"}
INVALID = _INVALID
_UNAVAILABLE = {"error": "unavailable"}
_THROTTLED = {"error": "throttled"}


class RefusalThrottle:
    """A per-session and an overall lockout on refused attempts. A locked
    caller is answered before any database is opened."""

    def __init__(self, session_limit, session_lockout_s, global_limit, global_lockout_s,
                 clock=time.time):
        self._session = throttle.LockoutThrottle(
            session_limit, session_lockout_s, clock=clock)
        self._overall = throttle.LockoutThrottle(
            global_limit, global_lockout_s, clock=clock)

    def retry_after(self, key):
        """Whole seconds until `key` may try again, or 0."""
        return max(self._session.locked_for(key), self._overall.locked_for(_GLOBAL_KEY))

    def record(self, key):
        """Count one refused attempt against the session and overall buckets
        (neither short-circuits the other)."""
        self._session.record_failure(key)
        self._overall.record_failure(_GLOBAL_KEY)

    def reset(self):
        self._session.reset()
        self._overall.reset()


THROTTLE = RefusalThrottle(SESSION_LIMIT, SESSION_LOCKOUT_S, GLOBAL_LIMIT, GLOBAL_LOCKOUT_S)
# The self-test route counts its refusals apart from the preparation route's.
SELFTEST_THROTTLE = RefusalThrottle(
    SESSION_LIMIT, SESSION_LOCKOUT_S, GLOBAL_LIMIT, GLOBAL_LOCKOUT_S)


class Answer(NamedTuple):
    """The status and JSON body a route sends, and whether the attempt was
    refused (counted by the throttle)."""

    status: int
    payload: dict
    refused: bool = False


class Request(NamedTuple):
    """A well-formed request: the normalised MAC, a preparable hardware type,
    a flashable release and the posted form."""

    mac: str
    hardware_type: str
    release: str
    form: dict


def device_api_base(environ=None):
    """The address frames call, or None when the setting is absent or not
    usable: `https://`, at most 127 bytes, printable ASCII without a comma,
    a space or a double quote (the same rules `firmware/provision.sh`
    applies, kept narrower for an address)."""
    value = (os.environ if environ is None else environ).get(DEVICE_BASE_URL_ENV, "")
    if len(value) > _API_BASE_MAX_BYTES or not value.isascii():
        return None
    return value if _API_BASE_RE.fullmatch(value) else None


def _json(h, status, payload, extra_headers=()):
    body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    if not extra_headers:
        return h.send_bytes(status, _JSON_TYPE, body)
    h.send_response(status)
    h.send_header("Content-Type", _JSON_TYPE)
    h.send_header("Content-Length", str(len(body)))
    h.send_header("Cache-Control", "no-store")
    for name, value in extra_headers:
        h.send_header(name, value)
    h._send_hardening_headers()
    h.end_headers()
    h.wfile.write(body)


def _flashable(state_dir, hardware_type, release):
    listing = frame_set.available_releases(state_dir).get(hardware_type, [])
    return any(item["version"] == release for item in listing)


def _labels(releases):
    return {key: hardware.get_profile(key).label for key in releases}


def _packs(releases):
    """The standard battery pack, in mAh, recorded for each hardware type."""
    packs = {}
    for key in releases:
        pack = hardware.get_profile(key).pack
        if pack is not None:
            packs[key] = pack.nominal_mah
    return packs


def _recommended(state_dir, releases):
    """The version each hardware type's release policy recommends, for the
    types that have one (a registry that cannot be read has none)."""
    found = {}
    for hardware_type in releases:
        pointer = firmware_registry.load_registry(state_dir, hardware_type)["policy"]["recommended"]
        if pointer is not None:
            found[hardware_type] = pointer["version"]
    return found


def _type_name(hardware_type):
    profile = hardware.REGISTRY.get(hardware_type)
    return profile.label if profile is not None else hardware_type


def flow_view(h, check_url, commit_url):
    """What a flow page shows (this one or the reset page, which drives the
    same script): the releases that can be flashed, the addresses the script
    calls and whether the device address is usable. It is read now, so an
    edit of the setting followed by a restart of the companion is all it
    takes."""
    # The calibration routes module imports this one, so it is imported on use.
    from companion.console import prepare_calibration
    releases = frame_set.available_releases(h.args.state_dir)
    return prepare_page.PrepareView(
        releases=releases, labels=_labels(releases), packs=_packs(releases),
        urls={
            "manifestUrl": MANIFEST_PATH, "filesPrefix": FILES_PREFIX,
            "filesSuffix": FILES_SUFFIX, "checkUrl": check_url,
            "commitUrl": commit_url, "statusPrefix": prepare_page.STATUS_ROUTE_PREFIX,
            "labelPrefix": prepare_page.LABEL_ROUTE_PREFIX,
            "resetUrl": reset_page.RESET_ROUTE, "selftestUrl": SELFTEST_PATH,
            "calibrationPrefix": prepare_calibration.CALIBRATION_PREFIX,
            "calibrationUrl": prepare_calibration.CALIBRATION_PATH},
        address_set=device_api_base() is not None,
        recommended=_recommended(h.args.state_dir, releases))


def page_view(h):
    """What the Prepare a frame page shows for this request."""
    return flow_view(h, CHECK_PATH, COMMIT_PATH)


def handle_page(h, m):
    from companion.console import routes as console_routes
    view = page_view(h)
    return h._console_page(
        console_routes.FLEET_ROUTE, prepare_page.TITLE,
        lambda: prepare_page.render(view), prepare_page.PURPOSE,
        scripts=(ui_base.FRAME_PREP_BOOT_SCRIPT_SRC,) if prepare_page.interactive(view) else (),
        policy=page_policy.PREPARE_PAGE_POLICY)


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
    path = None
    if not urlsplit(h.path).query:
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


def _preparable_type(hardware_type):
    return (hardware_type in hardware.available_types()
            and not hardware.REGISTRY[hardware_type].simulated)


def read_fields(h, required, allowed):
    """The posted form, or None unless its names include every `required`
    name and no name outside `allowed` (decided on the names alone, before
    any value is read)."""
    form = h.read_form()
    names = set(form)
    if not required <= names or not names <= allowed:
        return None
    return form


def parse_request(h, required, allowed):
    """A `Request`, or the refusing `Answer`: 400 for a field list, MAC or
    hardware type that is not accepted, 404 for a release that cannot be
    flashed."""
    form = read_fields(h, required, allowed)
    if form is None:
        return Answer(400, _INVALID, True)
    mac = form["mac"].strip().lower()
    hardware_type, release = form["hardware_type"], form["release"]
    if not fleet_db.is_mac(mac) or not _preparable_type(hardware_type):
        return Answer(400, _INVALID, True)
    if not _flashable(h.args.state_dir, hardware_type, release):
        return Answer(404, _UNAVAILABLE, True)
    return Request(mac, hardware_type, release, form)


def outcome_answer(error):
    """The `Answer` for an exception the operation raised: a refusal is 409
    with its reason word, malformed input 400, an unreadable database 503
    with a fixed body. Nothing of the exception reaches the answer."""
    if isinstance(error, fleet_ops.PrepareRefused):
        return Answer(409, {"error": "refused", "reason": error.reason}, True)
    if isinstance(error, ValueError):
        return Answer(400, _INVALID, True)
    return Answer(503, _UNAVAILABLE)


_OUTCOME_ERRORS = (
    fleet_ops.PrepareRefused, ValueError, sqlite3.Error, fleet_db.FleetDbError)


def serve(h, work, limiter=None):
    """Send the answer of `work()` (an `Answer`) unless the caller is locked,
    which is answered 429 with Retry-After before `work` can open the
    database. A refused attempt is counted by `limiter` (the preparation
    throttle unless another route passes its own)."""
    limiter = THROTTLE if limiter is None else limiter
    key = pairing.session_key(h)
    wait = limiter.retry_after(key)
    if wait:
        return _json(h, 429, _THROTTLED, (("Retry-After", str(wait)),))
    try:
        answer = work()
    except _OUTCOME_ERRORS as error:
        answer = outcome_answer(error)
    if answer.refused:
        limiter.record(key)
    return _json(h, answer.status, answer.payload)


def in_fleet(h, operation):
    """`operation(conn)` over a fresh fleet.db connection, closed after."""
    conn = fleet_db.connect(h.args.state_dir)
    try:
        return operation(conn)
    finally:
        conn.close()


def _check_answer(h):
    parsed = parse_request(h, FRAME_FIELDS, CHECK_FIELDS)
    if isinstance(parsed, Answer):
        return parsed
    verdict = in_fleet(h, lambda conn: fleet_ops.prepare_verdict(
        conn, h.args.state_dir, parsed.mac, parsed.hardware_type))
    return Answer(200, {
        "verdict": verdict.verdict, "reset_allowed": verdict.replace_allowed,
        "api_base": device_api_base(), "companion_origin": companion_origin.origin()},
        verdict.verdict != fleet_ops.PREPARE_NEW)


def frame_id_for(conn, mac):
    """The id the Fleet page names the frame with address `mac` by: its device
    id once paired, else its pending id; "" when neither row exists."""
    row = fleet_db.get_device_by_mac(conn, mac) or fleet_db.get_pending_by_mac(conn, mac)
    return "" if row is None else str(row["id"])


def commit_hashes(form):
    """(secret hash, claim hash or None) from a commit form, or None when
    either is not 64 lowercase hex characters."""
    secret, claim = form["secret_sha256"], form.get(CLAIM_FIELD)
    if not _HASH_RE.fullmatch(secret):
        return None
    if claim is not None and not _HASH_RE.fullmatch(claim):
        return None
    return secret, claim


def _commit_answer(h):
    # The profile is allowed by the names check and then required on its own,
    # so a missing or unknown one gets its own answer the page can name.
    parsed = parse_request(h, COMMIT_REQUIRED, PREPARE_COMMIT_FIELDS)
    if isinstance(parsed, Answer):
        return parsed
    if not PREPARE_COMMIT_REQUIRED <= set(parsed.form):
        return Answer(400, PROFILE_REFUSED, True)
    profile = parsed.form[PROFILE_FIELD]
    if profile not in frame_profile.PROFILES:
        return Answer(400, PROFILE_REFUSED, True)
    hashes = commit_hashes(parsed.form)
    if hashes is None:
        return Answer(400, _INVALID, True)
    secret, claim = hashes
    actor = audit.actor_for(h)

    def commit(conn):
        done = fleet_ops.prepare_commit(
            conn, h.args.state_dir, parsed.mac, parsed.hardware_type, parsed.release,
            secret, actor, claim_sha256=claim, profile=profile)
        return done, fleet_ops.prepared_record(conn, done.label_id), frame_id_for(conn, parsed.mac)

    done, record, frame_id = in_fleet(h, commit)
    return Answer(200, {
        "label_id": done.label_id, "state": fleet_ops.CONTACT_WAITING, "frame_id": frame_id,
        "pack_mah": None if record is None else record.pack_nominal_mah})


def _selftest_answer(h):
    form = None if h.form_has_repeated_names() else read_fields(
        h, SELFTEST_REQUIRED, SELFTEST_FIELDS)
    label = None if form is None else label_id(form["label_id"])
    if label is None:
        return Answer(400, _INVALID, True)
    actor = audit.actor_for(h)
    recorded = in_fleet(h, lambda conn: fleet_ops.record_selftest(
        conn, actor, label, *(form[name] for name in fleet_ops.SELFTEST_CHECKS)))
    if not recorded:
        return Answer(404, _UNAVAILABLE, True)
    return Answer(200, {"recorded": True})


def handle_check(h, m):
    return serve(h, lambda: _check_answer(h))


def handle_commit(h, m):
    return serve(h, lambda: _commit_answer(h))


def handle_selftest(h, m):
    return serve(h, lambda: _selftest_answer(h), SELFTEST_THROTTLE)


def label_id(text):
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
    label = label_id(m.captured)
    reading = None
    if label is not None:
        try:
            reading = in_fleet(h, lambda conn: fleet_ops.prepare_contact(
                conn, h.args.state_dir, label))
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
    route_types.Route(
        "POST", route_types.Exact(SELFTEST_PATH), handle_selftest, route_types.ADMIN_ONLY,
        csrf=True),
)
