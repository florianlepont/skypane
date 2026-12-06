# SPDX-License-Identifier: AGPL-3.0-only
"""The server-side firmware release registry: the single definition of
what has been published, what is scheduled for the frame, and what
happened on the device's last few attempts.

Every other OTA surface reads or writes through this module instead of
touching `firmware/registry.json` directly: byos composes the device
offer from `compute_offer()`, the poll loop turns device reports into
outcomes through `apply_reconcile()`, the companion's Update page reads
`update_view()` and calls `schedule_release()`/`cancel_schedule()`, and
the deploy import calls `publish_release()`. Keeping every rule here as
a pure function (or a single locked read-modify-write) is what stops
the four surfaces from drifting apart on what "scheduled" or "at the
floor" means.

The pure functions (offer, reconcile, view, version ordering) are defined
in `server/firmware/offer.py` (the typed offer decision in
`server/firmware/offer_policy.py`, the version helpers in
`server/firmware/versions.py`) and imported here, so every caller keeps
using this module.

Storage layout under `state_dir`:
  firmware/registry.json       -- this module's own document for the legacy
                                   hardware type, written only here, under
                                   firmware/registry.lock.
  firmware/registry.<key>.json -- the same document for any other hardware
                                   type; schedule, floor and reconcile
                                   counter are independent per document.
                                   Each document also carries a `policy` object
                                   (the recommended release of its type, the
                                   paused releases and per-frame attempt
                                   accounting), bounded on every load; it is
                                   omitted from disk while empty, so a
                                   document that never had one keeps its bytes.
  firmware/registry.json.pre-fleet -- the original registry.json bytes,
                                   copied once before its first rewrite.
  firmware/<sha256>.bin        -- release images, content-addressed.
  firmware/device_report.json  -- byos-owned; this module only reads it.

Every write goes through `server.atomic_io.atomic_write` under
`server.atomic_io.exclusive_lock` -- never a hand-rolled temp-file-then-
rename, and never a second lock implementation. No function in this
module ever deletes a release entry or an image file: every release is
kept (a voluntary downgrade needs the old image to still be there), so
there is no pruning to write.
"""
import contextlib
import hashlib
import json
import os
import re
import secrets
import sqlite3
import sys
import time
from datetime import datetime, timezone

from server import atomic_io, fleet_db, hardware
from server.firmware import image as firmware_image
from server.firmware.offer import (  # noqa: F401
    COUNTED_FAILURES,
    FLOOR_VERSION,
    MAX_ATTEMPTS,
    RESULT_TOKENS,
    VERSION_MAX_LEN,
    VERSION_RE,
    _a_frame_is_still_due,
    _collect_events,
    _direction_from_running,
    _document_type,
    _entry_type,
    _find_release,
    _installed_devices,
    _most_recent_device_entry,
    _newest_event_for_schedule,
    _newest_release_published_at,
    _release_views,
    _valid_owner,
    acknowledged,
    at_or_above_floor,
    compute_offer,
    parse_version,
    reconcile,
    update_view,
)

# --- Storage layout --------------------------------------------------------

FIRMWARE_DIRNAME = "firmware"
REGISTRY_FILE = "registry.json"
DEVICE_REPORT_FILE = "device_report.json"
LOCK_FILE = "registry.lock"
PRE_FLEET_SUFFIX = ".pre-fleet"

# Stamped by byos on a device entry whose hardware type cannot be
# resolved. It is not a hardware key, so no registry document ever has
# this type and such an entry is excluded from every reconcile and view.
UNRESOLVED_TYPE = "unresolved"

_TYPE_KEY_RE = re.compile(r"\A[a-z0-9-]{1,64}\Z")

# Bounded wait for a second writer (companion HTTP thread, the poll loop,
# or the deploy import) already holding the lock -- the same convention
# as server/device_config.py's DEVICE_CONFIG_LOCK_TIMEOUT_S.
REGISTRY_LOCK_TIMEOUT_S = 10.0

# The newest release tag that may omit hardware_type from its manifest;
# anything later must declare the type it is built for.
GRANDFATHERED_MAX_TAG = "fw-v1.0.2"
# One OTA slot (firmware/partitions.csv): ota_0/ota_1 are each 0x250000.
MAX_IMAGE_BYTES = 0x250000

# A CI-tagged release, e.g. "fw-v1.3.0". No leading zeros on a non-zero
# component (mirrors semver), each component at most 4 digits.
RELEASE_TAG_RE = re.compile(
    r"\Afw-v(0|[1-9][0-9]{0,3})\.(0|[1-9][0-9]{0,3})\.(0|[1-9][0-9]{0,3})\Z"
)
SHA256_HEX_RE = re.compile(r"\A[0-9a-f]{64}\Z")
_COMMIT_SHA_RE = re.compile(r"\A[0-9a-f]{40}\Z")


# Events are capped at the newest 50 per device -- matches byos's own
# documented cap (interfaces block) and is re-applied defensively here
# so a hostile/corrupt device_report.json cannot grow reconcile()'s
# per-call work without bound.
_MAX_EVENTS_PER_DEVICE = 50


def firmware_dir(state_dir):
    return os.path.join(state_dir, FIRMWARE_DIRNAME)


def _checked_type(hardware_type):
    """The hardware type key, validated before any path is built from
    it: shape first, then membership in the types usable here.
    """
    if not isinstance(hardware_type, str) or not _TYPE_KEY_RE.match(hardware_type):
        raise ValueError("hardware_type: invalid key %r" % (hardware_type,))
    if hardware_type not in hardware.available_types():
        raise ValueError("hardware_type: unknown hardware type %r" % (hardware_type,))
    return hardware_type


def _type_document_name(hardware_type):
    if hardware_type == hardware.LEGACY_KEY:
        return REGISTRY_FILE
    return "registry.%s.json" % hardware_type


def registry_path(state_dir, hardware_type=hardware.LEGACY_KEY):
    name = _type_document_name(_checked_type(hardware_type))
    return os.path.join(firmware_dir(state_dir), name)


def device_report_path(state_dir):
    return os.path.join(firmware_dir(state_dir), DEVICE_REPORT_FILE)


def lock_path(state_dir):
    return os.path.join(firmware_dir(state_dir), LOCK_FILE)


def ensure_firmware_dir(state_dir):
    """Create firmware/ with mode 0o750 if it is missing. Mode is
    re-applied with an explicit chmod after os.makedirs(), since the
    process umask would otherwise silently narrow the requested mode
    for a freshly created directory. Every writer under firmware/, in
    this module or in the device server, creates the directory through
    this one function.
    """
    path = firmware_dir(state_dir)
    if not os.path.isdir(path):
        os.makedirs(path, mode=0o750, exist_ok=True)
        os.chmod(path, 0o750)
    return path


_ensure_firmware_dir = ensure_firmware_dir


@contextlib.contextmanager
def registry_lock(state_dir):
    """The one cross-process, cross-thread lock every registry
    read-modify-write in this module runs under, delegating to
    `atomic_io.exclusive_lock`. Never re-implemented here.
    """
    _ensure_firmware_dir(state_dir)
    with atomic_io.exclusive_lock(lock_path(state_dir), REGISTRY_LOCK_TIMEOUT_S):
        yield


def firmware_image_path(state_dir, sha256):
    """The absolute path for a release image, or None for anything that
    is not a bare 64-lowercase-hex SHA-256 -- a path is never built from
    an unvalidated string.
    """
    if not isinstance(sha256, str) or not SHA256_HEX_RE.match(sha256):
        return None
    return os.path.join(firmware_dir(state_dir), sha256 + ".bin")


def _utc_now_iso():
    return datetime.now(timezone.utc).isoformat()


# --- Release build numbers ---------------------------------------------
#
# parse_version() orders versions; it is defined in server/firmware/offer.py.


def build_number(version):
    """A monotonically comparable integer for a release tag; bench
    versions have no build number. Components are at most 4 digits, so
    the packing is injective and order preserving.
    """
    if not isinstance(version, str) or not RELEASE_TAG_RE.match(version):
        raise ValueError("version: not a release tag %r" % (version,))
    return _pack_build(parse_version(version))


def _pack_build(parsed):
    major, minor, patch = parsed
    return major * 10**8 + minor * 10**4 + patch


# --- Tolerant document loaders -------------------------------------------
#
# Every loader below degrades a missing, empty, non-JSON, or wrong-shape
# file to the documented empty/default value, field by field, and never
# raises -- the same contract as server/device_config.py's
# load_device_config().

def _default_registry(hardware_type=hardware.LEGACY_KEY):
    doc = {
        "schema": 1,
        "floor_version": FLOOR_VERSION,
        "releases": [],
        "schedule": None,
        "last_outcome": None,
        "reconciled_seq": 0,
        "policy": _default_policy(),
    }
    if hardware_type != hardware.LEGACY_KEY:
        doc["hardware_type"] = hardware_type
    return doc


def _default_policy():
    """The empty update policy of one type document: no recommended
    release and no per-release or per-frame accounting.
    """
    return {
        "recommended": None,
        "paused": {},
        "devices": {},
        "last_result": {},
        "breaker": {},
    }


# The longest owner-facing summary stored with a recommended release.
_MAX_SUMMARY_CHARS = 300


def _normalise_summary(value):
    """{"en", "fr"} strings cut to _MAX_SUMMARY_CHARS; anything that is
    not a mapping of strings reads as empty summaries.
    """
    summary = value if isinstance(value, dict) else {}
    return {
        lang: summary[lang][:_MAX_SUMMARY_CHARS] if isinstance(summary.get(lang), str) else ""
        for lang in ("en", "fr")
    }


def _normalise_recommended(value):
    """The recommended-release pointer, field by field; a malformed one
    reads as no pointer at all, so a hostile or corrupt file can only ever
    withdraw the recommendation, never make up a target.
    """
    if not isinstance(value, dict):
        return None
    version = value.get("version")
    sha256 = value.get("sha256")
    set_at = value.get("set_at")
    if not isinstance(version, str) or len(version) > VERSION_MAX_LEN or not VERSION_RE.match(version):
        return None
    if not isinstance(sha256, str) or not SHA256_HEX_RE.match(sha256):
        return None
    if not isinstance(set_at, str):
        return None
    critical = value.get("critical")
    return {
        "version": version, "sha256": sha256, "set_at": set_at,
        "critical": critical if isinstance(critical, bool) else False,
        "summary": _normalise_summary(value.get("summary")),
    }


# Bounds on one policy map: versions kept (the newest) and frame rows kept
# per version (the first ids in sorted order), and the longest device id.
_MAX_POLICY_VERSIONS = 64
_MAX_POLICY_ROWS = 512
_MAX_DEVICE_ID_CHARS = 64
_MAX_PAUSE_TOKENS = 8
_PAUSE_ACTORS = ("admin", "breaker")
_PAUSE_REASONS = ("admin", "early_failures")


def _is_version_key(value):
    return isinstance(value, str) and len(value) <= VERSION_MAX_LEN and bool(VERSION_RE.match(value))


def _is_count(value, maximum=None):
    """A non-negative int that is not a bool, at most `maximum` when given."""
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        return False
    return maximum is None or value <= maximum


def _is_device_id(value):
    return isinstance(value, str) and 1 <= len(value) <= _MAX_DEVICE_ID_CHARS


def _capped_versions(raw):
    """The (version, value) pairs of a mapping keyed by release version:
    keys that are not versions are dropped and at most the newest
    _MAX_POLICY_VERSIONS are kept, ordered by parsed version, newest first.
    """
    if not isinstance(raw, dict):
        return []
    pairs = [(key, value) for key, value in raw.items() if _is_version_key(key)]
    pairs.sort(key=lambda pair: (parse_version(pair[0]), pair[0]), reverse=True)
    return pairs[:_MAX_POLICY_VERSIONS]


def _capped_rows(raw, normalise_row):
    """The surviving rows of a mapping keyed by device id: invalid ids and
    rows `normalise_row` returns None for are dropped, then the first
    _MAX_POLICY_ROWS ids in sorted order are kept.
    """
    if not isinstance(raw, dict):
        return {}
    rows = {}
    for device_id in sorted(key for key in raw if _is_device_id(key)):
        row = normalise_row(raw[device_id])
        if row is not None:
            rows[device_id] = row
        if len(rows) >= _MAX_POLICY_ROWS:
            break
    return rows


def _normalise_pause(value):
    if not isinstance(value, dict):
        return None
    if value.get("by") not in _PAUSE_ACTORS or value.get("reason") not in _PAUSE_REASONS:
        return None
    if not isinstance(value.get("at"), str) or not _is_count(value.get("frames")):
        return None
    tokens = value.get("tokens")
    if not isinstance(tokens, list):
        return None
    return {
        "by": value["by"], "at": value["at"], "reason": value["reason"],
        "frames": value["frames"],
        "tokens": [t for t in tokens if t in RESULT_TOKENS][:_MAX_PAUSE_TOKENS],
    }


def _normalise_paused(raw):
    paused = {}
    for version, row in _capped_versions(raw):
        pause = _normalise_pause(row)
        if pause is not None:
            paused[version] = pause
    return paused


def _optional_text(value):
    return value is None or isinstance(value, str)


def _normalise_device_row(value):
    if not isinstance(value, dict):
        return None
    attempts = value.get("attempts")
    token = value.get("last_token")
    if not _is_count(attempts, MAX_ATTEMPTS * 4):
        return None
    if token is not None and token not in RESULT_TOKENS:
        return None
    if not _optional_text(value.get("last_at")) or not _optional_text(value.get("installed_at")):
        return None
    return {
        "attempts": attempts, "last_token": token,
        "last_at": value.get("last_at"), "installed_at": value.get("installed_at"),
    }


def _normalise_device_rows(raw):
    """Per-release, per-frame attempt accounting; a release left with no
    valid row is omitted.
    """
    devices = {}
    for version, rows in _capped_versions(raw):
        kept = _capped_rows(rows, _normalise_device_row)
        if kept:
            devices[version] = kept
    return devices


def _normalise_last_result_row(value):
    if not isinstance(value, dict):
        return None
    token = value.get("token")
    if value.get("kind") not in ("installed", "failed", "rollback"):
        return None
    if not _is_version_key(value.get("version")) or not isinstance(value.get("at"), str):
        return None
    if token is not None and token not in RESULT_TOKENS:
        return None
    return {"kind": value["kind"], "version": value["version"], "token": token, "at": value["at"]}


def _normalise_breaker_row(value):
    """One evidence row: the failure token and time, and the owner id the
    frame had when it failed, when one was recorded. A malformed owner is
    dropped and the evidence kept, so an older document still loads.
    """
    if not isinstance(value, dict):
        return None
    if value.get("token") not in RESULT_TOKENS or not isinstance(value.get("at"), str):
        return None
    row = {"token": value["token"], "at": value["at"]}
    if _valid_owner(value.get("owner")):
        row["owner"] = value["owner"]
    return row


def _normalise_breaker(raw):
    breaker = {}
    for version, rows in _capped_versions(raw):
        kept = _capped_rows(rows, _normalise_breaker_row)
        if kept:
            breaker[version] = kept
    return breaker


def _normalise_policy(value):
    """The update policy of a type document, bounded and well formed
    whatever the file holds: every map is typed field by field, wrong-typed
    rows are dropped and oversized maps are cut, so a hostile or corrupt
    file can never make a reader do unbounded work.
    """
    policy = _default_policy()
    if isinstance(value, dict):
        policy["recommended"] = _normalise_recommended(value.get("recommended"))
        policy["paused"] = _normalise_paused(value.get("paused"))
        policy["devices"] = _normalise_device_rows(value.get("devices"))
        policy["last_result"] = _capped_rows(value.get("last_result"), _normalise_last_result_row)
        policy["breaker"] = _normalise_breaker(value.get("breaker"))
    return policy


def _normalise_release(value, hardware_type=hardware.LEGACY_KEY):
    if not isinstance(value, dict):
        return None
    version = value.get("version")
    sha256 = value.get("sha256")
    size = value.get("size")
    released_at = value.get("released_at")
    published_at = value.get("published_at")
    commit = value.get("commit")
    if not isinstance(version, str) or len(version) > VERSION_MAX_LEN or not VERSION_RE.match(version):
        return None
    if not isinstance(sha256, str) or not SHA256_HEX_RE.match(sha256):
        return None
    if not isinstance(size, int) or isinstance(size, bool) or size <= 0:
        return None
    if not isinstance(released_at, str):
        return None
    if not isinstance(published_at, str):
        return None
    if not isinstance(commit, str):
        return None
    raw_notes = value.get("notes")
    notes = [str(n)[:200] for n in raw_notes if isinstance(n, str)][:60] if isinstance(raw_notes, list) else []
    bench = value.get("bench")
    bench = bench if isinstance(bench, bool) else False
    raw_installed_at = value.get("installed_at")
    installed_at = [t for t in raw_installed_at if isinstance(t, str)] if isinstance(raw_installed_at, list) else []
    return {
        "version": version, "sha256": sha256, "size": size,
        "released_at": released_at, "published_at": published_at,
        "commit": commit, "notes": notes, "bench": bench,
        "installed_at": installed_at,
        "hardware_type": hardware_type,
        "build": _pack_build(parse_version(version)),
    }


def _normalise_schedule(value):
    if not isinstance(value, dict):
        return None
    schedule_id = value.get("id")
    version = value.get("version")
    sha256 = value.get("sha256")
    scheduled_at = value.get("scheduled_at")
    state = value.get("state")
    if not isinstance(schedule_id, str) or not schedule_id:
        return None
    if not isinstance(version, str):
        return None
    if not isinstance(sha256, str) or not SHA256_HEX_RE.match(sha256):
        return None
    if not isinstance(scheduled_at, str):
        return None
    if state not in ("scheduled", "failed"):
        return None
    attempts = value.get("attempts")
    attempts = attempts if isinstance(attempts, int) and not isinstance(attempts, bool) and attempts >= 0 else 0
    failed_at = value.get("failed_at")
    failed_at = failed_at if isinstance(failed_at, str) else None
    last_result = value.get("last_result")
    last_result = last_result if last_result in RESULT_TOKENS else None
    return {
        "id": schedule_id, "version": version, "sha256": sha256,
        "scheduled_at": scheduled_at, "state": state, "attempts": attempts,
        "failed_at": failed_at, "last_result": last_result,
        "installed_by": _normalise_installed_by(value.get("installed_by")),
    }


def _normalise_installed_by(value):
    """The per-frame record of who installed the current schedule: device
    id to the ISO time its installed result was reconciled. Anything that
    is not a mapping of strings to strings is dropped, so a malformed
    record can only ever shrink the set of frames the schedule waits for
    to nothing, never make it serve an offer the offer rule refuses.
    """
    if not isinstance(value, dict):
        return {}
    return {
        device_id: at for device_id, at in value.items()
        if isinstance(device_id, str) and isinstance(at, str)
    }


def _normalise_last_outcome(value):
    if not isinstance(value, dict):
        return None
    kind = value.get("kind")
    version = value.get("version")
    at = value.get("at")
    if kind not in ("installed", "rollback", "failed"):
        return None
    if not isinstance(version, str):
        return None
    if not isinstance(at, str):
        return None
    back_on = value.get("back_on")
    back_on = back_on if isinstance(back_on, str) else None
    return {"kind": kind, "version": version, "back_on": back_on, "at": at}


def _normalise_registry(data, hardware_type=hardware.LEGACY_KEY):
    floor_version = data.get("floor_version")
    if not isinstance(floor_version, str) or len(floor_version) > VERSION_MAX_LEN or not VERSION_RE.match(floor_version):
        floor_version = FLOOR_VERSION
    raw_releases = data.get("releases")
    releases = []
    if isinstance(raw_releases, list):
        for raw_release in raw_releases:
            normalised = _normalise_release(raw_release, hardware_type)
            if normalised is not None:
                releases.append(normalised)
    reconciled_seq = data.get("reconciled_seq")
    reconciled_seq = (
        reconciled_seq
        if isinstance(reconciled_seq, int) and not isinstance(reconciled_seq, bool) and reconciled_seq >= 0
        else 0
    )
    doc = {
        "schema": 1,
        "floor_version": floor_version,
        "releases": releases,
        "schedule": _normalise_schedule(data.get("schedule")),
        "last_outcome": _normalise_last_outcome(data.get("last_outcome")),
        "reconciled_seq": reconciled_seq,
        "policy": _normalise_policy(data.get("policy")),
    }
    if hardware_type != hardware.LEGACY_KEY:
        doc["hardware_type"] = hardware_type
    return doc


def load_registry(state_dir, hardware_type=hardware.LEGACY_KEY):
    """The registry document, tolerant of a missing/empty/non-JSON/
    wrong-shape file -- always the empty schema-1 document (floor_version
    == FLOOR_VERSION) in that case. Never raises.

    For *readers* only (byos's offer decision, the companion's Update
    page, `firmware_cli list`): a poll or a page load that shows "nothing
    published yet" for a corrupt file is far safer than one that raises.
    Every locked read-modify-write below uses `_load_registry_for_write`
    instead, which never lets this tolerance turn a corrupt on-disk file
    into a silent, unrecoverable reset to empty.
    """
    path = registry_path(state_dir, hardware_type)
    try:
        with open(path) as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return _default_registry(hardware_type)
    if not isinstance(data, dict):
        return _default_registry(hardware_type)
    return _normalise_registry(data, hardware_type)


class RegistryCorruptError(OSError):
    """Raised by `_load_registry_for_write` (never by `load_registry`,
    which stays tolerant for readers) when firmware/registry.json exists
    but is not parseable JSON, or does not parse to an object. A
    subclass of OSError so it is caught wherever schedule_release() and
    cancel_schedule()'s existing `except (OSError, TimeoutError)` already
    treat a locked write it could not complete as "no change made" --
    exactly the right response here too, since this write never
    happened.
    """


def _load_registry_for_write(state_dir, hardware_type=hardware.LEGACY_KEY):
    """Like load_registry(), but never quietly substitutes the empty
    document for a file that exists and fails to parse. A missing file
    (a fresh state directory) is still the empty schema-1 document --
    there is nothing to lose. A file that exists and either is not valid
    JSON or does not parse to an object is moved aside intact, under a
    timestamped name next to it, and raises RegistryCorruptError instead
    of returning defaults: every caller here is about to read-modify-
    write the registry, and load_registry()'s own tolerance would
    otherwise have every release, the installed_at history, the
    schedule and the floor silently replaced by the next write this
    process makes.
    """
    path = registry_path(state_dir, hardware_type)
    try:
        with open(path) as fh:
            raw = fh.read()
    except FileNotFoundError:
        return _default_registry(hardware_type)
    try:
        data = json.loads(raw)
    except ValueError:
        data = None
    if isinstance(data, dict):
        return _normalise_registry(data, hardware_type)
    corrupt_path = "%s.corrupt-%d" % (path, int(time.time()))
    try:
        os.replace(path, corrupt_path)
    except OSError:
        corrupt_path = None
    raise RegistryCorruptError(
        "firmware/%s is not a valid registry document" % os.path.basename(path)
        + (" -- moved aside to %s" % corrupt_path if corrupt_path else " -- could not move it aside")
    )


def _write_pre_fleet_copy(path):
    """Copy the exact bytes of an existing registry.json to
    registry.json.pre-fleet, once: an existing copy is never replaced.
    """
    copy_path = path + PRE_FLEET_SUFFIX
    if os.path.exists(copy_path):
        return
    try:
        with open(path, "rb") as fh:
            original = fh.read()
    except FileNotFoundError:
        return
    atomic_io.atomic_write(copy_path, original)


def _serialisable(doc):
    """The legacy document keeps its original shape on disk: release
    entries carry no hardware_type or build there (both are filled in at
    read time). Other types store the full entries. An empty policy is
    never written, so a document that never had one keeps its bytes and
    the previous release, which ignores the key, reads the same file.
    """
    out = dict(doc)
    if out.get("policy") == _default_policy():
        del out["policy"]
    if _document_type(doc) != hardware.LEGACY_KEY:
        return out
    out["releases"] = [
        {k: v for k, v in r.items() if k not in ("hardware_type", "build")}
        for r in doc.get("releases", [])
    ]
    return out


def _save_registry(state_dir, doc, hardware_type=hardware.LEGACY_KEY):
    _ensure_firmware_dir(state_dir)
    path = registry_path(state_dir, hardware_type)
    if hardware_type == hardware.LEGACY_KEY:
        _write_pre_fleet_copy(path)
    atomic_io.atomic_write(path, json.dumps(_serialisable(doc), indent=1, sort_keys=True))


def _default_device_report():
    return {"schema": 1, "next_seq": 0, "devices": {}}


def _normalise_event(value):
    if not isinstance(value, dict):
        return None
    seq = value.get("seq")
    kind = value.get("kind")
    at = value.get("at")
    if not isinstance(seq, int) or isinstance(seq, bool):
        return None
    if kind not in ("offered", "result"):
        return None
    if not isinstance(at, str):
        return None
    schedule_id = value.get("schedule_id")
    schedule_id = schedule_id if isinstance(schedule_id, str) else None
    token = value.get("token")
    token = token if token in RESULT_TOKENS else None
    version = value.get("version")
    version = version if isinstance(version, str) else None
    return {
        "seq": seq, "at": at, "kind": kind,
        "schedule_id": schedule_id, "token": token, "version": version,
    }


def _normalise_device_entry(value):
    if not isinstance(value, dict):
        return None
    fw_version = value.get("fw_version")
    fw_version = fw_version if isinstance(fw_version, str) else None
    reported_at = value.get("reported_at")
    reported_at = reported_at if isinstance(reported_at, str) else None
    raw_events = value.get("events")
    events = []
    if isinstance(raw_events, list):
        for raw_event in raw_events:
            normalised = _normalise_event(raw_event)
            if normalised is not None:
                events.append(normalised)
    events = events[-_MAX_EVENTS_PER_DEVICE:]
    entry = {"fw_version": fw_version, "reported_at": reported_at, "events": events}
    stored_type = value.get("hardware_type")
    if isinstance(stored_type, str) and (
        stored_type == UNRESOLVED_TYPE or hardware.is_known(stored_type)
    ):
        entry["hardware_type"] = stored_type
    return entry


def _normalise_device_report(data):
    next_seq = data.get("next_seq")
    next_seq = next_seq if isinstance(next_seq, int) and not isinstance(next_seq, bool) and next_seq >= 0 else 0
    # JSON object keys are always strings (json.load never yields a
    # non-str dict key), so device_id itself needs no further gate here
    # beyond raw_devices already being a dict.
    raw_devices = data.get("devices")
    devices = {}
    if isinstance(raw_devices, dict):
        for device_id, raw_entry in raw_devices.items():
            entry = _normalise_device_entry(raw_entry)
            if entry is not None:
                devices[device_id] = entry
    return {"schema": 1, "next_seq": next_seq, "devices": devices}


def load_device_report(state_dir):
    """byos's own report document, read-only from here. Same tolerant
    contract as load_registry(): a missing/malformed file degrades to
    the empty schema-1 document, never raises.
    """
    try:
        with open(device_report_path(state_dir)) as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return _default_device_report()
    if not isinstance(data, dict):
        return _default_device_report()
    return _normalise_device_report(data)


def _hash_and_size(path):
    """SHA-256 hex digest, byte size, and the full byte content of the
    file at `path`, read in 64 KiB chunks (never the whole file in one
    read() call) so publish_release's own validation never depends on
    how large a caller's image happens to be.
    """
    digest = hashlib.sha256()
    size = 0
    chunks = []
    with open(path, "rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            digest.update(chunk)
            size += len(chunk)
            chunks.append(chunk)
    return digest.hexdigest(), size, b"".join(chunks)


def _signing_policy(hardware_type):
    """(require_signature, expected_modulus) applied to an image at
    publish time, read from the hardware type's firmware target.
    """
    return firmware_image.signing_policy(hardware.get_profile(hardware_type).firmware)


def _validate_manifest(manifest, hardware_type, bench):
    """Check the manifest fields alone (no image, no registry state)
    and return (version, sha256, size, released_at, commit, notes).
    """
    if not isinstance(manifest, dict):
        raise ValueError("manifest: must be a dict, got %r" % (manifest,))
    version = manifest.get("version")
    version_pattern = VERSION_RE if bench else RELEASE_TAG_RE
    if not isinstance(version, str) or len(version) > VERSION_MAX_LEN or not version_pattern.match(version):
        raise ValueError("version: invalid release version %r" % (version,))

    sha256 = manifest.get("sha256")
    if not isinstance(sha256, str) or not SHA256_HEX_RE.match(sha256):
        raise ValueError("sha256: manifest sha256 must be 64 lowercase hex characters, got %r" % (sha256,))

    max_bytes = hardware.get_profile(hardware_type).firmware.max_app_bytes
    size = manifest.get("size")
    if not isinstance(size, int) or isinstance(size, bool) or size <= 0 or size > max_bytes:
        raise ValueError(
            "size: manifest size must be a positive int at most %d bytes, got %r" % (max_bytes, size)
        )

    released_at = manifest.get("released_at")
    if not isinstance(released_at, str) or not released_at:
        raise ValueError("released_at: must be a non-empty string, got %r" % (released_at,))

    commit = manifest.get("commit")
    if not isinstance(commit, str) or not _COMMIT_SHA_RE.match(commit):
        raise ValueError("commit: must be 40 lowercase hex characters, got %r" % (commit,))

    raw_notes = manifest.get("notes")
    if raw_notes is None:
        raw_notes = []
    if not isinstance(raw_notes, list) or not all(isinstance(n, str) for n in raw_notes):
        raise ValueError("notes: must be a list of strings, got %r" % (raw_notes,))
    _check_declared_type(manifest, version, hardware_type)
    return version, sha256, size, released_at, commit, [n[:200] for n in raw_notes][:60]


def _check_declared_type(manifest, version, hardware_type):
    """A manifest names its hardware type; only releases at or below the
    pinned grandfather tag, for the legacy type, may omit it.
    """
    declared = manifest.get("hardware_type")
    if declared is None:
        if hardware_type != hardware.LEGACY_KEY:
            raise ValueError(
                "hardware_type: manifest must declare %r for this type" % (hardware_type,)
            )
        if parse_version(version) > parse_version(GRANDFATHERED_MAX_TAG):
            raise ValueError(
                "hardware_type: manifest for %s must declare hardware_type "
                "(only releases up to %s may omit it)" % (version, GRANDFATHERED_MAX_TAG)
            )
        return
    if declared != hardware_type:
        raise ValueError(
            "hardware_type: manifest declares %r but the release is published for %r"
            % (declared, hardware_type)
        )


def _validate_image(manifest, version, image_bytes, hardware_type, bench,
                    allow_foreign_key=False):
    """Check the image against the hardware type's firmware target and
    the signing policy; the manifest build, when given, must equal the
    build derived from the signed descriptor version. Returns the
    parsed image.
    """
    target = hardware.get_profile(hardware_type).firmware
    require_signature, expected_modulus = _signing_policy(hardware_type)
    if allow_foreign_key:
        expected_modulus = None
    image = firmware_image.validate_for_target(
        image_bytes, target, manifest_version=version, bench=bench,
        require_signature=require_signature, expected_modulus=expected_modulus,
    )
    declared_build = manifest.get("build")
    if declared_build is not None and declared_build != _pack_build(parse_version(image.version)):
        raise ValueError(
            "build: manifest build %r differs from the build of descriptor version %s"
            % (declared_build, image.version)
        )
    return image


def _apply_build_gate(registry, version, bench):
    """Refuse a new non-bench release whose build is not strictly above
    the highest non-bench build already in this type's document. Only
    publishing is gated: scheduling an older published release stays
    possible, and the floor still bounds what may be offered.
    """
    if bench:
        return
    new_build = build_number(version)
    highest = max(
        (r["build"] for r in registry["releases"] if not r.get("bench")), default=None
    )
    if highest is not None and new_build <= highest:
        raise ValueError(
            "build: %s (build %d) is not above the newest published build %d"
            % (version, new_build, highest)
        )


def _store_image(state_dir, sha256, size, image_bytes):
    """Write firmware/<sha256>.bin, repairing a file whose bytes no
    longer match the digest it is named after.
    """
    target = firmware_image_path(state_dir, sha256)
    if not os.path.exists(target):
        atomic_io.atomic_write(target, image_bytes)
        return
    # The filename encodes the digest but is not proof the bytes still
    # match it (hand-copied partial file, disk corruption, truncated
    # restore); re-verify and repair from the bytes already hashed.
    existing_digest, existing_size, _ = _hash_and_size(target)
    if existing_digest != sha256 or existing_size != size:
        atomic_io.atomic_write(target, image_bytes)


def publish_release(state_dir, manifest, image_path, bench=False, now=None,
                    hardware_type=hardware.LEGACY_KEY, allow_foreign_key=False):
    """Register one release for `hardware_type`: validate the manifest,
    then (only when it is new) the image against that type's firmware
    target and the per-type build gate, copy the image into
    firmware/<sha>.bin and append the registry entry. Idempotent on an
    identical (type, version, sha256): "exists", and the image is not
    validated again. Raises ValueError naming the offending field.
    Never deletes anything.

    allow_foreign_key skips only the signing-key comparison (the image
    must still carry a signature sector) and is valid for a bench publish
    alone: it lets a bench session offer a wrongly signed image to a unit
    to watch the device refuse it.
    """
    _checked_type(hardware_type)
    if allow_foreign_key and not bench:
        raise ValueError("allow_foreign_key: only a bench publish may skip the signing-key check")
    version, sha256, size, released_at, commit, notes = _validate_manifest(
        manifest, hardware_type, bench
    )
    digest, actual_size, image_bytes = _hash_and_size(image_path)
    if digest != sha256:
        raise ValueError(
            "sha256: image at %r hashes to %s, manifest declares %s" % (image_path, digest, sha256)
        )
    if actual_size != size:
        raise ValueError(
            "size: image at %r is %d bytes, manifest declares %d" % (image_path, actual_size, size)
        )
    now = now if now is not None else _utc_now_iso()

    with registry_lock(state_dir):
        registry = _load_registry_for_write(state_dir, hardware_type)
        existing = _find_release(registry, version)
        if existing is not None:
            if existing["sha256"] == sha256:
                return "exists"
            raise ValueError(
                "version: %r is already registered with a different sha256 (%s != %s)"
                % (version, existing["sha256"], sha256)
            )
        _validate_image(manifest, version, image_bytes, hardware_type, bench, allow_foreign_key)
        _apply_build_gate(registry, version, bench)
        _store_image(state_dir, sha256, size, image_bytes)
        registry["releases"].append({
            "version": version, "sha256": sha256, "size": size,
            "released_at": released_at, "published_at": now, "commit": commit,
            "notes": notes, "bench": bool(bench), "installed_at": [],
            "hardware_type": hardware_type,
            "build": _pack_build(parse_version(version)),
        })
        _save_registry(state_dir, registry, hardware_type)
        return "added"


def schedule_release(state_dir, version, running_version, now=None,
                     hardware_type=hardware.LEGACY_KEY):
    """Make `version` the scheduled release -- recording intent only,
    never touching the device or byos. Any published release at or
    above the floor whose version differs from `running_version` can be
    scheduled, older ones (a voluntary downgrade) included -- see the
    return value table in this module's tests for every other outcome.
    """
    now = now if now is not None else _utc_now_iso()
    _checked_type(hardware_type)
    with registry_lock(state_dir):
        registry = _load_registry_for_write(state_dir, hardware_type)
        release = _find_release(registry, version)
        if release is None:
            return "unknown"
        if not at_or_above_floor(version, registry["floor_version"]):
            return "below_floor"
        if version == running_version:
            return "same_as_running"

        schedule = registry["schedule"]
        if schedule is not None and schedule["state"] == "scheduled":
            device_report = load_device_report(state_dir)
            if acknowledged(schedule, device_report):
                return "busy"

        registry["schedule"] = {
            "id": secrets.token_hex(8),
            "version": version,
            "sha256": release["sha256"],
            "scheduled_at": now,
            "state": "scheduled",
            "attempts": 0,
            "failed_at": None,
            "last_result": None,
            "installed_by": {},
        }
        registry["policy"]["devices"].pop(version, None)
        _save_registry(state_dir, registry, hardware_type)
        return "scheduled"


def set_recommended(state_dir, version, now=None, hardware_type=hardware.LEGACY_KEY,
                    summary_en="", summary_fr=""):
    """Record `version` as the recommended release of `hardware_type`: the
    release every automatic frame of the type is offered. Recording intent
    only. Refused with "unknown" (not a release of this type's document),
    "paused", "bench", "below_floor" or "image_missing" (the image file is
    absent or its size differs from the release's); otherwise
    "recommended". Moving the pointer always starts it not critical.
    """
    now = now if now is not None else _utc_now_iso()
    _checked_type(hardware_type)
    with registry_lock(state_dir):
        registry = _load_registry_for_write(state_dir, hardware_type)
        release = _find_release(registry, version)
        if release is None:
            return "unknown"
        if version in registry["policy"]["paused"]:
            return "paused"
        if release.get("bench"):
            return "bench"
        if not at_or_above_floor(version, registry["floor_version"]):
            return "below_floor"
        if not _image_matches_release(state_dir, release):
            return "image_missing"
        registry["policy"]["recommended"] = {
            "version": version, "sha256": release["sha256"], "set_at": now,
            "critical": False,
            "summary": _normalise_summary({"en": summary_en, "fr": summary_fr}),
        }
        _save_registry(state_dir, registry, hardware_type)
        return "recommended"


def clear_recommended(state_dir, hardware_type=hardware.LEGACY_KEY):
    """Withdraw the recommended release of `hardware_type`: "cleared", or
    "none" when there was no pointer. Pauses and per-frame rows stay.
    """
    _checked_type(hardware_type)
    with registry_lock(state_dir):
        registry = _load_registry_for_write(state_dir, hardware_type)
        if registry["policy"]["recommended"] is None:
            return "none"
        registry["policy"]["recommended"] = None
        _save_registry(state_dir, registry, hardware_type)
        return "cleared"


def set_critical(state_dir, version, critical, hardware_type=hardware.LEGACY_KEY):
    """Mark the current recommended release critical or not: "critical" or
    "not_critical". Only the pointer can be marked; any other version, or
    no pointer, is "not_recommended" and changes nothing.
    """
    _checked_type(hardware_type)
    with registry_lock(state_dir):
        registry = _load_registry_for_write(state_dir, hardware_type)
        pointer = registry["policy"]["recommended"]
        if pointer is None or pointer["version"] != version:
            return "not_recommended"
        flag = bool(critical)
        if pointer["critical"] != flag:
            pointer["critical"] = flag
            _save_registry(state_dir, registry, hardware_type)
        return "critical" if flag else "not_critical"


def pause_release(state_dir, version, now=None, hardware_type=hardware.LEGACY_KEY,
                  by="admin", reason="admin", frames=0, tokens=()):
    """Withhold a published release from every frame of the type, whether or
    not a frame has already been offered it: "paused", "already_paused"
    (the first record is kept) or "unknown" (not a release of this
    document). `by` is "admin" or "breaker", `reason` "admin" or
    "early_failures"; `frames` and `tokens` carry the breaker's evidence
    (`frames` is the number of distinct owners counted).
    """
    if by not in _PAUSE_ACTORS or reason not in _PAUSE_REASONS:
        raise ValueError("unknown pause actor or reason")
    now = now if now is not None else _utc_now_iso()
    _checked_type(hardware_type)
    with registry_lock(state_dir):
        registry = _load_registry_for_write(state_dir, hardware_type)
        if _find_release(registry, version) is None:
            return "unknown"
        if version in registry["policy"]["paused"]:
            return "already_paused"
        registry["policy"]["paused"][version] = {
            "by": by, "at": now, "reason": reason, "frames": max(int(frames), 0),
            "tokens": [t for t in tokens if t in RESULT_TOKENS][:_MAX_PAUSE_TOKENS],
        }
        _save_registry(state_dir, registry, hardware_type)
        return "paused"


def resume_release(state_dir, version, hardware_type=hardware.LEGACY_KEY):
    """Lift the pause of `version`: "resumed", or "not_paused" when it was
    not paused. The breaker's evidence for the release is always cleared;
    a pause that the breaker set also clears every frame's attempts on the
    release, so the release starts over. An administrator's pause keeps
    the attempts.
    """
    _checked_type(hardware_type)
    with registry_lock(state_dir):
        registry = _load_registry_for_write(state_dir, hardware_type)
        policy = registry["policy"]
        pause = policy["paused"].pop(version, None)
        if pause is None:
            return "not_paused"
        policy["breaker"].pop(version, None)
        if pause["by"] == "breaker":
            policy["devices"].pop(version, None)
        _save_registry(state_dir, registry, hardware_type)
        return "resumed"


def reset_attempts(state_dir, version, device_id, hardware_type=hardware.LEGACY_KEY):
    """Give one frame its attempts back on one release: "reset", or "none"
    when the frame has no counted attempts there. A row that records an
    install time stays with its attempts at 0; any other row is removed.
    """
    _checked_type(hardware_type)
    with registry_lock(state_dir):
        registry = _load_registry_for_write(state_dir, hardware_type)
        rows = registry["policy"]["devices"].get(version, {})
        row = rows.get(device_id)
        if row is None or (row["attempts"] == 0 and row["installed_at"] is not None):
            return "none"
        if row["installed_at"] is None:
            del rows[device_id]
            if not rows:
                del registry["policy"]["devices"][version]
        else:
            row["attempts"] = 0
        _save_registry(state_dir, registry, hardware_type)
        return "reset"


def _image_matches_release(state_dir, release):
    """True when firmware/<sha>.bin exists with the release's byte size."""
    path = firmware_image_path(state_dir, release["sha256"])
    try:
        return path is not None and os.path.getsize(path) == release["size"]
    except OSError:
        return False


def cancel_schedule(state_dir, now=None, hardware_type=hardware.LEGACY_KEY):
    """Clear the current schedule, only while it is not yet acknowledged.
    `now` is accepted for signature symmetry with schedule_release() but
    is not stored anywhere -- cancelling leaves no trace in the registry
    beyond the schedule's absence.
    """
    del now
    _checked_type(hardware_type)
    with registry_lock(state_dir):
        registry = _load_registry_for_write(state_dir, hardware_type)
        schedule = registry["schedule"]
        if schedule is None:
            return "none"
        device_report = load_device_report(state_dir)
        if acknowledged(schedule, device_report):
            return "not_cancellable"
        registry["schedule"] = None
        _save_registry(state_dir, registry, hardware_type)
        return "cancelled"


# --- State-directory wrappers ---------------------------------------------
#
# The locked read-modify-write around reconcile() and the type listing the
# Update page reads. The pure decision functions are in server/firmware/offer.py.

def fleet_owners(state_dir):
    """Frame key (MAC) to owner user id, as fleet.db holds it. Read-only and
    never raises: with no fleet.db, an unmigrated or unreadable one, the
    map is empty and every frame is unowned. Co-managers are not owners.
    Nothing a device reports is consulted.
    """
    try:
        conn = fleet_db.connect_readonly(state_dir)
    except (fleet_db.FleetDbError, sqlite3.Error, OSError):
        return {}
    try:
        if fleet_db.meta_get(conn, fleet_db.META_MIGRATED) is None:
            return {}
        return fleet_db.owner_ids_by_mac(conn)
    except (fleet_db.FleetDbError, sqlite3.Error, OSError):
        return {}
    finally:
        conn.close()


def apply_reconcile(state_dir, now=None, hardware_type=hardware.LEGACY_KEY):
    """The one locked I/O wrapper around reconcile(), used by the poll
    loop. Writes only when reconcile changed the document, and logs a
    release the breaker paused by version and type only. The owners the
    breaker counts are read from fleet.db before the registry lock is
    taken, so no database read runs while it is held.
    """
    now = now if now is not None else _utc_now_iso()
    _checked_type(hardware_type)
    owners = fleet_owners(state_dir)
    with registry_lock(state_dir):
        registry = _load_registry_for_write(state_dir, hardware_type)
        device_report = load_device_report(state_dir)
        new_registry, outcomes = reconcile(registry, device_report, now, owners)
        if new_registry != registry:
            _save_registry(state_dir, new_registry, hardware_type)
        for kind, version, reason in outcomes:
            if kind == "paused":
                print(
                    "firmware_registry: release %s paused for type %s (%s)"
                    % (version, hardware_type, reason),
                    file=sys.stderr,
                )
        return outcomes


def apply_reconcile_all(state_dir, now=None):
    """Reconcile the legacy document and every other available type that
    has a document on disk. Returns all outcomes, legacy first. A type
    whose reconciled_seq did not move is not rewritten.
    """
    now = now if now is not None else _utc_now_iso()
    outcomes = list(apply_reconcile(state_dir, now))
    for hardware_type in hardware.available_types():
        if hardware_type == hardware.LEGACY_KEY:
            continue
        if not os.path.exists(registry_path(state_dir, hardware_type)):
            continue
        outcomes.extend(apply_reconcile(state_dir, now, hardware_type))
    return outcomes


def apply_reconcile_other_types(state_dir, now=None):
    """Reconcile every available non-legacy type that has a document on
    disk, leaving the legacy document alone. A failure for one type is
    logged by type name only (never the error text or a device
    identifier) and the remaining types still run.
    """
    now = now if now is not None else _utc_now_iso()
    for hardware_type in hardware.available_types():
        if hardware_type == hardware.LEGACY_KEY:
            continue
        if not os.path.exists(registry_path(state_dir, hardware_type)):
            continue
        try:
            apply_reconcile(state_dir, now, hardware_type)
        except Exception:
            print(
                "firmware_registry: reconcile failed for type %s" % hardware_type,
                file=sys.stderr,
            )


def relevant_types(state_dir, device_report):
    """Available hardware types that have at least one release or one
    device entry, in registry order. A type unavailable in this
    environment is never relevant.
    """
    device_types = {_entry_type(e) for e in device_report.get("devices", {}).values()}
    relevant = []
    for hardware_type in hardware.available_types():
        has_releases = bool(load_registry(state_dir, hardware_type)["releases"])
        if has_releases or hardware_type in device_types:
            relevant.append(hardware_type)
    return relevant
