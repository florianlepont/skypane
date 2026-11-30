# SPDX-License-Identifier: AGPL-3.0-only
"""The pure offer, reconcile and view functions of the firmware release
registry: they read a registry document and a device report passed in as
arguments and return a value. Nothing here opens, reads or writes a file or
reads the clock, so the offer gate, the outcome transitions and the Update
page's view model are testable without a filesystem. The version ordering
and the constants those functions read live here too.
`server/firmware/registry.py` imports every name defined here and
re-exports it, so callers keep one import.
"""
import copy
import re

from server import hardware

# The default floor version, and how many counted failures a scheduled
# release survives before it is no longer offered.
FLOOR_VERSION = "fw-v1.0.0"
MAX_ATTEMPTS = 3

# The release tag pattern (RELEASE_TAG_RE in the registry module) plus an
# optional bench-build suffix ("-<slug>"), e.g. "fw-v1.3.0-bench1". Total
# length is capped separately at 31 (the ESP-IDF app descriptor's version
# field) by every caller that matches against this pattern -- the pattern
# itself cannot express a length bound on the whole string.
VERSION_RE = re.compile(
    r"\Afw-v(0|[1-9][0-9]{0,3})\.(0|[1-9][0-9]{0,3})\.(0|[1-9][0-9]{0,3})"
    r"(?:-[a-z0-9][a-z0-9.-]{0,23})?\Z"
)
VERSION_MAX_LEN = 31

RESULT_TOKENS = (
    "trial", "installed", "rollback", "deferred-battery",
    "fail-download", "fail-size", "fail-hash", "fail-image",
    "fail-floor", "fail-interrupted",
)
# The tokens that count toward MAX_ATTEMPTS: a rollback and every
# fail-* outcome. "trial" and "deferred-battery" never count.
COUNTED_FAILURES = frozenset(
    token for token in RESULT_TOKENS
    if token == "rollback" or token.startswith("fail-")
)


# --- Version helpers ---------------------------------------------------
#
# Only the floor comparison orders versions; the offer rule itself is
# "differs from running", never "newer than" -- a voluntary downgrade
# is allowed. A version string is parsed only for that floor check --
# releases are otherwise identified by their registry entry.

def parse_version(text):
    """(major, minor, patch) for a VERSION_RE match at most
    VERSION_MAX_LEN characters long (the suffix is ignored for
    ordering), else None. Never raises.
    """
    if not isinstance(text, str) or len(text) > VERSION_MAX_LEN:
        return None
    match = VERSION_RE.match(text)
    if not match:
        return None
    return (int(match.group(1)), int(match.group(2)), int(match.group(3)))


def at_or_above_floor(version, floor):
    """False for anything unparsable on either side -- never raises."""
    parsed_version = parse_version(version)
    parsed_floor = parse_version(floor)
    if parsed_version is None or parsed_floor is None:
        return False
    return parsed_version >= parsed_floor


# --- Document and report readers -----------------------------------------
#
# Pure lookups over a registry document, a device entry and a schedule.

def _document_type(registry):
    """The hardware type a registry document belongs to; a document
    without the field is the legacy one.
    """
    value = registry.get("hardware_type") if isinstance(registry, dict) else None
    return value if isinstance(value, str) else hardware.LEGACY_KEY


def _entry_type(entry):
    """The hardware type stamped on a device entry: the stored value
    (the UNRESOLVED_TYPE sentinel included, unchanged), or the legacy
    type for an entry written before the field existed.
    """
    stored = entry.get("hardware_type") if isinstance(entry, dict) else None
    return stored if isinstance(stored, str) else hardware.LEGACY_KEY


def _find_release(registry, version):
    for release in registry.get("releases", []):
        if release.get("version") == version:
            return release
    return None


def _newest_event_for_schedule(schedule_id, device_report, ignore_devices=()):
    newest = None
    for device_id, device_entry in device_report.get("devices", {}).items():
        if device_id in ignore_devices:
            continue
        for event in device_entry.get("events", []):
            if event.get("schedule_id") != schedule_id:
                continue
            if newest is None or event.get("seq", -1) > newest.get("seq", -1):
                newest = event
    return newest


def _installed_devices(schedule):
    """Ids of the frames already recorded as having installed `schedule`."""
    installed_by = schedule.get("installed_by") if schedule is not None else None
    return installed_by if isinstance(installed_by, dict) else {}


def acknowledged(schedule, device_report):
    """The single rule for "a device has started": the newest event
    recorded for this schedule id, across every device that has not
    already installed it. An "offered" event, or any "result" whose
    token is not "deferred-battery", means a device has started -- no
    event at all, or a newest "deferred-battery" refusal, means none has.
    A frame that has installed the schedule is finished with it and no
    longer holds it, so the schedule can still be cancelled or replaced
    while no other frame has started.
    """
    if schedule is None:
        return False
    newest = _newest_event_for_schedule(
        schedule.get("id"), device_report, _installed_devices(schedule))
    if newest is None:
        return False
    if newest.get("kind") == "offered":
        return True
    if newest.get("kind") == "result":
        return newest.get("token") != "deferred-battery"
    return False


# --- Pure offer, reconcile and view functions ---------------------------
#
# No I/O, no clock reads: every timestamp this section needs is a
# parameter. This is what keeps the offer gate, the outcome transitions
# and the view model testable without a filesystem.

def compute_offer(registry, device_entry, battery_low_active, base_url):
    """The device offer, or None. Deliberately has no quiet-hours or
    display-off parameter at all -- a scheduled update goes out at the
    frame's next wake whatever the mode, so only these four inputs ever
    decide whether an offer is served.
    """
    if battery_low_active:
        return None
    schedule = registry.get("schedule")
    if schedule is None or schedule.get("state") == "failed":
        return None
    version = schedule.get("version")
    entry = device_entry or {}
    reported_version = entry.get("fw_version")
    if version == reported_version:
        return None
    floor_version = registry.get("floor_version", FLOOR_VERSION)
    if not at_or_above_floor(version, floor_version):
        return None
    # A device whose own reported version cannot even reach the floor
    # (a pre-OTA build's raw `git describe`, for instance) can never
    # confirm, replace or roll back an OTA install -- serving it an
    # offer only wastes its next wake on a download, or, worse, an
    # offer it can never act on leaves the schedule permanently
    # "offered" and so permanently un-cancellable (acknowledged() below
    # requires a device event, and this refusal here never produces
    # one). `reported_version is None` (nothing valid ever reported
    # yet) is deliberately let through: it is the ordinary state of
    # every device before its very first poll response, not evidence
    # of an ineligible device.
    if reported_version is not None and not at_or_above_floor(reported_version, floor_version):
        return None

    reconciled_seq = registry.get("reconciled_seq", 0)
    schedule_id = schedule.get("id")
    attempts = schedule.get("attempts", 0)
    for event in entry.get("events", []):
        if event.get("kind") != "result" or event.get("schedule_id") != schedule_id:
            continue
        seq = event.get("seq")
        if not isinstance(seq, int) or isinstance(seq, bool) or seq <= reconciled_seq:
            continue
        if event.get("token") in COUNTED_FAILURES:
            attempts += 1
    if attempts >= MAX_ATTEMPTS:
        return None

    release = _find_release(registry, version)
    if release is None:
        return None
    sha256 = release["sha256"]
    return {
        "version": version,
        "url": base_url.rstrip("/") + "/fw/" + sha256 + ".bin",
        "sha256": "sha256:" + sha256,
        "size": release["size"],
    }


def _collect_events(device_report, min_seq, hardware_type=hardware.LEGACY_KEY):
    """(seq, event, reporting device's fw_version, device id) for every
    event with seq > min_seq across every device of `hardware_type`,
    oldest first.
    """
    collected = []
    for device_id, device_entry in device_report.get("devices", {}).items():
        if _entry_type(device_entry) != hardware_type:
            continue
        fw_version = device_entry.get("fw_version")
        for event in device_entry.get("events", []):
            seq = event.get("seq")
            if not isinstance(seq, int) or isinstance(seq, bool) or seq <= min_seq:
                continue
            collected.append((seq, event, fw_version, device_id))
    collected.sort(key=lambda item: item[0])
    return collected


def _a_frame_is_still_due(registry, device_report, hardware_type):
    """True when some frame of `hardware_type` that has not installed the
    current schedule would still be offered it. The offer rule itself
    decides, so a frame below the floor, one whose attempts are used up
    and one already on the target release are never waited for.
    """
    installed = _installed_devices(registry.get("schedule"))
    for device_id, device_entry in device_report.get("devices", {}).items():
        if device_id in installed or _entry_type(device_entry) != hardware_type:
            continue
        if compute_offer(registry, device_entry, False, "") is not None:
            return True
    return False


def reconcile(registry, device_report, now):
    """Turn every unreconciled device report event into a registry
    update and a list of install/failure outcomes. Deep-copies `registry` -- neither
    input is ever mutated. Only "result" events for the *current*
    schedule's id move attempts; a "result" for
    any other schedule id still refreshes last_outcome for "installed"/
    "rollback" but never touches attempts. An "installed" result is
    recorded per frame in the schedule's `installed_by`, and the schedule
    is cleared only once no other frame of the type is still due for it,
    so a release scheduled for a hardware type reaches every frame of
    that type. reconciled_seq always advances to the highest seq seen,
    offered events included, so a replay with unchanged input produces
    no new outcome and no change.
    """
    new_registry = copy.deepcopy(registry)
    outcomes = []
    reconciled_seq = new_registry.get("reconciled_seq", 0)
    highest_seq = reconciled_seq
    doc_type = _document_type(new_registry)

    installed_seen = False

    for seq, event, device_fw_version, device_id in _collect_events(device_report, reconciled_seq, doc_type):
        if seq > highest_seq:
            highest_seq = seq
        if event.get("kind") != "result":
            continue

        token = event.get("token")
        event_version = event.get("version")
        schedule = new_registry.get("schedule")
        current_id = schedule.get("id") if schedule is not None else None

        if schedule is not None and event.get("schedule_id") == current_id:
            if token in ("trial", "deferred-battery"):
                continue
            if token == "installed":
                installed_by = schedule.setdefault("installed_by", {})
                if device_id in installed_by:
                    continue
                installed_by[device_id] = now
                installed_seen = True
                release = _find_release(new_registry, schedule["version"])
                if release is not None:
                    release["installed_at"].append(now)
                new_registry["last_outcome"] = {
                    "kind": "installed", "version": schedule["version"],
                    "back_on": None, "at": now,
                }
                outcomes.append(("installed", schedule["version"], None))
            elif token in COUNTED_FAILURES:
                schedule["attempts"] = schedule.get("attempts", 0) + 1
                schedule["last_result"] = token
                if token == "rollback":
                    new_registry["last_outcome"] = {
                        "kind": "rollback", "version": schedule["version"],
                        "back_on": device_fw_version, "at": now,
                    }
                if schedule["attempts"] >= MAX_ATTEMPTS:
                    schedule["state"] = "failed"
                    schedule["failed_at"] = now
                    new_registry["last_outcome"] = {
                        "kind": "failed", "version": schedule["version"],
                        "back_on": device_fw_version, "at": now,
                    }
                    outcomes.append(("failed", schedule["version"], device_fw_version))
        else:
            # A stale schedule id (the operator has already replaced or
            # cancelled it): still worth recording for the view, but
            # this is not the pending action any attempt counter or
            # outcome belongs to.
            if token == "installed":
                new_registry["last_outcome"] = {
                    "kind": "installed", "version": event_version,
                    "back_on": None, "at": now,
                }
            elif token == "rollback":
                new_registry["last_outcome"] = {
                    "kind": "rollback", "version": event_version,
                    "back_on": device_fw_version, "at": now,
                }

    new_registry["reconciled_seq"] = highest_seq
    # Decided once the whole batch is applied and reconciled_seq has
    # moved: every installed result of the batch is counted, and the
    # due check no longer counts failures that are already in `attempts`.
    if installed_seen and not _a_frame_is_still_due(new_registry, device_report, doc_type):
        new_registry["schedule"] = None
    return new_registry, outcomes


def _most_recent_device_entry(device_report, hardware_type=hardware.LEGACY_KEY):
    """The device entry of `hardware_type` with the latest reported_at --
    the per-device map stays (so multiple devices are not ruled out) but
    the Update page shows one frame's state (single-frame UI).
    """
    best = None
    best_reported_at = None
    for device_entry in device_report.get("devices", {}).values():
        if _entry_type(device_entry) != hardware_type:
            continue
        reported_at = device_entry.get("reported_at")
        if reported_at is None:
            continue
        if best_reported_at is None or reported_at > best_reported_at:
            best = device_entry
            best_reported_at = reported_at
    return best


def _newest_release_published_at(registry):
    published_ats = [r.get("published_at") for r in registry.get("releases", []) if r.get("published_at")]
    return max(published_ats) if published_ats else None


def _direction_from_running(version, running_version):
    """"newer" or "older" when `version` orders above or below the running
    release, None when they tie on (major, minor, patch) or either side
    does not parse -- so the Update page words a lower version as a
    rollback and never guesses when it cannot compare.
    """
    candidate = parse_version(version)
    running = parse_version(running_version)
    if candidate is None or running is None or candidate == running:
        return None
    return "newer" if candidate > running else "older"


def _release_views(registry, running_version):
    """The Update page's per-release rows, newest published first.

    `running` marks the one release whose version is the frame's
    reported X-Fw-Version. `installed_at` stays the raw list of every
    over-the-air install this release has had (only an "installed"
    result appends to it), so it is history, not proof of what runs now.

    `installed_now_at` is the time to print beside the running release's
    check mark, and it is only honest when that release's newest OTA
    install is also the newest OTA install of any release: a frame
    reached again by USB flash, or rolled forward by a later OTA install
    of another release that was then flashed over, would otherwise show
    an install time that was overtaken. ISO timestamps compare
    lexicographically, the same way `_newest_release_published_at()`
    does. A failed or rolled-back attempt never appends to
    `installed_at`, so it cannot move this. It is None on every
    non-running row.

    `direction` orders the release against the running one: "newer",
    "older", or None (running itself, equal, or not comparable).
    """
    floor_version = registry.get("floor_version", FLOOR_VERSION)
    releases = sorted(
        registry.get("releases", []), key=lambda r: r.get("published_at") or "", reverse=True)
    newest_install_anywhere = max(
        (r["installed_at"][-1] for r in releases if r.get("installed_at")), default=None)
    views = []
    for release in releases:
        version = release.get("version")
        installed_at = release.get("installed_at", [])
        running = running_version is not None and version == running_version
        installed_now_at = None
        if running and installed_at and installed_at[-1] >= newest_install_anywhere:
            installed_now_at = installed_at[-1]
        views.append({
            "version": version,
            "released_at": release.get("released_at"),
            "notes": release.get("notes", []),
            "installed_at": installed_at,
            "bench": release.get("bench", False),
            "running": running,
            "installed_now_at": installed_now_at,
            "direction": _direction_from_running(version, running_version),
            "installable": (
                at_or_above_floor(version, floor_version) and version != running_version
            ),
        })
    return views


def update_view(registry, device_report, now):
    """The Update page's view model. `now` is accepted for signature
    symmetry with the rest of this pure section; the derivation below
    never reads the clock.
    """
    del now
    device_entry = _most_recent_device_entry(device_report, _document_type(registry)) or {}
    running_version = device_entry.get("fw_version")
    reported_at = device_entry.get("reported_at")

    schedule = registry.get("schedule")
    last_outcome = registry.get("last_outcome")

    rollback = None
    if last_outcome is not None and last_outcome.get("kind") == "rollback":
        rollback = {"version": last_outcome.get("version"), "back_on": last_outcome.get("back_on")}

    cancellable = False
    if schedule is not None and schedule.get("state") == "scheduled":
        if acknowledged(schedule, device_report):
            state = "in_progress"
            state_at = _newest_event_for_schedule(
                schedule.get("id"), device_report, _installed_devices(schedule))
            state_at = state_at.get("at") if state_at else None
        else:
            state = "scheduled"
            state_at = schedule.get("scheduled_at")
            cancellable = True
    elif schedule is not None and schedule.get("state") == "failed":
        state = "failed"
        state_at = schedule.get("failed_at")
    elif (
        schedule is None and last_outcome is not None
        and last_outcome.get("kind") == "installed"
        and last_outcome.get("version") == running_version
    ):
        state = "installed"
        state_at = last_outcome.get("at")
    else:
        state = "available"
        state_at = _newest_release_published_at(registry)

    releases = _release_views(registry, running_version)

    return {
        "running_version": running_version,
        "reported_at": reported_at,
        "state": state,
        "state_at": state_at,
        "cancellable": cancellable,
        "rollback": rollback,
        # The version the current schedule targets, or None with no
        # schedule -- so the Update page can say WHICH release is
        # scheduled/in progress/failed and tag its history row, without
        # re-deriving the schedule's own rule.
        "target_version": schedule.get("version") if schedule is not None else None,
        "releases": releases,
    }
